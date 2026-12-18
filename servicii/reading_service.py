"""ReadingService – regulile de citire: cine poate deschide un capitol și cât costă.

    1. contul nu este blocat (ban);  2. povestea este publicată, nu este blocată și nu este ștearsă;
    3. capitol deja deblocat -> gratuit;  4. abonament cu citire nelimitată -> gratuit;
    5. altfel se scad tokenii din portofel (eroare dacă soldul nu ajunge).
"""

from django.db import transaction

from servicii import events as ev
from servicii.exceptions import ContentBlockedError, InsufficientTokensError, NotFoundError
from nivel_acces_date.chapter_accessor import ChapterAccessor
from nivel_acces_date.favorite_accessor import ProgressAccessor
from nivel_acces_date.story_accessor import StoryAccessor
from nivel_acces_date.subscription_accessor import SubscriptionAccessor
from nivel_acces_date.wallet_accessor import WalletAccessor
from servicii.interfaces import IEventBus, IReadingService, IUserService
from servicii.log import get_logger, logged

logger = get_logger("ReadingService")


@logged
class ReadingService(IReadingService):

    def __init__(self, user_service: IUserService, stories: StoryAccessor, chapters: ChapterAccessor, subscriptions: SubscriptionAccessor,
                 wallets: WalletAccessor, bus: IEventBus, progress: ProgressAccessor):
        self.user_service, self.stories, self.chapters, self.progress = user_service, stories, chapters, progress
        self.subscriptions, self.wallets, self.bus = subscriptions, wallets, bus

    def _readable_story(self, story):
        if story is None or story.is_deleted:
            raise NotFoundError("Povestea nu există.")
        if story.is_blocked or story.status != "published":
            raise ContentBlockedError("Povestea nu este disponibilă.", reason=story.block_reason)
        return story

    def open_chapter(self, user_id, chapter_id):
        user = self.user_service.require_active(user_id)
        chapter = self.chapters.get_by_id(chapter_id)
        if chapter is None:
            raise NotFoundError("Capitolul nu există.")
        story = self._readable_story(chapter.story)
        charged = 0
        with transaction.atomic():
            if not self.wallets.is_unlocked(user_id, chapter.id):
                sub = self.subscriptions.get_active(user_id)
                cost = chapter.cost()
                if not (sub and sub.plan.unlimited_reading) and cost > 0:
                    if self.wallets.lock(user_id).balance < cost:
                        raise InsufficientTokensError(f"Capitolul costă {cost} tokenuri; nu ai suficiente.", cost=cost)
                    self.wallets.change(user_id, -cost, "reading", f"{story.title}, capitolul {chapter.number}")
                    charged = cost
                self.wallets.unlock(user_id, chapter.id, charged)
                self.bus.publish(ev.Event(ev.CHAPTER_UNLOCKED, "chapter", chapter.id, f"{user.username} a deblocat {story.title} #{chapter.number}"))
        if self.progress:
            self.progress.set(user_id, story.id, chapter.id)         # „continuă de unde ai rămas”
        choices = []
        for c in self.chapters.get_choices(chapter.id):
            target = self.chapters.get_by_number(story.id, c.next_number) if c.next_number else None
            choices.append({"text": c.text, "chapter_id": target.id if target else None, "is_end": target is None})
        return {"chapter": {"id": chapter.id, "number": chapter.number, "title": chapter.title, "content": chapter.content},
                "story": {"slug": story.slug, "title": story.title}, "choices": choices,
                "charged": charged, "balance": self.wallets.get_balance(user_id)}
