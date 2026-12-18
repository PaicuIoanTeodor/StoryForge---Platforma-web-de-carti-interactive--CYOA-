"""StoryService – catalogul clienților (cu cache) și administrarea poveștilor și a capitolelor."""
import re


from servicii.cache import STORIES_CATALOG
from servicii import events as ev
from servicii.dto import chapter_summary_dto, story_dto
from servicii.dto import my_story_dto
from servicii.exceptions import BusinessValidationError, ContentBlockedError, ForbiddenError, NotFoundError
from servicii.user_service import clean_reason
from nivel_acces_date.chapter_accessor import ChapterAccessor
from nivel_acces_date.story_accessor import StoryAccessor
from nivel_acces_date.wallet_accessor import WalletAccessor
from servicii.interfaces import ICache, IEventBus, IEventPublisher, IStoryService, IUserService
from servicii.log import get_logger, logged
from servicii.messaging.events import StoryCatalogChanged

logger = get_logger("StoryService")


def parse_choices(text):
    """„Text alegere => 3” pe fiecare linie; fără „=> număr” (sau cu „final”) alegerea duce la finalul poveștii."""
    result = []
    for line in (text or "").splitlines():
        line = line.strip()
        if not line:
            continue
        label, _, target = line.partition("=>")
        label, target = label.strip(), target.strip().lower()
        if not label:
            raise BusinessValidationError(f"Alegere fără text: „{line}”.")
        if target in ("", "final"):
            result.append((label, None))
        elif re.fullmatch(r"\d{1,3}", target) and int(target) > 0:
            result.append((label, int(target)))
        else:
            raise BusinessValidationError(f"Număr de capitol invalid în linia „{line}”.")
    return result


@logged
class StoryService(IStoryService):

    def __init__(self, stories: StoryAccessor, chapters: ChapterAccessor, wallets: WalletAccessor, bus: IEventBus, users: IUserService, cache: ICache,
                 publisher: IEventPublisher):
        self.stories, self.chapters, self.wallets, self.bus, self.users, self.cache = stories, chapters, wallets, bus, users, cache
        self.publisher = publisher

    # ---------- partea clientului ----------
    def list_catalog(self, query=""):
        """Poveștile publicate, nebloccate și nesterse (modele DTO): din cache dacă există, altfel din baza de date."""
        items = self.cache.get_or_set(STORIES_CATALOG, lambda: [story_dto(s) for s in self.stories.get_published()])
        q = (query or "").strip().lower()
        return [i for i in items if not q or q in i["title"].lower() or q in i["author"].lower()]

    def search_catalog(self, query="", language="", sort="new", page=1, page_size=6):
        """Căutare, filtrare după limbă, sortare (new / rating / title) și paginare peste catalogul din cache."""
        items = self.list_catalog(query)
        if language:
            items = [i for i in items if i["language"] == language]
        if sort == "rating":
            items = sorted(items, key=lambda i: (-i["rating"], i["title"].lower()))
        elif sort == "title":
            items = sorted(items, key=lambda i: i["title"].lower())
        page_size = min(max(page_size, 1), 50)
        pages = max((len(items) + page_size - 1) // page_size, 1)
        page = min(max(page, 1), pages)
        return {"items": items[(page - 1) * page_size: page * page_size], "page": page, "pages": pages,
                "page_size": page_size, "total": len(items)}

    def author_stats(self, user_id):
        """Statisticile autorului (doar pentru poveștile lui) + totaluri."""
        self.users.get(user_id)
        rows = self.stories.stats_for_author(user_id)
        totals = {k: sum(r[k] for r in rows) for k in ("readers", "unlocks", "tokens_earned", "favorites", "reviews")}
        return {"stories": rows, "totals": totals}

    def get_story_for_reader(self, slug, user_id=None):
        story = self.stories.get_by_slug(slug)
        if story is None:
            raise NotFoundError("Povestea nu există.")
        if story.is_blocked or story.status != "published":
            raise ContentBlockedError("Povestea nu este disponibilă.", reason=story.block_reason)
        unlocked = self.wallets.unlocked_ids(user_id, story.id) if user_id else set()
        return {**story_dto(story), "chapters": [chapter_summary_dto(c, c.id in unlocked) for c in self.chapters.get_by_story(story.id)]}

    # ---------- administrare: povești ----------
    def get(self, story_id, include_deleted=True):
        story = self.stories.get_by_id(story_id, include_deleted=include_deleted)
        if story is None:
            raise NotFoundError("Povestea nu există.")
        return story

    def list_for_admin(self, include_deleted=False):
        return self.stories.get_for_admin(include_deleted=include_deleted)

    def chapter_choices(self, chapter_id):
        return self.chapters.get_choices(chapter_id)

    def reset_cache(self, story_id=None, reason=""):
        """Orice adăugare / modificare / ștergere / blocare de poveste publică StoryCatalogChanged (Laborator 13);
        cache-ul poveștilor îl invalidează un consumator, nu serviciul direct."""
        self.publisher.publish(StoryCatalogChanged(story_id, reason))

    def create(self, data):
        story = self.stories.add_entity(data)
        self.reset_cache(story.id, "created")
        logger.info("Poveste creată: id=%s titlu=%s", story.id, story.title)
        return story

    def update(self, story_id, data):
        story = self.stories.update_entity(story_id, data)
        if story is None:
            raise NotFoundError("Povestea nu există.")
        self.reset_cache(story.id, "updated")
        logger.info("Poveste modificată: id=%s titlu=%s", story.id, story.title)
        return story

    def delete(self, story_id):
        """Ștergere logică: povestea dispare din catalog, dar rămâne în baza de date și poate fi restaurată."""
        story = self.get(story_id, include_deleted=False)
        self.stories.soft_delete(story_id)
        self.reset_cache(story_id, "deleted")
        logger.warning("Poveste ștearsă (logic): id=%s titlu=%s", story_id, story.title)
        self.bus.publish(ev.Event(ev.STORY_DELETED, "story", story_id, story.title, story.author_id, {"title": story.title}))

    def restore(self, story_id):
        story = self.get(story_id)
        if not story.is_deleted:
            raise BusinessValidationError("Povestea nu este ștearsă.")
        self.stories.restore(story_id)
        self.reset_cache(story_id, "restored")
        logger.info("Poveste restaurată: id=%s titlu=%s", story_id, story.title)
        self.bus.publish(ev.Event(ev.STORY_RESTORED, "story", story_id, story.title, story.author_id, {"title": story.title}))

    def block(self, story_id, reason):
        story = self.get(story_id, include_deleted=False)
        reason = clean_reason(reason)
        self.stories.set_block(story_id, True, reason)
        self.reset_cache(story_id, "blocked")
        logger.warning("Poveste blocată: id=%s motiv=%s", story_id, reason)
        self.bus.publish(ev.Event(ev.STORY_BLOCKED, "story", story_id, reason, story.author_id, {"title": story.title}))

    def unblock(self, story_id):
        story = self.get(story_id, include_deleted=False)
        if not story.is_blocked:
            raise BusinessValidationError("Povestea nu este blocată.")
        self.stories.set_block(story_id, False)
        self.reset_cache(story_id, "unblocked")
        logger.info("Poveste deblocată: id=%s", story_id)
        self.bus.publish(ev.Event(ev.STORY_UNBLOCKED, "story", story_id, "", story.author_id, {"title": story.title}))

    # ---------- administrare: capitole ----------
    def get_chapters(self, story_id):
        return self.chapters.get_by_story(story_id)

    def get_chapter(self, chapter_id):
        chapter = self.chapters.get_by_id(chapter_id)
        if chapter is None:
            raise NotFoundError("Capitolul nu există.")
        return chapter

    def save_chapter(self, story_id, data, chapter_id=None):
        self.get(story_id)
        return self.chapters.save(story_id, data, chapter_id)

    def delete_chapter(self, chapter_id):
        """Hard delete dacă nu există istoric, altfel Soft Delete; întoarce "hard" sau "soft"."""
        self.get_chapter(chapter_id)
        return self.chapters.delete(chapter_id)

    # ---------- zona autorului: orice utilizator poate scrie propriile povești ----------
    def _own_story(self, user_id, story_id, for_edit=True):
        """Povestea trebuie să existe și să aparțină utilizatorului; un cont blocat sau o poveste blocată nu se pot modifica."""
        if for_edit:
            self.users.require_active(user_id)
        else:
            self.users.get(user_id)
        story = self.get(story_id, include_deleted=False)
        if story.author_id != user_id:
            raise ForbiddenError("Poți modifica doar poveștile tale.")
        if for_edit and story.is_blocked:
            raise ContentBlockedError("Povestea a fost blocată de administrator și nu mai poate fi modificată.", reason=story.block_reason)
        return story

    def list_mine(self, user_id):
        self.users.get(user_id)
        return [my_story_dto(s) for s in self.stories.get_by_author(user_id)]

    def get_mine(self, user_id, story_id):
        story = self._own_story(user_id, story_id, for_edit=False)
        return my_story_dto(story, self.chapters.get_by_story(story_id))

    def create_mine(self, user_id, data):
        author = self.users.require_active(user_id)
        story = self.stories.add_entity({**data, "author": author})
        self.reset_cache(story.id, "created")
        logger.info("Poveste creată de autor: id=%s user=%s", story.id, user_id)
        self.bus.publish(ev.Event(ev.STORY_CREATED, "story", story.id, story.title, user_id, {"title": story.title}))
        return my_story_dto(story)

    def update_mine(self, user_id, story_id, data):
        story = self._own_story(user_id, story_id)
        saved = self.stories.update_entity(story_id, {**data, "author": story.author})
        self.reset_cache(story_id, "updated")
        logger.info("Poveste modificată de autor: id=%s user=%s", story_id, user_id)
        self.bus.publish(ev.Event(ev.STORY_UPDATED, "story", story_id, saved.title))
        return my_story_dto(saved)

    def delete_mine(self, user_id, story_id):
        story = self._own_story(user_id, story_id)
        self.stories.soft_delete(story_id)
        self.reset_cache(story_id, "deleted")
        logger.warning("Poveste ștearsă (logic) de autor: id=%s user=%s", story_id, user_id)
        self.bus.publish(ev.Event(ev.STORY_DELETED, "story", story_id, story.title, None, {"title": story.title}))

    def save_chapter_mine(self, user_id, story_id, data, chapter_id=None):
        self._own_story(user_id, story_id)
        if chapter_id is not None and self.get_chapter(chapter_id).story_id != story_id:
            raise NotFoundError("Capitolul nu există în această poveste.")
        return self.chapters.save(story_id, data, chapter_id)

    def get_chapter_mine(self, user_id, story_id, chapter_id):
        """Capitolul complet (text + alegeri) pentru formularul de editare al autorului."""
        self._own_story(user_id, story_id, for_edit=False)
        chapter = self.get_chapter(chapter_id)
        if chapter.story_id != story_id:
            raise NotFoundError("Capitolul nu există în această poveste.")
        choices = [{"text": c.text, "next": c.next_number} for c in self.chapters.get_choices(chapter_id)]
        return {"id": chapter.id, "number": chapter.number, "title": chapter.title, "content": chapter.content,
                "token_cost": chapter.token_cost, "choices": choices}

    def delete_chapter_mine(self, user_id, story_id, chapter_id):
        self._own_story(user_id, story_id)
        if self.get_chapter(chapter_id).story_id != story_id:
            raise NotFoundError("Capitolul nu există în această poveste.")
        return self.chapters.delete(chapter_id)
