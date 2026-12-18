"""DemoApiController: demonstrația duratelor de viață din Laboratorul 10 (activă doar cu DEMO_MODE)."""
from django.conf import settings
from django.http import JsonResponse

from servicii.container import get_provider
from servicii.exceptions import NotFoundError
from servicii.interfaces import IForumService
from web_mvc.api.base import ApiController, get_only


class DemoApiController(ApiController):

    def __init__(self, forum: IForumService):
        self.forum = forum

    @get_only
    def di_demo(self, request):
        """Rezolvă de două ori același serviciu în cererea curentă și arată dacă instanțele coincid."""
        if not settings.DEMO_MODE:
            raise NotFoundError("Demonstrația este dezactivată.")
        first, second = request.di_scope.resolve(IForumService), request.di_scope.resolve(IForumService)
        provider = get_provider()
        return JsonResponse({
            "lifetime": settings.DI_LIFETIME,
            "first_resolve_serial": first._di_serial, "second_resolve_serial": second._di_serial,
            "same_instance_in_request": first is second,
            "controller_got_same_instance": self.forum is first,
            "controller_serial": self._di_serial,
            "forum_service_created_total": provider.created["ForumService"],
            "created_total": dict(provider.created)})
