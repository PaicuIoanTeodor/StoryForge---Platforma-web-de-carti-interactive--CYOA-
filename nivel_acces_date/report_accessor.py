"""ReportAccessor – raportările poveștilor (coada de moderare a administratorului)."""
from django.utils import timezone

from librarie_modele.models import Reports


class ReportAccessor:

    def add(self, reporter_id, story_id, reason):
        return Reports.objects.create(reporter_id=reporter_id, story_id=story_id, reason=reason)

    def open_exists(self, reporter_id, story_id):
        return Reports.objects.filter(reporter_id=reporter_id, story_id=story_id, status="open").exists()

    def get_by_id(self, report_id):
        return Reports.objects.select_related("story", "story__author", "reporter").filter(pk=report_id).first()

    def get_all(self, status=None):
        qs = Reports.objects.select_related("reporter", "story", "story__author", "resolved_by")
        return list(qs.filter(status=status) if status else qs)

    def get_by_reporter(self, user_id):
        return list(Reports.objects.select_related("story").filter(reporter_id=user_id))

    def count_open(self):
        return Reports.objects.filter(status="open").count()

    def resolve(self, report_id, status, admin_id, resolution):
        Reports.objects.filter(pk=report_id).update(status=status, resolved_by_id=admin_id, resolution=resolution or None,
                                                    resolved_at=timezone.now())

    def open_for_story(self, story_id):
        return list(Reports.objects.select_related("reporter").filter(story_id=story_id, status="open"))
