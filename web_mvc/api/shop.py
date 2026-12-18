"""ShopApiController: planuri de abonament, abonamente și pachete de tokenuri.

    GET  /api/plans[?all=1]   POST /api/plans            GET | PUT | DELETE /api/plans/<id>       (scrierea = doar administrator)
    GET  /api/token-packs
    POST /api/users/<id>/upgrade/<plan_id> | downgrade/<plan_id> | cancel | token-packs/<pack_id>/buy
"""
from django.http import JsonResponse

from servicii.dto import plan_dto
from servicii.interfaces import IAuthService, ISubscriptionService, ITokenPackService
from web_mvc.api.base import (ApiController, body_json, get_only, get_or_post, get_or_put_or_delete, own_data, post_only,
                              validated)
from web_mvc.viewmodels import SubscriptionPlanViewModel


class ShopApiController(ApiController):

    def __init__(self, auth: IAuthService, subscriptions: ISubscriptionService, token_packs: ITokenPackService):
        self.auth, self.subscriptions, self.token_packs = auth, subscriptions, token_packs

    @get_or_post
    def plans(self, request):
        if request.method == "GET":
            if request.GET.get("all"):                         # ?all=1 – și planurile dezactivate (doar administrator)
                self.require_admin(request)
                return JsonResponse(self.subscriptions.list_all_plans(), safe=False)
            return JsonResponse(self.subscriptions.list_active_plans(), safe=False)
        self.require_admin(request)
        return self._save_plan(request, None, 201)

    @get_or_put_or_delete
    def plan(self, request, plan_id):
        if request.method == "GET":
            return JsonResponse(plan_dto(self.subscriptions.get_plan(plan_id)))
        self.require_admin(request)
        if request.method == "DELETE":                         # ștergere logică: is_active = false
            return JsonResponse(plan_dto(self.subscriptions.deactivate_plan(plan_id)))
        return self._save_plan(request, plan_id, 200)

    def _save_plan(self, request, plan_id, status):
        """Post / Put: același ViewModel ca în pagina MVC, deci aceleași reguli de validare."""
        data = validated(SubscriptionPlanViewModel, body_json(request)).cleaned_data
        plan = self.subscriptions.update_plan(plan_id, data) if plan_id else self.subscriptions.create_plan(data)
        return JsonResponse(plan_dto(plan), status=status)

    @get_only
    def token_packs_list(self, request):
        return JsonResponse(self.token_packs.list_active(), safe=False)

    @post_only
    @own_data()
    def upgrade(self, request, user_id, plan_id):
        sub = self.subscriptions.upgrade(user_id, plan_id, body_json(request).get("card_number"))
        return JsonResponse({"message": f"Abonamentul „{sub.plan.name}” este activ.", "subscription_id": sub.id,
                             "period_end": sub.period_end.isoformat()}, status=201)

    @post_only
    @own_data()
    def downgrade(self, request, user_id, plan_id):
        sub = self.subscriptions.downgrade(user_id, plan_id)
        return JsonResponse({"message": f"Ai trecut la „{sub.plan.name}”.", "subscription_id": sub.id, "period_end": sub.period_end.isoformat()})

    @post_only
    @own_data()
    def cancel(self, request, user_id):
        self.subscriptions.cancel(user_id)
        return JsonResponse({"message": "Reînnoirea a fost anulată; abonamentul rămâne valabil până la sfârșitul perioadei."})

    @post_only
    @own_data()
    def buy_pack(self, request, user_id, pack_id):
        return JsonResponse(self.token_packs.buy(user_id, pack_id, body_json(request).get("card_number")), status=201)
