"""AccountApiController: utilizatori, profil, plăți, tranzacții de tokenuri, notificări."""
from django.http import JsonResponse

from servicii.dto import user_dto
from servicii.interfaces import IAuthService, IUserService
from web_mvc.api.base import ApiController, admin_only, get_only, own_data, post_only


class AccountApiController(ApiController):

    def __init__(self, auth: IAuthService, users: IUserService):
        self.auth, self.users = auth, users

    @get_only
    @admin_only
    def users_list(self, request):
        return JsonResponse(self.users.summaries(), safe=False)

    @get_only
    @own_data(allow_admin=True)
    def user(self, request, user_id):
        user, balance, subscription = self.users.profile(user_id)
        return JsonResponse(user_dto(user, balance, subscription))

    @get_only
    @own_data(allow_admin=True)
    def payments(self, request, user_id):
        return JsonResponse(self.users.payments_of(user_id), safe=False)

    @get_only
    @own_data(allow_admin=True)
    def transactions(self, request, user_id):
        return JsonResponse(self.users.transactions_of(user_id), safe=False)

    @get_only
    @own_data()
    def notifications(self, request, user_id):
        return JsonResponse(self.users.notifications_of(user_id))

    @post_only
    @own_data()
    def notifications_read(self, request, user_id):
        return JsonResponse(self.users.mark_notifications_read(user_id))
