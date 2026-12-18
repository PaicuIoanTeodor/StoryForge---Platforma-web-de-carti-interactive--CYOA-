"""ViewModel-ul planului de abonament (Laboratorul 5; echivalentul clasei CompanyViewModel).

Un ViewModel conține doar datele de care are nevoie ecranul și regulile de validare, nu entitatea din baza de date:
  - casete text:        name, description, provider_price_id
  - liste de selecție:  billing_interval, currency
  - numere:             price (în lei/euro, se salvează în unități minore), tokens_per_period
  - checkbox-uri:       unlimited_reading, is_active
"""

from django import forms

from librarie_modele.models import SubscriptionPlans

MESSAGES_RO = {   # mesaje de validare în română (nu depind de fișierele de limbă ale lui Django)
    "required": "Câmpul este obligatoriu.",
    "invalid": "Valoare invalidă.",
    "invalid_choice": "Alegere invalidă.",
    "min_value": "Valoarea trebuie să fie cel puțin %(limit_value)s.",
    "max_value": "Valoarea trebuie să fie cel mult %(limit_value)s.",
    "max_digits": "Cel mult %(max)s cifre în total.",
    "max_decimal_places": "Cel mult %(max)s zecimale.",
    "max_whole_digits": "Cel mult %(max)s cifre înainte de virgulă.",
}
CONTROL = {"class": "form-control"}
SELECT = {"class": "form-select"}
CHECK = {"class": "form-check-input"}
PLAN_FIELD = SubscriptionPlans._meta.get_field


class SubscriptionPlanViewModel(forms.Form):
    name = forms.CharField(error_messages=MESSAGES_RO, label="Nume", max_length=80, widget=forms.TextInput(attrs=CONTROL))
    description = forms.CharField(error_messages=MESSAGES_RO, label="Descriere", max_length=500, required=False,
                                  widget=forms.TextInput(attrs=CONTROL))
    billing_interval = forms.ChoiceField(error_messages=MESSAGES_RO, label="Perioada de facturare",
                                         choices=PLAN_FIELD("billing_interval").choices, initial="month",
                                         widget=forms.Select(attrs=SELECT))
    currency = forms.ChoiceField(error_messages=MESSAGES_RO, label="Moneda", choices=PLAN_FIELD("currency").choices,
                                 initial="RON", widget=forms.Select(attrs=SELECT))
    price = forms.DecimalField(error_messages=MESSAGES_RO, label="Preț", min_value=0, max_value=99999, max_digits=7,
                               decimal_places=2, widget=forms.NumberInput(attrs={**CONTROL, "step": "0.01"}))
    tokens_per_period = forms.IntegerField(error_messages=MESSAGES_RO, label="Tokenuri incluse pe perioadă", min_value=0,
                                           max_value=100000, initial=0, widget=forms.NumberInput(attrs=CONTROL))
    unlimited_reading = forms.BooleanField(error_messages=MESSAGES_RO, label="Citire nelimitată", required=False,
                                           widget=forms.CheckboxInput(attrs=CHECK))
    provider_price_id = forms.CharField(error_messages=MESSAGES_RO, label="Id preț la procesatorul de plăți",
                                        max_length=100, required=False, widget=forms.TextInput(attrs=CONTROL))
    is_active = forms.BooleanField(error_messages=MESSAGES_RO, label="Plan activ (poate fi ales de clienți)",
                                   required=False, initial=True, widget=forms.CheckboxInput(attrs=CHECK))

    def clean(self):
        data = super().clean()
        if data.get("price") is not None:
            data["price_minor"] = int(data["price"] * 100)             # 19.99 -> 1999 (unități minore)
        if data.get("tokens_per_period") == 0 and not data.get("unlimited_reading") and "tokens_per_period" in data:
            self.add_error("tokens_per_period", "Planul trebuie să includă tokenuri sau citire nelimitată.")
        return data

    @classmethod
    def from_entity(cls, plan):
        """ViewModel inițializat cu datele unui plan existent (pentru Edit, acțiunea GET)."""
        return cls(initial={
            "name": plan.name, "description": plan.description, "billing_interval": plan.billing_interval,
            "currency": plan.currency, "price": f"{plan.price_minor / 100:.2f}", "tokens_per_period": plan.tokens_per_period,
            "unlimited_reading": plan.unlimited_reading, "provider_price_id": plan.provider_price_id,
            "is_active": plan.is_active})
