"""AdminStoriesController: povești – CRUD, blocare cu motiv, ștergere logică, restaurare (capitolele sunt în chapters.py)."""
from django.contrib import messages
from django.shortcuts import redirect, render

from servicii.interfaces import IStoryService
from web_mvc.admin_area.common import TEMPLATES, get_only, get_or_post, post_only, service_errors, story_page
from web_mvc.controllers import handle_db_errors
from web_mvc.story_viewmodels import ReasonViewModel, StoryCreateViewModel


class AdminStoriesController:

    def __init__(self, stories: IStoryService):
        self.stories = stories

    # ---------------- povești ----------------
    @get_only
    @handle_db_errors
    def stories_list(self, request):
        show_deleted = request.GET.get("sterse") == "1"
        return render(request, TEMPLATES + "stories.html", {"stories": self.stories.list_for_admin(include_deleted=show_deleted),
                                                            "show_deleted": show_deleted, "nav": "stories"})

    @get_only
    @handle_db_errors
    def story_details(self, request, story_id):
        story = self.stories.get(story_id)
        return render(request, TEMPLATES + "story_details.html", {
            "story": story, "chapters": self.stories.get_chapters(story_id), "form": ReasonViewModel(), "nav": "stories"})

    @get_or_post
    def story_create(self, request):
        return self.story_create_post(request) if request.method == "POST" else self.story_create_get(request)

    @get_only
    @handle_db_errors
    def story_create_get(self, request):
        return render(request, TEMPLATES + "story_form.html", {"form": StoryCreateViewModel(), "title": "Poveste nouă", "nav": "stories"})

    @post_only
    @handle_db_errors
    def story_create_post(self, request):
        form = StoryCreateViewModel(request.POST)
        if not form.is_valid():
            return render(request, TEMPLATES + "story_form.html", {"form": form, "title": "Poveste nouă", "nav": "stories"})
        story = self.stories.create(form.cleaned_data)
        messages.success(request, f"Povestea „{story.title}” a fost creată.")
        return redirect(story_page(story.id))

    @get_or_post
    def story_edit(self, request, story_id):
        return self.story_edit_post(request, story_id) if request.method == "POST" else self.story_edit_get(request, story_id)

    @get_only
    @handle_db_errors
    def story_edit_get(self, request, story_id):
        story = self.stories.get(story_id, include_deleted=False)
        return render(request, TEMPLATES + "story_form.html", {
            "form": StoryCreateViewModel.from_entity(story), "title": f"Editare: {story.title}", "nav": "stories"})

    @post_only
    @handle_db_errors
    def story_edit_post(self, request, story_id):
        story = self.stories.get(story_id, include_deleted=False)
        form = StoryCreateViewModel(request.POST, story_id=story.id)
        if not form.is_valid():
            return render(request, TEMPLATES + "story_form.html", {"form": form, "title": f"Editare: {story.title}", "nav": "stories"})
        self.stories.update(story.id, form.cleaned_data)
        messages.success(request, "Modificările au fost salvate.")
        return redirect(story_page(story.id))

    @post_only
    @service_errors(story_page)
    @handle_db_errors
    def story_delete(self, request, story_id):
        self.stories.delete(story_id)
        messages.success(request, "Povestea a fost ștearsă (logic); poate fi restaurată din lista cu povești șterse.")
        return redirect("/admin-panel/povesti/")

    @post_only
    @service_errors(story_page)
    @handle_db_errors
    def story_restore(self, request, story_id):
        self.stories.restore(story_id)
        messages.success(request, "Povestea a fost restaurată.")
        return redirect(story_page(story_id))

    @post_only
    @service_errors(story_page)
    @handle_db_errors
    def story_block(self, request, story_id):
        form = ReasonViewModel(request.POST)
        if not form.is_valid():
            messages.error(request, "Motivul blocării este obligatoriu (cel puțin 5 caractere).")
        else:
            self.stories.block(story_id, form.cleaned_data["reason"])
            messages.success(request, "Povestea a fost blocată.")
        return redirect(story_page(story_id))

    @post_only
    @service_errors(story_page)
    @handle_db_errors
    def story_unblock(self, request, story_id):
        self.stories.unblock(story_id)
        messages.success(request, "Povestea a fost deblocată.")
        return redirect(story_page(story_id))
