"""SubscriptionAccessor și PaymentAccessor – abonamentele și plățile utilizatorilor."""
from django.db.models import Sum
from django.utils import timezone

from librarie_modele.models import Payments, Subscriptions


class SubscriptionAccessor:

    def get_active(self, user_id):
        """Abonamentul valabil acum (activ sau anulat, dar neexpirat); cel mai recent."""
        return (Subscriptions.objects.select_related("plan")
                .filter(user_id=user_id, status__in=["active", "canceled"], period_end__gt=timezone.now()).first())

    def cancel_active(self, user_id):
        return Subscriptions.objects.filter(user_id=user_id, status="active").update(status="canceled")

    def add(self, user_id, plan, start, end):
        return Subscriptions.objects.create(user_id=user_id, plan=plan, period_start=start, period_end=end)

    def get_by_user(self, user_id):
        return list(Subscriptions.objects.select_related("plan").filter(user_id=user_id))


class PaymentAccessor:

    def add(self, **fields):
        return Payments.objects.create(**fields)

    def get_by_user(self, user_id):
        return list(Payments.objects.filter(user_id=user_id))

    def get_all(self, status=None):
        qs = Payments.objects.select_related("user")
        return list(qs.filter(status=status) if status else qs)

    def revenue_minor(self):
        return Payments.objects.filter(status="succeeded").aggregate(t=Sum("amount_minor"))["t"] or 0
