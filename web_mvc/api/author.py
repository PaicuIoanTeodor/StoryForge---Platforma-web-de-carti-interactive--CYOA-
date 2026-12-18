"""AuthorApiController: zona autorului – poveștile, capitolele și statisticile proprii."""
from django.http import JsonResponse

from servicii.dto import CHAPTER_DELETED
from servicii.interfaces import IAuthService, IStoryService
from web_mvc.api.base import (ApiController, body_json, get_only, get_or_post, get_or_put_or_delete, own_data, post_only, validated,
                              with_defaults)
from web_mvc.story_viewmodels import ChapterViewModel, MyStoryViewModel


class AuthorApiController(ApiController):

    def __init__(self, auth: IAuthService, stories: IStoryService):
        self.auth, self.stories = auth, stories

    @get_or_post
    @own_data()
    def my_stories(self, request, user_id):
        if request.method == "GET":
            return JsonResponse(self.stories.list_mine(user_id), safe=False)
        form = validated(MyStoryViewModel, with_defaults(body_json(request), language="ro", maturity_rating="all", status="draft",
                                                         default_chapter_cost=1))
        return JsonResponse(self.stories.create_mine(user_id, form.cleaned_data), status=201)

    @get_or_put_or_delete
    @own_data()
    def my_story(self, request, user_id, story_id):
        if request.method == "GET":
            return JsonResponse(self.stories.get_mine(user_id, story_id))
        if request.method == "DELETE":
            self.stories.delete_mine(user_id, story_id)
            return JsonResponse({"message": "Povestea a fost ștearsă."})
        current = self.stories.get_mine(user_id, story_id)             # câmpurile nespecificate rămân cele existente
        merged = with_defaults(body_json(request), **{k: current[k] for k in (
            "title", "slug", "synopsis", "language", "maturity_rating", "status")}, default_chapter_cost=current["chapter_cost"])
        form = validated(MyStoryViewModel, merged, story_id=story_id)
        return JsonResponse(self.stories.update_mine(user_id, story_id, form.cleaned_data))

    @post_only
    @own_data()
    def my_chapters(self, request, user_id, story_id):
        return self._save_chapter(request, user_id, story_id, None, 201)

    @get_or_put_or_delete
    @own_data()
    def my_chapter(self, request, user_id, story_id, chapter_id):
        if request.method == "GET":
            return JsonResponse(self.stories.get_chapter_mine(user_id, story_id, chapter_id))
        if request.method == "DELETE":
            mode = self.stories.delete_chapter_mine(user_id, story_id, chapter_id)
            return JsonResponse({"mode": mode, "message": CHAPTER_DELETED[mode]})
        return self._save_chapter(request, user_id, story_id, chapter_id, 200)

    def _save_chapter(self, request, user_id, story_id, chapter_id, status):
        form = validated(ChapterViewModel, ChapterViewModel.payload_from_json(body_json(request)), story_id=story_id, chapter_id=chapter_id)
        chapter = self.stories.save_chapter_mine(user_id, story_id, form.data_for_service, chapter_id)
        return JsonResponse({"id": chapter.id, "number": chapter.number, "title": chapter.title, "cost": chapter.cost()}, status=status)

    @get_only
    @own_data()
    def author_stats(self, request, user_id):
        return JsonResponse(self.stories.author_stats(user_id))
