"""EngagementService – ce face un cititor cu o poveste: recenzii, favorite, „continuă lectura” și raportări.

Reguli: contul nu trebuie să fie blocat; povestea trebuie să fie publicată, nebloccată și nestearsă; nu îți poți recenza sau raporta
propria poveste; recenzia cere cel puțin un capitol citit; o raportare deschisă per cititor și poveste.
"""

from servicii import events as ev
from servicii.dto import progress_dto, report_dto, review_dto, story_dto
from servicii.exceptions import BusinessValidationError, ContentBlockedError, NotFoundError
from nivel_acces_date.favorite_accessor import FavoriteAccessor, ProgressAccessor
from nivel_acces_date.report_accessor import ReportAccessor
from nivel_acces_date.review_accessor import ReviewAccessor
from nivel_acces_date.story_accessor import StoryAccessor
from nivel_acces_date.wallet_accessor import WalletAccessor
from servicii.interfaces import ICache, IEngagementService, IEventBus, IEventPublisher, IUserService
from servicii.log import get_logger, logged
from servicii.messaging.events import StoryCatalogChanged

logger = get_logger("EngagementService")


@logged
class EngagementService(IEngagementService):

    def __init__(self, users: IUserService, stories: StoryAccessor, wallets: WalletAccessor, reviews: ReviewAccessor, favorites: FavoriteAccessor,
                 progress: ProgressAccessor, reports: ReportAccessor, bus: IEventBus, cache: ICache, publisher: IEventPublisher):
        self.users, self.stories, self.wallets = users, stories, wallets
        self.reviews, self.favorites, self.progress, self.reports, self.bus, self.cache = reviews, favorites, progress, reports, bus, cache
        self.publisher = publisher

    def _visible_story(self, story_id):
        story = self.stories.get_by_id(story_id)
        if story is None:
            raise NotFoundError("Povestea nu există.")
        if story.is_blocked or story.status != "published":
            raise ContentBlockedError("Povestea nu este disponibilă.", reason=story.block_reason)
        return story

    # ---------- recenzii ----------
    def list_reviews(self, story_id):
        self._visible_story(story_id)
        return [review_dto(r) for r in self.reviews.get_by_story(story_id)]

    @staticmethod
    def _valid_review(rating, comment):
        """Regulile recenziei (nota 1–5, comentariu de cel mult 1000 de caractere) sunt în serviciu, nu în controller."""
        try:
            rating = int(rating)
        except (TypeError, ValueError):
            raise BusinessValidationError("Nota trebuie să fie un număr între 1 și 5.")
        if not 1 <= rating <= 5:
            raise BusinessValidationError("Nota trebuie să fie între 1 și 5.")
        if len(comment or "") > 1000:
            raise BusinessValidationError("Comentariul poate avea cel mult 1000 de caractere.")
        return rating, (comment or "").strip()

    def review(self, user_id, story_id, rating, comment):
        rating, comment = self._valid_review(rating, comment)
        self.users.require_active(user_id)
        story = self._visible_story(story_id)
        if story.author_id == user_id:
            raise BusinessValidationError("Nu îți poți recenza propria poveste.")
        if not self.wallets.unlocked_ids(user_id, story_id):
            raise BusinessValidationError("Citește cel puțin un capitol înainte să scrii o recenzie.")
        review = self.reviews.save(user_id, story_id, rating, comment)
        self.publisher.publish(StoryCatalogChanged(story_id, "review"))      # media notelor se schimbă, deci catalogul din cache nu mai e valabil
        logger.info("Recenzie salvată: story=%s user=%s nota=%s", story_id, user_id, rating)
        self.bus.publish(ev.Event(ev.REVIEW_ADDED, "story", story_id, f"{rating}/5", story.author_id, {"title": story.title}))
        return review_dto(self.reviews.get_one(user_id, story_id) or review)

    def delete_review(self, user_id, story_id):
        self.users.require_active(user_id)
        if not self.reviews.delete(user_id, story_id):
            raise NotFoundError("Nu ai o recenzie pentru această poveste.")
        self.publisher.publish(StoryCatalogChanged(story_id, "review-deleted"))
        logger.warning("Recenzie ștearsă: story=%s user=%s", story_id, user_id)

    # ---------- favorite ----------
    def list_favorites(self, user_id):
        self.users.get(user_id)
        return [story_dto(s) for s in self.favorites.get_stories(user_id) if s.status == "published" and not s.is_blocked]

    def set_favorite(self, user_id, story_id, value):
        self.users.require_active(user_id)
        self._visible_story(story_id)
        if value:
            self.favorites.add(user_id, story_id)
        else:
            self.favorites.remove(user_id, story_id)
        return {"story_id": story_id, "favorite": bool(value)}

    def favorite_ids(self, user_id):
        return sorted(self.favorites.ids(user_id))

    # ---------- continuă lectura ----------
    def continue_reading(self, user_id):
        self.users.get(user_id)
        return [progress_dto(p) for p in self.progress.get_by_user(user_id)]

    # ---------- raportări ----------
    def report(self, user_id, story_id, reason):
        self.users.require_active(user_id)
        story = self._visible_story(story_id)
        reason = (reason or "").strip()
        if len(reason) < 10:
            raise BusinessValidationError("Descrie motivul raportării (minim 10 caractere).")
        if story.author_id == user_id:
            raise BusinessValidationError("Nu îți poți raporta propria poveste.")
        if self.reports.open_exists(user_id, story_id):
            raise BusinessValidationError("Ai raportat deja această poveste; administratorul o analizează.")
        report = self.reports.add(user_id, story_id, reason[:500])
        logger.info("Poveste raportată: %s de user=%s", story.title, user_id)
        self.bus.publish(ev.Event(ev.REPORT_CREATED, "report", report.id, f"{story.title}: {reason[:100]}"))
        return report_dto(self.reports.get_by_id(report.id))

    def my_reports(self, user_id):
        self.users.get(user_id)
        return [report_dto(r) for r in self.reports.get_by_reporter(user_id)]
