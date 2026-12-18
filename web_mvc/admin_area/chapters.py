"""AdminChaptersController: capitolele unei povești – CRUD (ștergere fizică sau logică, după cum capitolul are sau nu istoric)."""
from django.contrib import messages
from django.http import Http404
from django.shortcuts import redirect, render

from servicii.dto import CHAPTER_DELETED
from servicii.interfaces import IStoryService
from web_mvc.admin_area.common import TEMPLATES, get_or_post, post_only, service_errors, story_page
from web_mvc.controllers import handle_db_errors
from web_mvc.story_viewmodels import ChapterViewModel


class AdminChaptersController:

    def __init__(self, stories: IStoryService):
        self.stories = stories

    @get_or_post
    def chapter_create(self, request, story_id):
        return self._chapter_form(request, story_id, None)

    @get_or_post
    def chapter_edit(self, request, story_id, chapter_id):
        return self._chapter_form(request, story_id, chapter_id)

    @handle_db_errors
    def _chapter_form(self, request, story_id, chapter_id):
        story = self.stories.get(story_id, include_deleted=False)
        chapter = self.stories.get_chapter(chapter_id) if chapter_id else None
        if chapter is not None and chapter.story_id != story.id:
            raise Http404("Capitolul nu aparține poveștii")
        if request.method == "POST":
            form = ChapterViewModel(request.POST, story_id=story.id, chapter_id=chapter_id)
            if form.is_valid():
                self.stories.save_chapter(story.id, form.data_for_service, chapter_id)
                messages.success(request, "Capitolul a fost salvat.")
                return redirect(story_page(story.id))
        else:
            form = (ChapterViewModel.from_entity(chapter, self.stories.chapter_choices(chapter.id)) if chapter
                    else ChapterViewModel(story_id=story.id))
        return render(request, TEMPLATES + "chapter_form.html", {
            "form": form, "story": story, "title": "Capitol nou" if chapter is None else f"Editare capitol {chapter.number}", "nav": "stories"})

    @post_only
    @service_errors(story_page)
    @handle_db_errors
    def chapter_delete(self, request, story_id, chapter_id):
        chapter = self.stories.get_chapter(chapter_id)
        if chapter.story_id != story_id:
            raise Http404("Capitolul nu aparține poveștii")
        mode = self.stories.delete_chapter(chapter_id)
        messages.success(request, CHAPTER_DELETED[mode])
        return redirect(story_page(story_id))
