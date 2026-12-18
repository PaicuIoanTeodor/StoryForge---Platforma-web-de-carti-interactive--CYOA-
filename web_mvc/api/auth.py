"""AuthApiController: /api/login și /api/me."""
from django.conf import settings
from django.http import JsonResponse

from servicii.dto import user_dto
from servicii.interfaces import IAuthService, IUserService
from web_mvc.api.base import ApiController, authenticated, body_json, get_only, post_only


class AuthApiController(ApiController):

    def __init__(self, auth: IAuthService, users: IUserService):
        self.auth, self.users = auth, users

    @post_only
    def login(self, request):
        """Întoarce doar tokenul (API fără sesiune); sesiunea din browser se creează pe gazda MVC (/login/)."""
        data = body_json(request)
        user, token = self.auth.login(data.get("username"), data.get("password"))
        return JsonResponse({"token": token, "token_type": "Bearer", "expires_in": settings.TOKEN_SECONDS, "user": user_dto(user)})

    @get_only
    @authenticated
    def me(self, request):
        user, balance, subscription = self.users.profile(request.api_user.id)
        return JsonResponse(user_dto(user, balance, subscription))
