"""ForumApiController: subiecte și mesaje (citirea este publică; scrierea cere token)."""
from django.http import JsonResponse

from servicii.interfaces import IAuthService, IForumService
from web_mvc.api.base import ApiController, authenticated, body_json, delete_only, get_only, get_or_delete, own_data, post_only


class ForumApiController(ApiController):

    def __init__(self, auth: IAuthService, forum: IForumService):
        self.auth, self.forum = auth, forum

    @get_only
    def threads(self, request):
        return JsonResponse({"categories": self.forum.categories(), "threads": self.forum.list_threads(request.GET.get("category", ""))})

    @get_or_delete
    def thread(self, request, thread_id):
        if request.method == "DELETE":
            self.forum.delete_thread(self.current(request), thread_id)
            return JsonResponse({"message": "Subiectul a fost șters."})
        return JsonResponse(self.forum.get_thread(thread_id))

    @post_only
    @own_data()
    def create_thread(self, request, user_id):
        d = body_json(request)
        return JsonResponse(self.forum.create_thread(user_id, d.get("title"), d.get("category", "general"), d.get("body"), d.get("story_id")),
                            status=201)

    @post_only
    @own_data()
    def reply(self, request, user_id, thread_id):
        return JsonResponse(self.forum.reply(user_id, thread_id, body_json(request).get("body")), status=201)

    @delete_only
    @authenticated
    def post(self, request, post_id):
        self.forum.delete_post(request.api_user, post_id)
        return JsonResponse({"message": "Mesajul a fost șters."})
