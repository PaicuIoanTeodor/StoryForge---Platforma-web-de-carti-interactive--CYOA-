"""Teste Laborator 13: evenimente tipizate (Ex. 1), comandă + Worker + DLQ (Ex. 2), exchange fanout (Ex. 3), RabbitMQ (cu `pika` simulat)."""
import json
import tempfile
from pathlib import Path
from types import SimpleNamespace

from django.test import TestCase

from librarie_modele.models import AuditLogs, Payments, TokenPacks
from servicii.cache import PLANS_ACTIVE
from servicii.container import Container
from servicii.di import ContainerBuilder, Lifetime
from servicii.interfaces import ICommandSender, IEventPublisher
from servicii.messaging import commands, events
from servicii.messaging.broker import InMemoryBroker, WorkerStopped
from servicii.messaging.consumers import PlanAuditConsumer, PlanCacheConsumer, consumer_registry
from servicii.messaging.pubsub import ConsumerService, EventPublisher, IConsumer, IConsumerService
from servicii.messaging.rabbitmq import RabbitMqBroker
from servicii.messaging.subscriber import CacheInvalidationSubscriber, start_messaging
from servicii.messaging.topology import COMMAND_QUEUE, DEAD_LETTER_EXCHANGE, EVENTS_EXCHANGE, dead_letter_queue
from servicii.messaging.worker import SendReceiptHandler
from web_mvc.tests import GOOD_CARD, ServiceTestBase

PLAN = {"name": "Nou", "billing_interval": "year", "currency": "RON", "price_minor": 500, "is_active": True, "tokens_per_period": 5}


def receipt(payment_id=1, email="a@x.ro"):
    return commands.to_message(commands.SendPurchaseReceipt(payment_id, 1, email, "Abonament Mic", 1000, "RON"))


# ---------------------------------------------------------------- Ex. 1: publish/subscribe in-process
class _Recorder(IConsumer):
    log = []

    def __init__(self):
        pass


class _Late(_Recorder):
    execution_priority = 5

    def handle_event(self, event):
        self.log.append("late")


class _Early(_Recorder):
    execution_priority = 1

    def handle_event(self, event):
        self.log.append("early")


class _Broken(_Recorder):
    execution_priority = 3

    def handle_event(self, event):
        self.log.append("broken")
        raise RuntimeError("consumator defect")


class InProcessPubSubTests(ServiceTestBase):

    def publisher_with(self, *consumer_classes):
        builder = ContainerBuilder()
        registry = [(events.PlanUpdated, c) for c in consumer_classes]
        for c in consumer_classes:
            builder.register_type(c, lifetime=Lifetime.TRANSIENT)
        builder.register_factory(IConsumerService, lambda scope: ConsumerService(scope, registry), Lifetime.SCOPED)
        builder.register_type(EventPublisher, as_=IEventPublisher, lifetime=Lifetime.SCOPED)
        _Recorder.log = []
        return builder.build().create_scope().resolve(IEventPublisher)

    def test_event_names_are_past_tense_facts(self):
        self.assertEqual(sorted(events.EVENT_TYPES), ["PlanUpdated", "StoryCatalogChanged"])
        self.assertEqual(commands.COMMAND_TYPES.keys(), {"SendPurchaseReceipt"})          # comanda: imperativ

    def test_consumers_run_in_priority_order(self):
        publisher = self.publisher_with(_Late, _Early)
        publisher.publish(events.PlanUpdated(1))
        self.assertEqual(_Recorder.log, ["early", "late"])

    def test_failing_consumer_is_logged_and_does_not_stop_the_others(self):
        publisher = self.publisher_with(_Late, _Broken, _Early)
        with self.assertLogs("storyforge.EventPublisher", level="ERROR") as logs:
            publisher.publish(events.PlanUpdated(1))
        self.assertEqual(_Recorder.log, ["early", "broken", "late"])
        self.assertIn("_Broken", logs.output[0])

    def test_every_event_has_at_least_two_consumers_in_both_modes(self):
        for distributed in (False, True):
            registry = consumer_registry(distributed)
            for event_type in events.EVENT_TYPES.values():
                self.assertGreaterEqual(sum(1 for t, _ in registry if t is event_type), 2, (distributed, event_type))

    def test_update_plan_publishes_event_taken_by_cache_and_audit_consumers(self):
        self.c.subscriptions.list_active_plans()
        self.assertTrue(self.c.cache.is_set(PLANS_ACTIVE))
        plan = self.c.subscriptions.create_plan(dict(PLAN))                      # service -> PlanUpdated -> 2 consumatori
        self.assertFalse(self.c.cache.is_set(PLANS_ACTIVE))                      # consumator 1: cache invalidat
        self.assertTrue(AuditLogs.objects.filter(event="PlanUpdated", entity_id=plan.id).exists())      # consumator 2: audit

    def test_service_resolves_consumers_from_container_sorted(self):
        consumers = self.c.provider.create_scope().resolve(IConsumerService).get_consumers(events.PlanUpdated)
        self.assertEqual([type(c) for c in consumers], [PlanCacheConsumer, PlanAuditConsumer])

    def test_story_changes_and_reviews_invalidate_catalog_through_events(self):
        self.c.stories.list_catalog()
        self.assertTrue(self.c.cache.stats()["count"])
        self.c.stories.block(self.story.id, "motiv de test")
        self.assertEqual(self.c.cache.stats()["count"], 0)


# ---------------------------------------------------------------- Ex. 2: comandă + coadă + Worker + DLQ
class CommandQueueTests(ServiceTestBase):

    def setUp(self):
        super().setUp()
        self.broker = InMemoryBroker()
        self.d = Container(broker=self.broker, distributed=False)
        self.outbox = Path(tempfile.mkdtemp())
        self.handler = SendReceiptHandler(self.outbox)

    def test_purchase_sends_command_without_processing_it(self):
        self.d.subscriptions.purchase(self.ana.id, self.cheap.id, GOOD_CARD)
        message = self.broker.queues[COMMAND_QUEUE][0]
        self.assertEqual(message.payload["type"], "SendPurchaseReceipt")
        self.assertEqual((message.payload["email"], message.payload["title"]), ("a@x.ro", "Abonament Mic"))
        self.assertEqual(message.payload["payment_id"], Payments.objects.get(status="succeeded").id)
        self.assertEqual(list(self.outbox.iterdir()), [])                         # răspunsul nu așteaptă e-mailul
        self.assertEqual(self.broker.sent[COMMAND_QUEUE], 1)

    def test_token_pack_purchase_also_sends_command(self):
        pack = TokenPacks.objects.create(name="Pachet", tokens=10, price_minor=900)
        self.d.token_packs.buy(self.ana.id, pack.id, GOOD_CARD)
        self.assertEqual(self.broker.queues[COMMAND_QUEUE][0].payload["title"], "Pachet Pachet")

    def test_failed_payment_sends_no_command(self):
        with self.assertRaises(Exception):
            self.d.subscriptions.purchase(self.ana.id, self.cheap.id, "4000 0000 0000 0002")
        self.assertEqual(len(self.broker.queues[COMMAND_QUEUE]), 0)

    def test_worker_processes_then_acks(self):
        self.broker.send_command(COMMAND_QUEUE, receipt(7))
        self.broker.consume_commands(COMMAND_QUEUE, self.handler, idle_exit=True)
        self.assertIn("Către: a@x.ro", (self.outbox / "chitanta-7.txt").read_text(encoding="utf-8"))
        self.assertEqual((self.broker.acked[COMMAND_QUEUE], len(self.broker.queues[COMMAND_QUEUE])), (1, 0))

    def test_two_workers_share_six_commands_round_robin(self):
        for i in range(6):
            self.broker.send_command(COMMAND_QUEUE, receipt(i))
        shared = self.broker.drain_round_robin(COMMAND_QUEUE, {"w1": self.handler, "w2": self.handler})
        self.assertEqual(shared, {"w1": 3, "w2": 3})                              # competing consumers: fiecare mesaj merge la un singur Worker

    def test_messages_wait_in_queue_while_no_worker_runs(self):
        for i in range(3):
            self.broker.send_command(COMMAND_QUEUE, receipt(i))
        queues = {q["name"]: q["messages"] for q in self.broker.describe()["queues"]}
        self.assertEqual((queues[COMMAND_QUEUE], queues[dead_letter_queue(COMMAND_QUEUE)]), (3, 0))
        self.broker.consume_commands(COMMAND_QUEUE, self.handler, idle_exit=True)        # Worker repornit: golește coada
        self.assertEqual(len(self.broker.queues[COMMAND_QUEUE]), 0)

    def test_worker_stopped_before_ack_returns_message_to_queue(self):
        self.broker.send_command(COMMAND_QUEUE, receipt(1))

        def crashing(payload):
            raise WorkerStopped()

        self.broker.consume_commands(COMMAND_QUEUE, crashing, worker="w1", idle_exit=True)
        message = self.broker.queues[COMMAND_QUEUE][0]
        self.assertTrue(message.redelivered)
        self.assertEqual(self.broker.acked[COMMAND_QUEUE], 0)
        self.broker.consume_commands(COMMAND_QUEUE, self.handler, worker="w2", idle_exit=True)    # alt Worker îl preia
        self.assertTrue((self.outbox / "chitanta-1.txt").exists())

    def test_invalid_message_goes_to_dead_letter_queue(self):
        self.broker.send_command(COMMAND_QUEUE, receipt(1, email="fara-arond"))
        self.broker.send_command(COMMAND_QUEUE, {"type": "Necunoscuta"})
        self.broker.send_command(COMMAND_QUEUE, receipt(2))
        self.broker.consume_commands(COMMAND_QUEUE, self.handler, idle_exit=True)
        dead = self.broker.dead_letters(COMMAND_QUEUE)
        self.assertEqual(len(dead), 2)
        self.assertIn("e-mail invalid", dead[0].reason.lower())
        self.assertTrue((self.outbox / "chitanta-2.txt").exists())                 # mesajul bun nu e blocat de cele rele
        self.assertEqual(self.broker.dead_lettered[COMMAND_QUEUE], 2)

    def test_redelivery_is_idempotent(self):
        for _ in range(2):
            self.broker.send_command(COMMAND_QUEUE, receipt(5))
        self.broker.consume_commands(COMMAND_QUEUE, self.handler, idle_exit=True)
        self.assertEqual(len(list(self.outbox.iterdir())), 1)                      # at-least-once: același fișier, nu un duplicat

    def test_broker_failure_does_not_break_the_purchase(self):
        class DownBroker(InMemoryBroker):
            def send_command(self, *a, **k):
                raise ConnectionError("broker oprit")

        e = Container(broker=DownBroker(), distributed=False)
        with self.assertLogs("storyforge.CommandSender", level="ERROR"):
            sub = e.subscriptions.purchase(self.ana.id, self.cheap.id, GOOD_CARD)
        self.assertTrue(sub.id)

    def test_embedded_worker_processes_in_background(self):
        outbox = Path(tempfile.mkdtemp())
        broker = InMemoryBroker(embedded_handlers={COMMAND_QUEUE: SendReceiptHandler(outbox)})
        broker.send_command(COMMAND_QUEUE, receipt(9))
        self.assertTrue(broker.wait_idle())
        self.assertTrue((outbox / "chitanta-9.txt").exists())

    def test_command_sender_is_registered_singleton(self):
        self.assertIs(self.d.provider.resolve(ICommandSender), self.d.provider.resolve(ICommandSender))


# ---------------------------------------------------------------- Ex. 3: fanout
class FanoutTests(ServiceTestBase):

    def instances(self):
        broker = InMemoryBroker()
        a, b = Container(broker=broker, distributed=True), Container(broker=broker, distributed=True)
        start_messaging(a.provider)
        start_messaging(b.provider)
        return broker, a, b

    def test_each_instance_has_its_own_temporary_queue_bound_to_exchange(self):
        broker, a, b = self.instances()
        bindings = broker.describe()["exchanges"][0]
        self.assertEqual((bindings["name"], bindings["type"], len(bindings["bindings"])), (EVENTS_EXCHANGE, "fanout", 2))
        self.assertTrue(all(name.startswith("amq.gen-") for name in bindings["bindings"]))

    def test_update_on_one_instance_invalidates_cache_on_the_other(self):
        broker, a, b = self.instances()
        plan = a.subscriptions.create_plan(dict(PLAN))
        self.assertEqual({p["name"] for p in b.subscriptions.list_active_plans()}, {"Mic", "Mare", "Nou"})
        a.subscriptions.update_plan(plan.id, dict(PLAN, name="Redenumit"))
        self.assertTrue(b.cache.is_set(PLANS_ACTIVE) is False)                      # instanța B și-a invalidat cache-ul
        self.assertIn("Redenumit", {p["name"] for p in b.subscriptions.list_active_plans()})

    def test_distributed_mode_replaces_cache_consumer_with_forwarder(self):
        broker, a, b = self.instances()
        from servicii.messaging.consumers import PlanUpdatedForwarder
        consumers = a.provider.create_scope().resolve(IConsumerService).get_consumers(events.PlanUpdated)
        self.assertEqual([type(c) for c in consumers], [PlanUpdatedForwarder, PlanAuditConsumer])
        a.subscriptions.create_plan(dict(PLAN))
        self.assertEqual(broker.published_events[-1]["type"], "PlanUpdated")

    def test_fixed_queue_name_makes_instances_share_messages(self):
        broker, seen = InMemoryBroker(), {"a": [], "b": []}
        broker.subscribe_event(EVENTS_EXCHANGE, seen["a"].append, queue_name="cache-comun")
        broker.subscribe_event(EVENTS_EXCHANGE, seen["b"].append, queue_name="cache-comun")
        for i in range(4):
            broker.publish_event(EVENTS_EXCHANGE, {"type": "PlanUpdated", "plan_id": i})
        self.assertEqual((len(seen["a"]), len(seen["b"])), (2, 2))                  # fiecare instanță pierde jumătate din evenimente

    def test_subscriber_error_is_isolated(self):
        broker, got = InMemoryBroker(), []
        broker.subscribe_event(EVENTS_EXCHANGE, lambda p: 1 / 0)
        broker.subscribe_event(EVENTS_EXCHANGE, got.append)
        with self.assertLogs("storyforge.broker", level="ERROR"):
            broker.publish_event(EVENTS_EXCHANGE, {"type": "PlanUpdated", "plan_id": 1})
        self.assertEqual(len(got), 1)

    def test_unknown_event_type_is_rejected(self):
        with self.assertRaises(ValueError):
            events.from_message({"type": "Altceva"})
        self.assertEqual(events.from_message(events.to_message(events.StoryCatalogChanged(3, "x"))), events.StoryCatalogChanged(3, "x"))

    def test_subscriber_can_be_stopped(self):
        broker, a, b = self.instances()
        a.provider.resolve(CacheInvalidationSubscriber).stop()
        self.assertEqual(len(broker.describe()["exchanges"]), 1)


# ---------------------------------------------------------------- RabbitMQ (pika simulat) + endpoint de stare
class FakeChannel:
    def __init__(self, log):
        self.log = log

    def __getattr__(self, name):
        def call(*args, **kwargs):
            self.log.append((name, args, kwargs))
            return SimpleNamespace(method=SimpleNamespace(message_count=2, consumer_count=1, queue="amq.gen-x"))
        return call

    def consume(self, queue, auto_ack=False, inactivity_timeout=None):
        self.log.append(("consume", (queue,), {"auto_ack": auto_ack}))
        yield from self.deliveries


class FakePika:
    class BasicProperties:
        def __init__(self, **kw):
            self.__dict__.update(kw)

    URLParameters = staticmethod(lambda url: url)

    def __init__(self):
        self.log, self.channel = [], None
        self.BlockingConnection = lambda params: SimpleNamespace(
            is_closed=False, channel=lambda: self.channel, close=lambda: self.log.append(("close", (), {})))


class RabbitMqBrokerTests(TestCase):

    def setUp(self):
        self.pika = FakePika()
        self.pika.channel = FakeChannel(self.pika.log)
        self.broker = RabbitMqBroker("amqp://x", pika_module=self.pika)

    def calls(self, name):
        return [(a, k) for n, a, k in self.pika.log if n == name]

    def test_send_declares_durable_queue_with_dlx_and_publishes_persistent_message(self):
        message_id = self.broker.send_command(COMMAND_QUEUE, {"type": "X"})
        queues = {k["queue"]: k for _, k in self.calls("queue_declare")}
        self.assertTrue(queues[COMMAND_QUEUE]["durable"])
        self.assertEqual(queues[COMMAND_QUEUE]["arguments"], {"x-dead-letter-exchange": DEAD_LETTER_EXCHANGE, "x-dead-letter-routing-key": COMMAND_QUEUE})
        self.assertTrue(queues[dead_letter_queue(COMMAND_QUEUE)]["durable"])
        (_, publish), = self.calls("basic_publish")
        self.assertEqual((publish["exchange"], publish["routing_key"]), ("", COMMAND_QUEUE))
        self.assertEqual(publish["properties"].delivery_mode, 2)
        self.assertEqual(publish["properties"].message_id, message_id)
        self.assertEqual(json.loads(publish["body"]), {"type": "X"})
        self.assertTrue(self.calls("confirm_delivery"))

    def test_worker_uses_prefetch_one_manual_ack_and_nack_to_dlq(self):
        tag = lambda n: SimpleNamespace(delivery_tag=n)
        props = SimpleNamespace(message_id="m")
        self.pika.channel.deliveries = [(tag(1), props, b'{"ok": 1}'), (tag(2), props, b'{"bad": 1}'), (tag(3), props, b"nu-e-json")]

        def handler(payload):
            if "bad" in payload:
                raise ValueError("invalid")

        with self.assertLogs("storyforge.broker", level="ERROR"):
            self.broker.consume_commands(COMMAND_QUEUE, handler, idle_exit=True)
        self.assertEqual(self.calls("basic_qos")[0][1], {"prefetch_count": 1})
        self.assertEqual(self.calls("consume")[0][1], {"auto_ack": False})
        self.assertEqual(self.calls("basic_ack"), [((1,), {})])
        self.assertEqual(self.calls("basic_nack"), [((2,), {"requeue": False}), ((3,), {"requeue": False})])

    def test_worker_stopped_requeues_message(self):
        self.pika.channel.deliveries = [(SimpleNamespace(delivery_tag=9), SimpleNamespace(message_id="m"), b"{}")]

        def handler(payload):
            raise WorkerStopped()

        self.broker.consume_commands(COMMAND_QUEUE, handler, idle_exit=True)
        self.assertEqual(self.calls("basic_nack"), [((9,), {"requeue": True})])
        self.assertEqual(self.calls("basic_ack"), [])

    def test_publish_event_uses_fanout_exchange(self):
        self.broker.publish_event(EVENTS_EXCHANGE, {"type": "PlanUpdated", "plan_id": 1})
        self.assertEqual(self.calls("exchange_declare")[0][1], {"exchange": EVENTS_EXCHANGE, "exchange_type": "fanout"})
        self.assertEqual(self.calls("basic_publish")[0][1]["exchange"], EVENTS_EXCHANGE)

    def test_describe_reports_queue_depths(self):
        state = self.broker.describe()
        self.assertEqual([q["name"] for q in state["queues"]], [COMMAND_QUEUE, dead_letter_queue(COMMAND_QUEUE)])
        self.assertEqual(state["queues"][0]["messages"], 2)


class MessagingEndpointTests(ServiceTestBase):

    def test_admin_sees_messaging_state(self):
        self.c.stories.block(self.story.id, "motiv de test")
        r = self.anon.get("/api/messaging", HTTP_AUTHORIZATION=self.bearer(self.admin))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["backend"], "memory")
        self.assertEqual(self.anon.get("/api/messaging", HTTP_AUTHORIZATION=self.bearer(self.ana)).status_code, 403)
        self.assertEqual(self.anon.get("/api/messaging").status_code, 401)
