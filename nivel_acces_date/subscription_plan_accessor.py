"""SubscriptionPlanAccessor – accesul la datele planurilor de abonament (modelul SubscriptionPlans)."""

from librarie_modele.models import SubscriptionPlans



class SubscriptionPlanAccessor:

    def get_all(self):
        """Toate planurile (ordonate după perioadă și preț)."""
        return list(SubscriptionPlans.objects.all())

    def get_by_id(self, plan_id):
        """Planul cu id-ul dat sau None."""
        return SubscriptionPlans.objects.filter(pk=plan_id).first()

    @staticmethod
    def _fields(data):
        return {"name": data["name"], "description": data.get("description") or None,
                "price_minor": data["price_minor"], "currency": data["currency"],
                "billing_interval": data["billing_interval"], "tokens_per_period": data["tokens_per_period"],
                "unlimited_reading": data.get("unlimited_reading", False),
                "provider_price_id": data.get("provider_price_id") or None, "is_active": data.get("is_active", False)}

    def add_entity(self, data):
        """AddEntity: inserează un plan nou; întoarce entitatea creată (cu id și created_at)."""
        plan = SubscriptionPlans.objects.create(**self._fields(data))
        return plan

    def update_entity(self, plan_id, data):
        """UpdateEntity: modifică planul cu id-ul dat; întoarce planul sau None dacă nu există."""
        plan = self.get_by_id(plan_id)
        if plan is None:
            return None
        for name, value in self._fields(data).items():
            setattr(plan, name, value)
        plan.save()
        return plan

    def get_active(self):
        """Planurile pe care le poate alege un client."""
        return list(SubscriptionPlans.objects.filter(is_active=True))

    def deactivate(self, plan_id):
        """Ștergere logică: planul rămâne în baza de date (abonamentele existente îl referă), dar nu mai poate fi ales."""
        plan = self.get_by_id(plan_id)
        if plan is None:
            return None
        plan.is_active = False
        plan.save(update_fields=["is_active"])
        return plan
