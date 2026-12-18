"""Consumatorii evenimentelor tipizate (Ex. 1 și Ex. 3). Fiecare are o singură responsabilitate."""
from nivel_acces_date.audit_accessor import AuditAccessor
from servicii.interfaces import ICache, IMessageBroker
from servicii.log import get_logger
from servicii.messaging import events
from servicii.messaging.pubsub import IConsumer
from servicii.messaging.topology import EVENTS_EXCHANGE

logger = get_logger("EventConsumers")

CACHE_PATTERNS = {events.PlanUpdated: "^plans:", events.StoryCatalogChanged: "^stories:"}


def invalidate_cache(cache, event):
    """O singură regulă „eveniment -> chei de șters”, folosită și de consumatorul in-process (Ex. 1) și de abonatul la broker (Ex. 3)."""
    cache.remove_by_pattern(CACHE_PATTERNS[type(event)])


class PlanCacheConsumer(IConsumer):
    execution_priority = 1

    def __init__(self, cache: ICache):
        self.cache = cache

    def handle_event(self, event: events.PlanUpdated):
        invalidate_cache(self.cache, event)


class StoryCacheConsumer(IConsumer):
    execution_priority = 1

    def __init__(self, cache: ICache):
        self.cache = cache

    def handle_event(self, event: events.StoryCatalogChanged):
        invalidate_cache(self.cache, event)


class PlanAuditConsumer(IConsumer):
    execution_priority = 2

    def __init__(self, audit: AuditAccessor):
        self.audit = audit

    def handle_event(self, event: events.PlanUpdated):
        self.audit.add("PlanUpdated", "plan", event.plan_id, "Planul de abonament a fost modificat")


class StoryCatalogLogConsumer(IConsumer):
    execution_priority = 2

    def handle_event(self, event: events.StoryCatalogChanged):
        logger.info("Catalogul poveștilor s-a schimbat: story=%s motiv=%s", event.story_id, event.reason)


class _Forwarder(IConsumer):
    """Trimite evenimentul mai departe, în exchange-ul fanout (Ex. 3); rulează primul (priority 0) și înlocuiește consumatorul de cache."""
    execution_priority = 0

    def __init__(self, broker: IMessageBroker):
        self.broker = broker

    def handle_event(self, event):
        self.broker.publish_event(EVENTS_EXCHANGE, events.to_message(event))


class PlanUpdatedForwarder(_Forwarder):
    pass


class StoryCatalogChangedForwarder(_Forwarder):
    pass


def consumer_registry(distributed):
    """Echivalentul înregistrărilor din ContainerConfigurer (builder.RegisterType<X>().As<IConsumer<Event>>()).
    Local (Ex. 1): cache + audit/log. Distribuit (Ex. 3): consumatorul de cache e înlocuit de Forwarder, iar fiecare instanță
    își invalidează cache-ul când primește evenimentul de la broker (CacheInvalidationSubscriber)."""
    if distributed:
        first = [(events.PlanUpdated, PlanUpdatedForwarder), (events.StoryCatalogChanged, StoryCatalogChangedForwarder)]
    else:
        first = [(events.PlanUpdated, PlanCacheConsumer), (events.StoryCatalogChanged, StoryCacheConsumer)]
    return first + [(events.PlanUpdated, PlanAuditConsumer), (events.StoryCatalogChanged, StoryCatalogLogConsumer)]
