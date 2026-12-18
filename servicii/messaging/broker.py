"""Broker de mesaje în memorie (același contract ca RabbitMQ): pentru teste și pentru rularea fără RabbitMQ (BROKER=inline).

Modelează aceleași reguli ca RabbitMQ:
    cozi de comenzi  – durabile, cu confirmare manuală (ack) după procesare; un mesaj eșuat ajunge în DLQ (dead-letter),
                       iar dacă Worker-ul se oprește înainte de ack mesajul se întoarce în coadă (redelivered)
    exchange fanout  – fiecare abonat cu coadă proprie (temporară) primește câte o copie; mai mulți abonați pe ACEEAȘI coadă
                       cu nume fix își împart mesajele (competing consumers), deci nu mai primesc toți evenimentul
"""
import itertools
import logging
import threading
import uuid
from collections import Counter, defaultdict, deque

from servicii.interfaces import IMessageBroker
from servicii.messaging.topology import dead_letter_queue

logger = logging.getLogger("storyforge.broker")


class WorkerStopped(Exception):
    """Worker-ul s-a oprit în timpul procesării, înainte de ack: mesajul NU este pierdut, ci redat în coadă."""


class _Message:
    def __init__(self, message_id, payload):
        self.message_id, self.payload, self.redelivered, self.reason = message_id, payload, False, ""


class _Subscription:
    def __init__(self, broker, exchange, queue_name, callback):
        self.broker, self.exchange, self.queue_name, self.callback = broker, exchange, queue_name, callback

    def stop(self):
        self.broker._unsubscribe(self)


class InMemoryBroker(IMessageBroker):
    backend = "memory"

    def __init__(self, embedded_handlers=None):
        """embedded_handlers = {coadă: handler}: un fir intern joacă rolul Worker-ului (modul inline, fără RabbitMQ)."""
        self._cond = threading.Condition()
        self.queues = defaultdict(deque)
        self.exchanges = defaultdict(lambda: defaultdict(list))        # exchange -> {coadă: [abonați]}
        self._rr = Counter()
        self.sent, self.acked, self.dead_lettered, self.requeued = Counter(), Counter(), Counter(), Counter()
        self.processed_by = defaultdict(list)                          # worker -> [message_id]
        self.published_events = []
        self._embedded, self._embedded_started, self._inflight = dict(embedded_handlers or {}), False, 0

    # ---- comenzi ----------------------------------------------------------------------------------------
    def send_command(self, queue, payload, message_id=None):
        message = _Message(message_id or str(uuid.uuid4()), payload)
        with self._cond:
            self.queues[dead_letter_queue(queue)]                        # declară și DLQ-ul
            self.queues[queue].append(message)
            self.sent[queue] += 1
            self._cond.notify_all()
        self._ensure_embedded_worker()
        return message.message_id

    def consume_commands(self, queue, handler, stop=None, worker="worker", idle_exit=False):
        while True:
            with self._cond:
                message = self.queues[queue].popleft() if self.queues[queue] else None
                if message is not None:
                    self._inflight += 1
            if message is None:
                if idle_exit or (stop is not None and stop.is_set()):
                    return
                with self._cond:
                    self._cond.wait(0.2)
                continue
            try:
                if self._deliver(queue, message, handler, worker) == "stopped":
                    return
            finally:
                with self._cond:
                    self._inflight -= 1
                    self._cond.notify_all()

    def _deliver(self, queue, message, handler, worker):
        try:
            handler(message.payload)
        except WorkerStopped:                                            # fără ack: mesajul se întoarce în coadă
            message.redelivered = True
            with self._cond:
                self.queues[queue].appendleft(message)
                self.requeued[queue] += 1
            logger.warning("Worker %s oprit înainte de ack; mesajul %s revine în coadă", worker, message.message_id)
            return "stopped"
        except Exception as exc:                                         # nack fără requeue -> dead-letter exchange -> DLQ
            message.reason = f"{type(exc).__name__}: {exc}"
            with self._cond:
                self.queues[dead_letter_queue(queue)].append(message)
                self.dead_lettered[queue] += 1
            logger.error("Mesajul %s a fost respins (%s) și a ajuns în %s", message.message_id, message.reason, dead_letter_queue(queue))
            return "dead"
        self.acked[queue] += 1                                           # ack manual, doar după procesare reușită
        self.processed_by[worker].append(message.message_id)
        return "ack"

    def drain_round_robin(self, queue, handlers):
        """Simulează doi (sau mai mulți) Workeri cu prefetch 1 care preiau pe rând mesajele: {nume: handler} -> {nume: număr procesate}."""
        names, counts = itertools.cycle(list(handlers)), Counter()
        while True:
            with self._cond:
                message = self.queues[queue].popleft() if self.queues[queue] else None
            if message is None:
                return dict(counts)
            name = next(names)
            if self._deliver(queue, message, handlers[name], name) == "stopped":
                return dict(counts)
            counts[name] += 1

    def dead_letters(self, queue):
        return list(self.queues[dead_letter_queue(queue)])

    def _ensure_embedded_worker(self):
        with self._cond:
            if not self._embedded or self._embedded_started:
                return
            self._embedded_started = True
        for queue, handler in self._embedded.items():
            threading.Thread(target=self.consume_commands, args=(queue, handler), kwargs={"worker": "embedded"},
                             name=f"worker-{queue}", daemon=True).start()

    def wait_idle(self, timeout=5.0):
        """Așteaptă (în teste) ca Worker-ul intern să termine tot ce e în coadă."""
        import time
        end = time.monotonic() + timeout
        with self._cond:
            while any(self.queues[q] for q in self._embedded) or self._inflight:
                if time.monotonic() > end:
                    return False
                self._cond.wait(0.05)
        return True

    # ---- evenimente (exchange fanout) -------------------------------------------------------------------
    def subscribe_event(self, exchange, callback, queue_name=None):
        queue_name = queue_name or f"amq.gen-{uuid.uuid4().hex[:12]}"       # coadă temporară, cu nume generat de broker
        subscription = _Subscription(self, exchange, queue_name, callback)
        with self._cond:
            self.exchanges[exchange][queue_name].append(subscription)
        return subscription

    def _unsubscribe(self, subscription):
        with self._cond:
            subscribers = self.exchanges[subscription.exchange].get(subscription.queue_name, [])
            if subscription in subscribers:
                subscribers.remove(subscription)
            if not subscribers:
                self.exchanges[subscription.exchange].pop(subscription.queue_name, None)

    def publish_event(self, exchange, payload):
        with self._cond:
            self.published_events.append(payload)
            targets = []
            for queue_name, subscribers in self.exchanges[exchange].items():
                if subscribers:                                               # o copie pe coadă; în coadă o ia un singur abonat
                    index = self._rr[(exchange, queue_name)] % len(subscribers)
                    self._rr[(exchange, queue_name)] += 1
                    targets.append(subscribers[index])
        for subscription in targets:                                         # autoAck: fără redeliver (at-most-once)
            try:
                subscription.callback(payload)
            except Exception:
                logger.exception("Abonatul %s a eșuat pentru %s", subscription.queue_name, payload.get("type"))

    # ---- stare ------------------------------------------------------------------------------------------
    def describe(self):
        with self._cond:
            queues = [{"name": name, "messages": len(messages), "durable": True} for name, messages in sorted(self.queues.items())]
            exchanges = [{"name": name, "type": "fanout", "bindings": sorted(bound)} for name, bound in sorted(self.exchanges.items())]
            return {"backend": self.backend, "queues": queues, "exchanges": exchanges,
                    "counters": {"sent": dict(self.sent), "acked": dict(self.acked), "dead_lettered": dict(self.dead_lettered),
                                 "requeued": dict(self.requeued), "events_published": len(self.published_events)}}

    def close(self):
        pass
