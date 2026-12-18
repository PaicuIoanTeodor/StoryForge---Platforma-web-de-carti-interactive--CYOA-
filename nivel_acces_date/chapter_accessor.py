"""ChapterAccessor – capitolele unei povești și alegerile lor.

Ștergerea: capitolul fără istoric se șterge fizic (Hard Delete); cel cu deblocări (dovezi ale tokenurilor cheltuite) sau progres de
citire se ascunde (Soft Delete, is_deleted = true). Toate interogările omit capitolele șterse logic."""
from django.db import transaction

from librarie_modele.models import ChapterUnlocks, Chapters, Choices, ReadingProgress


class ChapterAccessor:

    def get_by_story(self, story_id):
        return list(Chapters.objects.filter(story_id=story_id, is_deleted=False).order_by("number"))

    def get_by_id(self, chapter_id):
        return Chapters.objects.select_related("story").filter(pk=chapter_id, is_deleted=False).first()

    def get_by_number(self, story_id, number):
        return Chapters.objects.select_related("story").filter(story_id=story_id, number=number, is_deleted=False).first()

    def number_exists(self, story_id, number, exclude_id=None):
        found = Chapters.objects.filter(story_id=story_id, number=number, is_deleted=False)
        return (found.exclude(pk=exclude_id) if exclude_id else found).exists()

    def get_choices(self, chapter_id):
        return list(Choices.objects.filter(chapter_id=chapter_id))

    @transaction.atomic
    def save(self, story_id, data, chapter_id=None):
        """Creează sau modifică un capitol și își înlocuiește alegerile (data['choices'] = [(text, număr)])."""
        fields = dict(number=data["number"], title=data["title"], content=data["content"], token_cost=data.get("token_cost"))
        if chapter_id is None:
            chapter = Chapters.objects.create(story_id=story_id, **fields)
        else:
            chapter = Chapters.objects.get(pk=chapter_id)
            for name, value in fields.items():
                setattr(chapter, name, value)
            chapter.save()
            chapter.choices.all().delete()
        Choices.objects.bulk_create([Choices(chapter=chapter, text=t, next_number=n, sort_order=i)
                                     for i, (t, n) in enumerate(data.get("choices", []))])
        return chapter

    def has_history(self, chapter_id):
        return ChapterUnlocks.objects.filter(chapter_id=chapter_id).exists() or ReadingProgress.objects.filter(chapter_id=chapter_id).exists()

    def delete(self, chapter_id):
        """Întoarce "soft" (ascuns, istoricul rămâne) sau "hard" (șters din baza de date)."""
        if self.has_history(chapter_id):
            Chapters.objects.filter(pk=chapter_id).update(is_deleted=True)
            return "soft"
        Chapters.objects.filter(pk=chapter_id).delete()
        return "hard"
