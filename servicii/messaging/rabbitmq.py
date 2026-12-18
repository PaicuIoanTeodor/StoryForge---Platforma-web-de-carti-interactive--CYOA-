"""Brokerul real: RabbitMQ prin biblioteca `pika` (echivalentul RabbitMQ.Client din laborator).

    docker run -d --name rabbitmq -p 5672:5672 -p 15672:15672 rabbitmq:management       (interfața: http://localhost:15672, guest / guest)
    set BROKER=rabbitmq   set RABBITMQ_URL=amqp://guest:guest@localhost:5672/%2F

Conexiune singură pentru publicare (SingleInstance în container), protejată cu lock fiindcă BlockingConnection nu e thread-safe;
Worker-ul și abonatul la exchange își deschid fiecare conexiunea proprie.
"""
import json
import logging
import threading

from servicii.interfaces import IMessageBroker
from servicii.messaging.broker import WorkerStopped
from servicii.messaging.topology import DEAD_LETTER_EXCHANGE, dead_letter_queue, queue_arguments

logger = logging.getLogger("storyforge.broker")


def declare_command_topology(channel, queue):
    """Aceeași topologie în aplicația web și în Worker (argumentele unei cozi existente trebuie să coincidă):
    coadă durabilă + dead-letter exchange + DLQ legată de el."""
    channel.exchange_declare(exchange=DEAD_LETTER_EXCHANGE, exchange_type="direct", durable=True)
    channel.queue_declare(queue=dead_letter_queue(queue), durable=True)
    channel.queue_bind(queue=dead_letter_queue(queue), exchange=DEAD_LETTER_EXCHANGE, routing_key=queue)
    channel.queue_declare(queue=queue, durable=True, arguments=queue_arguments(queue))


class _Subscription:
    def __init__(self, thread, stop, info):
        self._thread, self._stop, self.info = thread, stop, info

    @property
    def queue_name(self):
        return self.info.get("queue")

    def stop(self):
        self._stop.set()
        self._thread.join(timeout=5)


class RabbitMqBroker(IMessageBroker):
    backend = "rabbitmq"

    def __init__(self, url, pika_module=None):
        if pika_module is None:
            import pika as pika_module                      # importat leneș: aplicația rulează și fără pika când BROKER=inline
        self._pika = pika_module
        self._parameters = pika_module.URLParameters(url)
        self._lock, self._connection = threading.RLock(), None
        self._subscriptions = []

    def _connect(self):
        return self._pika.BlockingConnection(self._parameters)

    def _publish_connection(self):
        if self._connection is None or self._connection.is_closed:
            self._connection = self._connect()
        return self._connection

    # ---- comenzi (Ex. 2) --------------------------------------------------------------------------------
    def send_command(self, queue, payload, message_id=None):
        """Coadă durabilă + mesaj persistent (delivery_mode=2) + MessageId; confirmarea de la broker (publisher confirms)."""
        import uuid
        message_id = message_id or str(uuid.uuid4())
        with self._lock:
            channel = self._publish_connection().channel()
            try:
                declare_command_topology(channel, queue)
                channel.confirm_delivery()
                properties = self._pika.BasicProperties(delivery_mode=2, message_id=message_id, content_type="application/json")
                channel.basic_publish(exchange="", routing_key=queue, body=json.dumps(payload).encode("utf-8"), properties=properties)
            finally:
                channel.close()
        return message_id

    def consume_commands(self, queue, handler, stop=None, worker="worker", idle_exit=False):
        """Bucla Worker-ului: prefetch 1, ack manual doar după procesare; eroare -> nack fără requeue (DLQ); WorkerStopped -> requeue."""
        connection = self._connect()
        try:
            channel = connection.channel()
            declare_command_topology(channel, queue)
            channel.basic_qos(prefetch_count=1)
            logger.info("Worker %s pornit pe coada %s", worker, queue)
            for method, properties, body in channel.consume(queue, auto_ack=False, inactivity_timeout=1):
                if stop is not None and stop.is_set():
                    break
                if method is None:                                   # nimic nou în ultima secundă
                    if idle_exit:
                        break
                    continue
                try:
                    handler(json.loads(body.decode("utf-8")))
                except WorkerStopped:
                    channel.basic_nack(method.delivery_tag, requeue=True)
                    break
                except Exception as exc:
                    logger.error("Mesajul %s respins (%s) -> %s", getattr(properties, "message_id", None), exc, dead_letter_queue(queue))
                    channel.basic_nack(method.delivery_tag, requeue=False)
                else:
                    channel.basic_ack(method.delivery_tag)
            channel.cancel()
        finally:
            connection.close()

    # ---- evenimente (Ex. 3) -----------------------------------------------------------------------------
    def publish_event(self, exchange, payload):
        with self._lock:
            channel = self._publish_connection().channel()
            try:
                channel.exchange_declare(exchange=exchange, exchange_type="fanout")
                channel.basic_publish(exchange=exchange, routing_key="", body=json.dumps(payload).encode("utf-8"))
            finally:
                channel.close()

    def subscribe_event(self, exchange, callback, queue_name=None):
        """Abonare la exchange cu o coadă exclusivă, temporară, cu nume generat de broker (queue_name=None) și autoAck."""
        stop, ready, info = threading.Event(), threading.Event(), {}

        def run():
            try:
                connection = self._connect()
                channel = connection.channel()
                channel.exchange_declare(exchange=exchange, exchange_type="fanout")
                if queue_name:
                    queue = channel.queue_declare(queue=queue_name, durable=True).method.queue
                else:
                    queue = channel.queue_declare(queue="", exclusive=True).method.queue
                channel.queue_bind(queue=queue, exchange=exchange, routing_key="")

                def on_message(ch, method, properties, body):
                    try:
                        callback(json.loads(body.decode("utf-8")))
                    except Exception:
                        logger.exception("Abonatul %s a eșuat", queue)

                channel.basic_consume(queue=queue, on_message_callback=on_message, auto_ack=True)
                info["queue"] = queue
                ready.set()
                while not stop.is_set():
                    connection.process_data_events(time_limit=1)
                connection.close()
            except Exception as exc:
                info["error"] = exc
                logger.exception("Abonarea la %s a eșuat", exchange)
                ready.set()

        thread = threading.Thread(target=run, name=f"subscriber-{exchange}", daemon=True)
        thread.start()
        if not ready.wait(10) or "error" in info:
            raise ConnectionError(f"Nu m-am putut abona la exchange-ul {exchange}: {info.get('error', 'timeout')}")
        subscription = _Subscription(thread, stop, info)
        self._subscriptions.append((exchange, subscription))
        return subscription

    # ---- stare ------------------------------------------------------------------------------------------
    def describe(self):
        from servicii.messaging.topology import COMMAND_QUEUE
        queues, error = [], None
        try:
            with self._lock:
                channel = self._publish_connection().channel()
                try:
                    for name in (COMMAND_QUEUE, dead_letter_queue(COMMAND_QUEUE)):
                        declared = channel.queue_declare(queue=name, passive=True).method
                        queues.append({"name": name, "messages": declared.message_count, "consumers": declared.consumer_count, "durable": True})
                finally:
                    channel.close()
        except Exception as exc:                                          # coada încă nu există sau brokerul nu răspunde
            error = f"{type(exc).__name__}: {exc}"
            self._connection = None
        bindings = {}
        for exchange, subscription in self._subscriptions:
            bindings.setdefault(exchange, []).append(subscription.queue_name)
        return {"backend": self.backend, "queues": queues, "error": error,
                "exchanges": [{"name": name, "type": "fanout", "bindings": sorted(map(str, queues_))} for name, queues_ in bindings.items()]}

    def close(self):
        for _, subscription in self._subscriptions:
            subscription.stop()
        with self._lock:
            if self._connection is not None and not self._connection.is_closed:
                self._connection.close()
