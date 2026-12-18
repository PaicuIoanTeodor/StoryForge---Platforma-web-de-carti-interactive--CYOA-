"""Comunicare decuplată prin evenimente (bonus): serviciile publică evenimente, iar consumatorii independenți
(audit, notificări, jurnal) se abonează la ele fără ca serviciile să îi cunoască.

    bus.subscribe(consumer)          consumer(event) este apelat pentru fiecare eveniment publicat
    bus.publish(Event(...))          un consumator care eșuează nu oprește operația de business și nici ceilalți consumatori
"""
import logging
from dataclasses import dataclass, field

from servicii.interfaces import IEventBus

logger = logging.getLogger("storyforge.events")

USER_BANNED = "UserBanned"
USER_UNBANNED = "UserUnbanned"
USER_CREATED = "UserCreated"
USER_UPDATED = "UserUpdated"
USER_DELETED = "UserDeleted"
USER_RESTORED = "UserRestored"
STORY_CREATED = "StoryCreated"
STORY_UPDATED = "StoryUpdated"
STORY_BLOCKED = "StoryBlocked"
STORY_UNBLOCKED = "StoryUnblocked"
STORY_DELETED = "StoryDeleted"
STORY_RESTORED = "StoryRestored"
REVIEW_ADDED = "ReviewAdded"
REPORT_CREATED = "ReportCreated"
REPORT_RESOLVED = "ReportResolved"
TOKENS_PURCHASED = "TokensPurchased"
SUBSCRIPTION_PURCHASED = "SubscriptionPurchased"
SUBSCRIPTION_CANCELED = "SubscriptionCanceled"
SUBSCRIPTION_CHANGED = "SubscriptionChanged"
PAYMENT_FAILED = "PaymentFailed"
CHAPTER_UNLOCKED = "ChapterUnlocked"
FORUM_POSTED = "ForumPosted"
PLAN_DEACTIVATED = "PlanDeactivated"


@dataclass
class Event:
    type: str
    entity: str
    entity_id: int | None = None
    detail: str = ""
    user_id: int | None = None                  # utilizatorul vizat (primește notificarea), dacă există
    data: dict = field(default_factory=dict)


class EventBus(IEventBus):

    def __init__(self):
        self._consumers = []
        self.published = []                      # istoricul din memorie (util în teste)

    def subscribe(self, consumer):
        self._consumers.append(consumer)

    def publish(self, event):
        self.published.append(event)
        for consumer in self._consumers:
            try:
                consumer(event)
            except Exception:                    # un consumator defect nu strică operația de business
                logger.exception("Consumatorul %s a eșuat pentru %s", getattr(consumer, "__name__", consumer), event.type)
