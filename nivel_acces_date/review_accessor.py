"""ReviewAccessor – recenziile poveștilor (nota 1-5 + comentariu). Nota medie a poveștii se recalculează la fiecare modificare."""
from django.db.models import Avg, Count

from librarie_modele.models import Reviews, Stories


class ReviewAccessor:

    def get_by_story(self, story_id):
        return list(Reviews.objects.select_related("user").filter(story_id=story_id))

    def get_one(self, user_id, story_id):
        return Reviews.objects.filter(user_id=user_id, story_id=story_id).first()

    def save(self, user_id, story_id, rating, comment):
        review, _ = Reviews.objects.update_or_create(user_id=user_id, story_id=story_id, defaults={"rating": rating, "comment": comment or None})
        self.recalculate(story_id)
        return review

    def delete(self, user_id, story_id):
        deleted = Reviews.objects.filter(user_id=user_id, story_id=story_id).delete()[0]
        self.recalculate(story_id)
        return deleted

    def recalculate(self, story_id):
        agg = Reviews.objects.filter(story_id=story_id).aggregate(avg=Avg("rating"), n=Count("id"))
        Stories.all_objects.filter(pk=story_id).update(rating_avg=round(agg["avg"] or 0, 2))
        return agg["n"]
