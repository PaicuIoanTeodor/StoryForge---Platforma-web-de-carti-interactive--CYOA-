"""StoryAccessor – accesul la datele poveștilor (Stories, cu cheia străină către Users).
Ștergerea este logică: povestea primește is_deleted = true și dispare din listele normale."""
from django.utils import timezone

from django.db.models import Count, Sum

from librarie_modele.models import ChapterUnlocks, Chapters, Stories



class StoryAccessor:

    def get_all(self):
        """Poveștile nesterse, cu autorul încărcat în același query (select_related = JOIN, Eager loading)."""
        return list(Stories.objects.select_related("author").order_by("-created_at", "-id"))

    def get_for_admin(self, include_deleted=False):
        qs = Stories.all_objects if include_deleted else Stories.objects
        return list(qs.select_related("author").order_by("is_deleted", "-created_at", "-id"))

    def get_by_author(self, user_id):
        return list(Stories.objects.filter(author_id=user_id).order_by("-created_at", "-id"))

    def get_published(self):
        return list(Stories.objects.select_related("author").filter(status="published", is_blocked=False)
                    .order_by("-created_at", "-id"))

    def get_by_id(self, story_id, include_deleted=False):
        qs = Stories.all_objects if include_deleted else Stories.objects
        return qs.select_related("author").filter(pk=story_id).first()

    def get_by_slug(self, slug):
        return Stories.objects.select_related("author").filter(slug=slug).first()

    def slug_exists(self, slug, exclude_id=None):
        found = Stories.all_objects.filter(slug=slug)            # unic și între poveștile șterse logic
        return (found.exclude(pk=exclude_id) if exclude_id else found).exists()

    def count_by_status(self):
        from django.db.models import Count
        return dict(Stories.objects.values_list("status").annotate(n=Count("id")))

    @staticmethod
    def _fields(data):
        return dict(author=data["author"], title=data["title"], slug=data["slug"], synopsis=data.get("synopsis") or None,
                    language=data["language"], maturity_rating=data["maturity_rating"], status=data["status"],
                    default_chapter_cost=data["default_chapter_cost"])

    def add_entity(self, data):
        """AddEntity: inserează povestea; data['author'] este entitatea Users aleasă în lista de selecție."""
        story = Stories.objects.create(**self._fields(data))
        return story

    def update_entity(self, story_id, data):
        story = self.get_by_id(story_id)
        if story is None:
            return None
        for name, value in self._fields(data).items():
            setattr(story, name, value)
        story.save()
        return story

    def _update(self, story_id, include_deleted=False, **fields):
        story = self.get_by_id(story_id, include_deleted=include_deleted)
        for name, value in fields.items():
            setattr(story, name, value)
        story.save(update_fields=list(fields))
        return story

    def set_block(self, story_id, blocked, reason=None):
        return self._update(story_id, is_blocked=blocked, block_reason=reason if blocked else None)

    def soft_delete(self, story_id):
        return self._update(story_id, is_deleted=True, deleted_at=timezone.now())

    def restore(self, story_id):
        return self._update(story_id, include_deleted=True, is_deleted=False, deleted_at=None)

    def stats_for_author(self, user_id):
        """Statistici pe povestea fiecărui autor: capitole, cititori, deblocări, tokenuri încasate, favorite, recenzii."""
        rows = []
        for story in Stories.objects.filter(author_id=user_id).order_by("-created_at", "-id"):
            agg = ChapterUnlocks.objects.filter(chapter__story=story).aggregate(
                unlocks=Count("id"), readers=Count("user", distinct=True), earned=Sum("tokens_spent"))
            top = Chapters.objects.filter(story=story, is_deleted=False).annotate(n=Count("unlocks")).order_by("-n", "number").first()
            rows.append({"story_id": story.id, "title": story.title, "status": story.status, "is_blocked": story.is_blocked,
                         "chapters": story.chapters.filter(is_deleted=False).count(), "readers": agg["readers"], "unlocks": agg["unlocks"],
                         "tokens_earned": agg["earned"] or 0, "favorites": story.favorited_by.count(), "reviews": story.reviews.count(),
                         "rating": float(story.rating_avg),
                         "top_chapter": f"{top.number}. {top.title}" if top and agg["unlocks"] else None})
        return rows
