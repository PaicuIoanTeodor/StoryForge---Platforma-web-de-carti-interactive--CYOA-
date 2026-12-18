"""Publish/Subscribe in-process (Laborator 13, Ex. 1) – echivalentul IConsumer<T>, IEventPublisher și IConsumerService din laborator.

    class PlanAuditConsumer(IConsumer):  execution_priority = 2;  def handle_event(self, event): ...
    registry = [(PlanUpdated, PlanAuditConsumer), ...]          # echivalentul builder.RegisterType<X>().As<IConsumer<PlanUpdated>>()
    publisher.publish(PlanUpdated(plan_id=3))                    # consumatorii rulează în ordinea execution_priority

Eroarea unui consumator este logată și nu îi oprește pe ceilalți (nici operația de business care a publicat evenimentul).
"""
from abc import ABC, abstractmethod

from servicii.interfaces import IEventPublisher
from servicii.log import get_logger

logger = get_logger("EventPublisher")


class IConsumer(ABC):
    execution_priority = 1                       # mai mic = rulează primul

    @abstractmethod
    def handle_event(self, event):
        ...


class IConsumerService(ABC):

    @abstractmethod
    def get_consumers(self, event_type):
        ...


class ConsumerService(IConsumerService):
    """Rezolvă din container toți consumatorii înregistrați pentru tipul evenimentului, ordonați după execution_priority."""

    def __init__(self, scope, registry):
        self._scope, self._registry = scope, registry

    def get_consumers(self, event_type):
        consumers = [self._scope.resolve(consumer_class) for registered_type, consumer_class in self._registry if registered_type is event_type]
        return sorted(consumers, key=lambda consumer: consumer.execution_priority)


class EventPublisher(IEventPublisher):

    def __init__(self, consumers: IConsumerService):
        self.consumers = consumers

    def publish(self, event):
        name = type(event).__name__
        for consumer in self.consumers.get_consumers(type(event)):
            try:
                consumer.handle_event(event)
            except Exception:                     # logăm și mergem mai departe: ceilalți consumatori trebuie să ruleze
                logger.exception("Consumatorul %s a eșuat pentru evenimentul %s", type(consumer).__name__, name)
