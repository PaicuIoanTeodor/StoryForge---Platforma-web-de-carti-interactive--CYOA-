"""Abonatul fiecărei instanțe la exchange-ul fanout (Ex. 3): coadă temporară proprie + autoAck; invalidează cache-ul local."""
from servicii.interfaces import ICache, IMessageBroker
from servicii.log import get_logger
from servicii.messaging import events
from servicii.messaging.consumers import invalidate_cache
from servicii.messaging.topology import EVENTS_EXCHANGE

logger = get_logger("CacheInvalidationSubscriber")


class CacheInvalidationSubscriber:

    def __init__(self, broker: IMessageBroker, cache: ICache):
        self.broker, self.cache, self.subscription = broker, cache, None

    def start(self, queue_name=None):
        """queue_name=None: coadă exclusivă cu nume generat de broker. Un nume fix ar face instanțele să-și împartă mesajele."""
        if self.subscription is None:
            self.subscription = self.broker.subscribe_event(EVENTS_EXCHANGE, self.on_message, queue_name)
            logger.info("Instanță abonată la %s (coada %s)", EVENTS_EXCHANGE, self.subscription.queue_name)
        return self.subscription

    def on_message(self, payload):
        event = events.from_message(payload)
        invalidate_cache(self.cache, event)
        logger.info("Cache invalidat după %s", payload.get("type"))

    def stop(self):
        if self.subscription is not None:
            self.subscription.stop()
            self.subscription = None


def start_messaging(provider):
    """La pornirea aplicației (echivalentul Application_Start / BackgroundService): abonează instanța dacă mesageria e distribuită."""
    if getattr(provider, "messaging_distributed", False):
        try:
            provider.resolve(CacheInvalidationSubscriber).start()
        except Exception:                          # brokerul nu răspunde: aplicația pornește, dar cache-ul nu se mai invalidează între instanțe
            logger.exception("Abonarea la exchange-ul %s a eșuat; cache-ul acestei instanțe nu va primi invalidări", EVENTS_EXCHANGE)
