"""ForumService – discuții între utilizatori.

Reguli: doar conturile active scriu (un cont blocat primește eroarea cu motivul); titlul 3-150 de caractere, mesajul 1-2000;
categoria trebuie să existe; un mesaj îl șterge autorul lui sau administratorul (ștergere logică); un subiect îl șterge autorul sau
administratorul; subiectul poate fi legat de o poveste publicată.
"""
from librarie_modele.models import ForumThreads
from servicii import events as ev
from servicii.exceptions import BusinessValidationError, ForbiddenError, NotFoundError
from nivel_acces_date.forum_accessor import ForumAccessor
from nivel_acces_date.story_accessor import StoryAccessor
from servicii.interfaces import IEventBus, IForumService, IUserService
from servicii.log import get_logger, logged

CATEGORIES = dict(ForumThreads.CATEGORIES)


def post_dto(p):
    return {"id": p.id, "author_id": p.author_id, "author": str(p.author), "body": p.body, "created_at": p.created_at.isoformat()}


def thread_dto(t):
    return {"id": t.id, "title": t.title, "category": t.category, "category_name": CATEGORIES.get(t.category, t.category),
            "author_id": t.author_id, "author": str(t.author), "created_at": t.created_at.isoformat(),
            "story": {"slug": t.story.slug, "title": t.story.title} if t.story_id else None,
            "replies": getattr(t, "replies", None), "last_post": t.last_post.isoformat() if getattr(t, "last_post", None) else None}


logger = get_logger("ForumService")


@logged
class ForumService(IForumService):

    def __init__(self, users: IUserService, stories: StoryAccessor, forum: ForumAccessor, bus: IEventBus):
        self.users, self.stories, self.forum, self.bus = users, stories, forum, bus

    def categories(self):
        return [{"key": k, "name": v} for k, v in CATEGORIES.items()]

    def list_threads(self, category=""):
        return [thread_dto(t) for t in self.forum.list_threads(category if category in CATEGORIES else "")]

    def get_thread(self, thread_id):
        thread = self.forum.get_thread(thread_id)
        if thread is None:
            raise NotFoundError("Subiectul nu există.")
        return {**thread_dto(thread), "posts": [post_dto(p) for p in self.forum.get_posts(thread_id)]}

    @staticmethod
    def _clean(text, label, low, high):
        text = (text or "").strip()
        if not low <= len(text) <= high:
            raise BusinessValidationError(f"{label} trebuie să aibă între {low} și {high} caractere.", fields={label.lower(): [f"{low}-{high} caractere"]})
        return text

    def create_thread(self, user_id, title, category, body, story_id=None):
        self.users.require_active(user_id)
        title, body = self._clean(title, "Titlul", 3, 150), self._clean(body, "Mesajul", 1, 2000)
        if category not in CATEGORIES:
            raise BusinessValidationError("Categoria nu există.")
        if story_id:
            story = self.stories.get_by_id(story_id)
            if story is None or story.status != "published" or story.is_blocked:
                raise BusinessValidationError("Povestea legată de subiect nu este disponibilă.")
        thread = self.forum.add_thread(user_id, title, category, story_id or None)
        self.forum.add_post(thread.id, user_id, body)
        self.bus.publish(ev.Event(ev.FORUM_POSTED, "thread", thread.id, title, user_id, {}))
        return self.get_thread(thread.id)

    def reply(self, user_id, thread_id, body):
        self.users.require_active(user_id)
        if self.forum.get_thread(thread_id) is None:
            raise NotFoundError("Subiectul nu există.")
        post = self.forum.add_post(thread_id, user_id, self._clean(body, "Mesajul", 1, 2000))
        self.bus.publish(ev.Event(ev.FORUM_POSTED, "thread", thread_id, "răspuns", user_id, {}))
        return post_dto(self.forum.get_post(post.id))

    def delete_post(self, actor, post_id):
        post = self.forum.get_post(post_id)
        if post is None:
            raise NotFoundError("Mesajul nu există.")
        if actor.id != post.author_id and actor.role != "admin":
            raise ForbiddenError("Poți șterge doar mesajele tale.")
        self.forum.set_post_deleted(post_id)

    def delete_thread(self, actor, thread_id):
        thread = self.forum.get_thread(thread_id)
        if thread is None:
            raise NotFoundError("Subiectul nu există.")
        if actor.id != thread.author_id and actor.role != "admin":
            raise ForbiddenError("Poți șterge doar subiectele tale.")
        self.forum.set_thread_deleted(thread_id)
