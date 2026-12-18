"""SubscriptionService – logica de business pentru planuri și plata abonamentelor."""
import re
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from servicii.cache import PLANS_ACTIVE, PLANS_ALL
from servicii import events as ev
from servicii.dto import plan_dto
from servicii.exceptions import BusinessValidationError, NotFoundError, PaymentError
from nivel_acces_date.subscription_accessor import PaymentAccessor, SubscriptionAccessor
from nivel_acces_date.subscription_plan_accessor import SubscriptionPlanAccessor
from nivel_acces_date.wallet_accessor import WalletAccessor
from servicii.interfaces import ICache, ICommandSender, IEventBus, IEventPublisher, IPaymentGateway, ISubscriptionService, IUserService
from servicii.log import get_logger, logged
from servicii.messaging.commands import SendPurchaseReceipt
from servicii.messaging.events import PlanUpdated
from servicii.messaging.topology import COMMAND_QUEUE

logger = get_logger("SubscriptionService")
PERIOD_DAYS = {"month": 30, "year": 365}


@logged
class SubscriptionService(ISubscriptionService):

    def __init__(self, user_service: IUserService, plans: SubscriptionPlanAccessor, subscriptions: SubscriptionAccessor, payments: PaymentAccessor,
                 wallets: WalletAccessor, gateway: IPaymentGateway, bus: IEventBus, cache: ICache,
                 publisher: IEventPublisher, sender: ICommandSender):
        self.user_service, self.plans, self.subscriptions = user_service, plans, subscriptions
        self.payments, self.wallets, self.gateway, self.bus, self.cache = payments, wallets, gateway, bus, cache
        self.publisher, self.sender = publisher, sender

    def list_active_plans(self):
        """Planurile active (modele DTO): din cache dacă există, altfel din baza de date (apoi se pun în cache)."""
        return self.cache.get_or_set(PLANS_ACTIVE, lambda: [plan_dto(p) for p in self.plans.get_active()])

    def list_all_plans(self):
        """Toate planurile, inclusiv cele dezactivate (pentru pagina de administrare)."""
        return self.cache.get_or_set(PLANS_ALL, lambda: [plan_dto(p) for p in self.plans.get_all()])

    def _plan_changed(self, plan_id):
        """Orice adăugare / modificare / ștergere de plan publică PlanUpdated; cache-ul îl invalidează un consumator (Laborator 13)."""
        self.publisher.publish(PlanUpdated(plan_id))

    def create_plan(self, data):
        plan = self.plans.add_entity(data)
        self._plan_changed(plan.id)
        logger.info("Plan creat: id=%s nume=%s preț=%s %s", plan.id, plan.name, plan.price_minor, plan.currency)
        return plan

    def update_plan(self, plan_id, data):
        plan = self.plans.update_entity(plan_id, data)
        if plan is None:
            raise NotFoundError("Planul nu există.")
        self._plan_changed(plan.id)
        logger.info("Plan modificat: id=%s nume=%s activ=%s", plan.id, plan.name, plan.is_active)
        return plan

    def deactivate_plan(self, plan_id):
        """Ștergere logică (Laborator 9): planul rămâne în baza de date, dar nu mai apare în lista planurilor active."""
        plan = self.plans.deactivate(plan_id)
        if plan is None:
            raise NotFoundError("Planul nu există.")
        self._plan_changed(plan.id)
        logger.warning("Plan dezactivat (ștergere logică): id=%s nume=%s", plan.id, plan.name)
        return plan

    def get_plan(self, plan_id):
        plan = self.plans.get_by_id(plan_id)
        if plan is None:
            raise NotFoundError("Planul nu există.")
        return plan

    def purchase(self, user_id, plan_id, card_number):
        """Plătește și activează un abonament: verifică utilizatorul, încasează, înregistrează plata,
        înlocuiește abonamentul vechi și creditează tokenurile planului; publică evenimentul SubscriptionPurchased."""
        user = self.user_service.require_active(user_id)
        plan = self.plans.get_by_id(plan_id)
        if plan is None or not plan.is_active:
            raise NotFoundError("Planul nu este disponibil.")
        last4 = re.sub(r"\D", "", card_number or "")[-4:] or None
        result = self.gateway.charge(plan.price_minor, plan.currency, card_number)
        base = dict(user_id=user_id, description=f"Abonament {plan.name}", amount_minor=plan.price_minor,
                    currency=plan.currency, card_last4=last4)
        if not result.ok:
            self.payments.add(status="failed", failure_reason=result.reason, **base)
            logger.warning("Plată eșuată user=%s plan=%s: %s", user_id, plan.id, result.reason)
            self.bus.publish(ev.Event(ev.PAYMENT_FAILED, "payment", None, result.reason, user_id, {"title": plan.name}))
            raise PaymentError(result.reason)
        now = timezone.now()
        with transaction.atomic():                      # abonament + plată + tokenuri se salvează împreună sau deloc
            self.subscriptions.cancel_active(user_id)
            sub = self.subscriptions.add(user_id, plan, now, now + timedelta(days=PERIOD_DAYS[plan.billing_interval]))
            payment = self.payments.add(status="succeeded", reference=result.reference, subscription=sub, **base)
            if plan.tokens_per_period:
                self.wallets.change(user_id, plan.tokens_per_period, "purchase", f"Tokenuri din abonamentul {plan.name}")
        logger.info("Abonament cumpărat user=%s plan=%s", user_id, plan.name)
        self.bus.publish(ev.Event(ev.SUBSCRIPTION_PURCHASED, "subscription", sub.id, plan.name, user_id, {"title": plan.name}))
        self.sender.send(COMMAND_QUEUE, SendPurchaseReceipt(payment.id, user_id, user.email, f"Abonament {plan.name}", plan.price_minor, plan.currency))
        return sub

    @staticmethod
    def monthly_price(plan):
        """Prețul echivalent pe lună (pentru a compara un plan lunar cu unul anual)."""
        return plan.price_minor * 30 / PERIOD_DAYS[plan.billing_interval]

    def upgrade(self, user_id, plan_id, card_number):
        """Trecere la un plan MAI SCUMP (sau primul abonament, dacă utilizatorul nu are unul): se plătește noul plan."""
        self.user_service.require_active(user_id)
        target = self.get_plan(plan_id)
        current = self.subscriptions.get_active(user_id)
        if current is not None:
            if current.plan_id == target.id:
                raise BusinessValidationError("Ai deja acest plan.")
            if self.monthly_price(target) <= self.monthly_price(current.plan):
                raise BusinessValidationError("Planul ales nu este mai scump decât cel curent; folosește downgrade.")
        return self.purchase(user_id, plan_id, card_number)

    def downgrade(self, user_id, plan_id):
        """Trecere la un plan MAI IEFTIN: fără plată nouă și fără tokenuri noi; noul plan păstrează sfârșitul perioadei plătite."""
        self.user_service.require_active(user_id)
        target = self.get_plan(plan_id)
        current = self.subscriptions.get_active(user_id)
        if current is None:
            raise BusinessValidationError("Nu ai un abonament de schimbat.")
        if current.plan_id == target.id:
            raise BusinessValidationError("Ai deja acest plan.")
        if not target.is_active:
            raise NotFoundError("Planul nu este disponibil.")
        if self.monthly_price(target) >= self.monthly_price(current.plan):
            raise BusinessValidationError("Planul ales nu este mai ieftin decât cel curent; folosește upgrade.")
        with transaction.atomic():
            self.subscriptions.cancel_active(user_id)
            sub = self.subscriptions.add(user_id, target, timezone.now(), current.period_end)
        self.bus.publish(ev.Event(ev.SUBSCRIPTION_CHANGED, "subscription", sub.id, f"{current.plan.name} → {target.name}",
                                  user_id, {"title": target.name}))
        return sub

    def cancel(self, user_id):
        """Anulează reînnoirea; abonamentul rămâne valabil până la sfârșitul perioadei plătite."""
        self.user_service.require_active(user_id)
        sub = self.subscriptions.get_active(user_id)
        if sub is None or sub.status != "active":
            raise BusinessValidationError("Nu ai un abonament activ de anulat.")
        self.subscriptions.cancel_active(user_id)
        self.bus.publish(ev.Event(ev.SUBSCRIPTION_CANCELED, "subscription", sub.id, sub.plan.name, user_id, {"title": sub.plan.name}))
