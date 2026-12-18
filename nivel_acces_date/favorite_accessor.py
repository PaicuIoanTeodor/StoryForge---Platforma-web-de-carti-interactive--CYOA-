"""FavoriteAccessor (poveștile favorite) și ProgressAccessor (ultimul capitol deschis într-o poveste)."""
from django.utils import timezone

from librarie_modele.models import Favorites, ReadingProgress


class FavoriteAccessor:

    def get_stories(self, user_id):
        """Poveștile favorite; cele șterse logic nu apar (managerul implicit al poveștilor le ascunde)."""
        return [f.story for f in Favorites.objects.select_related("story__author").filter(user_id=user_id, story__is_deleted=False)]

    def exists(self, user_id, story_id):
        return Favorites.objects.filter(user_id=user_id, story_id=story_id).exists()

    def add(self, user_id, story_id):
        return Favorites.objects.get_or_create(user_id=user_id, story_id=story_id)[1]

    def remove(self, user_id, story_id):
        return Favorites.objects.filter(user_id=user_id, story_id=story_id).delete()[0] > 0

    def ids(self, user_id):
        return set(Favorites.objects.filter(user_id=user_id).values_list("story_id", flat=True))

    def count_for_story(self, story_id):
        return Favorites.objects.filter(story_id=story_id).count()


class ProgressAccessor:

    def set(self, user_id, story_id, chapter_id):
        ReadingProgress.objects.update_or_create(user_id=user_id, story_id=story_id,
                                                 defaults={"chapter_id": chapter_id, "updated_at": timezone.now()})

    def get_by_user(self, user_id, limit=10):
        return list(ReadingProgress.objects.select_related("story", "chapter").filter(
            user_id=user_id, chapter__is_deleted=False, story__is_deleted=False, story__is_blocked=False, story__status="published")[:limit])
