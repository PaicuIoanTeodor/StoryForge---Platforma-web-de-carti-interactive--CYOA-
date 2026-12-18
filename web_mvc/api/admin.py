"""AdminApiController: moderare (raportări) și administrarea cache-ului – doar administrator."""
from django.http import JsonResponse

from servicii.dto import report_dto
from servicii.interfaces import IAuthService, ICache, IMessageBroker, IModerationService
from web_mvc.api.base import ApiController, admin_only, body_json, get_only, post_only


class AdminApiController(ApiController):

    def __init__(self, auth: IAuthService, moderation: IModerationService, cache: ICache,
                 broker: IMessageBroker):
        self.auth, self.moderation, self.cache, self.broker = auth, moderation, cache, broker

    @get_only
    @admin_only
    def reports(self, request):
        return JsonResponse([report_dto(r) | {"reporter": str(r.reporter), "author": str(r.story.author)}
                             for r in self.moderation.list(request.GET.get("status") or None)], safe=False)

    @post_only
    @admin_only
    def resolve_report(self, request, report_id):
        data = body_json(request)
        return JsonResponse(self.moderation.resolve(report_id, request.api_user.id, data.get("action"), data.get("note")), safe=False)

    @get_only
    @admin_only
    def cache_state(self, request):
        """Cheile din cache, minutele rămase până la expirare și contoarele hit / miss."""
        return JsonResponse(self.cache.stats())

    @post_only
    @admin_only
    def cache_clear(self, request):
        """Golește tot cache-ul (Clear); următoarea citire vine din baza de date."""
        self.cache.clear()
        return JsonResponse({"cleared": True})

    @get_only
    @admin_only
    def messaging_state(self, request):
        """Starea mesageriei (Laborator 13): brokerul folosit, cozile cu numărul de mesaje (inclusiv DLQ), exchange-urile și abonații lor."""
        return JsonResponse(self.broker.describe())
