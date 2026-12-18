"""ForumAccessor – subiectele și mesajele din forum (ștergere logică)."""
from django.db.models import Count, Max, Q

from librarie_modele.models import ForumPosts, ForumThreads


class ForumAccessor:

    def list_threads(self, category=""):
        qs = ForumThreads.objects.select_related("author", "story").filter(is_deleted=False).annotate(
            replies=Count("posts", filter=Q(posts__is_deleted=False)), last_post=Max("posts__created_at", filter=Q(posts__is_deleted=False)))
        if category:
            qs = qs.filter(category=category)
        return list(qs.order_by("-last_post", "-created_at", "-id")[:100])

    def get_thread(self, thread_id):
        return ForumThreads.objects.select_related("author", "story").filter(pk=thread_id, is_deleted=False).first()

    def add_thread(self, author_id, title, category, story_id=None):
        return ForumThreads.objects.create(author_id=author_id, title=title, category=category, story_id=story_id)

    def set_thread_deleted(self, thread_id):
        return ForumThreads.objects.filter(pk=thread_id, is_deleted=False).update(is_deleted=True)

    def get_posts(self, thread_id):
        return list(ForumPosts.objects.select_related("author").filter(thread_id=thread_id, is_deleted=False))

    def get_post(self, post_id):
        return ForumPosts.objects.select_related("thread").filter(pk=post_id, is_deleted=False).first()

    def add_post(self, thread_id, author_id, body):
        return ForumPosts.objects.create(thread_id=thread_id, author_id=author_id, body=body)

    def set_post_deleted(self, post_id):
        return ForumPosts.objects.filter(pk=post_id, is_deleted=False).update(is_deleted=True)
