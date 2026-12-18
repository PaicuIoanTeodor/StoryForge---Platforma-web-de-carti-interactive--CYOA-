"""Alege brokerul după setările aplicației (BROKER = inline | memory | rabbitmq)."""
from servicii.messaging.broker import InMemoryBroker
from servicii.messaging.topology import COMMAND_QUEUE
from servicii.messaging.worker import SendReceiptHandler


def build_command_handlers(settings):
    return {COMMAND_QUEUE: SendReceiptHandler(settings.EMAIL_OUTBOX_DIR, settings.WORKER_DELAY_SECONDS)}


def build_broker(settings):
    mode = settings.BROKER
    if mode == "rabbitmq":
        from servicii.messaging.rabbitmq import RabbitMqBroker
        return RabbitMqBroker(settings.RABBITMQ_URL)
    if mode == "memory":
        return InMemoryBroker()                                       # fără Worker: comenzile rămân în coadă (teste, demonstrații)
    if mode == "inline":
        return InMemoryBroker(embedded_handlers=build_command_handlers(settings))      # Worker intern, într-un fir al aplicației
    raise ValueError(f"BROKER necunoscut: {mode!r} (alege inline, memory sau rabbitmq)")


def is_distributed(settings):
    """Evenimentele trec prin broker (Ex. 3) doar când nu rulăm în modul inline."""
    return settings.BROKER != "inline"
