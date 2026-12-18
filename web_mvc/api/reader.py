"""ReaderApiController: catalogul, citirea și activitatea cititorului (recenzii, favorite, „Continuă lectura”, raportări)."""
from django.http import JsonResponse

from servicii.interfaces import IAuthService, IEngagementService, IReadingService, IStoryService
from web_mvc.api.base import ApiController, body_json, get_only, own_data, post_only, put_or_delete


class ReaderApiController(ApiController):

    def __init__(self, auth: IAuthService, stories: IStoryService, reading: IReadingService, engagement: IEngagementService):
        self.auth, self.stories, self.reading, self.engagement = auth, stories, reading, engagement

    @get_only
    def stories_list(self, request):
        g = request.GET
        num = lambda key, default: int(g[key]) if g.get(key, "").isdigit() else default
        return JsonResponse(self.stories.search_catalog(g.get("q", ""), g.get("language", ""), g.get("sort", "new"),
                                                        num("page", 1), num("page_size", 6)))

    @get_only
    def story(self, request, slug):
        user = self.current(request, required=False)           # cu token, se arată și capitolele deja deblocate
        return JsonResponse(self.stories.get_story_for_reader(slug, user.id if user else None))

    @get_only
    def story_reviews(self, request, story_id):
        return JsonResponse(self.engagement.list_reviews(story_id), safe=False)

    @post_only
    @own_data()
    def open_chapter(self, request, user_id, chapter_id):
        return JsonResponse(self.reading.open_chapter(user_id, chapter_id))

    @put_or_delete
    @own_data()
    def my_review(self, request, user_id, story_id):
        if request.method == "DELETE":
            self.engagement.delete_review(user_id, story_id)
            return JsonResponse({"message": "Recenzia a fost ștearsă."})
        data = body_json(request)                              # regulile notei și ale comentariului sunt în EngagementService
        return JsonResponse(self.engagement.review(user_id, story_id, data.get("rating"), data.get("comment")))

    @get_only
    @own_data()
    def favorites(self, request, user_id):
        return JsonResponse({"stories": self.engagement.list_favorites(user_id), "ids": self.engagement.favorite_ids(user_id)})

    @put_or_delete
    @own_data()
    def favorite(self, request, user_id, story_id):
        return JsonResponse(self.engagement.set_favorite(user_id, story_id, request.method == "PUT"))

    @get_only
    @own_data()
    def continue_reading(self, request, user_id):
        return JsonResponse(self.engagement.continue_reading(user_id), safe=False)

    @post_only
    @own_data()
    def report_story(self, request, user_id, story_id):
        return JsonResponse(self.engagement.report(user_id, story_id, body_json(request).get("reason")), status=201)

    @get_only
    @own_data()
    def my_reports(self, request, user_id):
        return JsonResponse(self.engagement.my_reports(user_id), safe=False)
