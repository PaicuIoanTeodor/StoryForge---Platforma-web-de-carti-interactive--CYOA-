"""TokenPackService – cumpărarea unui pachet de tokenuri (plată simplă, fără abonament)."""
import re

from django.db import transaction

from servicii import events as ev
from servicii.dto import token_pack_dto
from servicii.exceptions import NotFoundError, PaymentError
from nivel_acces_date.subscription_accessor import PaymentAccessor
from nivel_acces_date.token_pack_accessor import TokenPackAccessor
from nivel_acces_date.wallet_accessor import WalletAccessor
from servicii.interfaces import ICommandSender, IEventBus, IPaymentGateway, ITokenPackService, IUserService
from servicii.log import get_logger, logged
from servicii.messaging.commands import SendPurchaseReceipt
from servicii.messaging.topology import COMMAND_QUEUE

logger = get_logger("TokenPackService")


@logged
class TokenPackService(ITokenPackService):

    def __init__(self, user_service: IUserService, packs: TokenPackAccessor, payments: PaymentAccessor, wallets: WalletAccessor,
                 gateway: IPaymentGateway, bus: IEventBus, sender: ICommandSender):
        self.user_service, self.packs, self.payments, self.wallets, self.gateway, self.bus = user_service, packs, payments, wallets, gateway, bus
        self.sender = sender

    def list_active(self):
        return [token_pack_dto(p) for p in self.packs.get_active()]

    def buy(self, user_id, pack_id, card_number):
        user = self.user_service.require_active(user_id)
        pack = self.packs.get_by_id(pack_id)
        if pack is None or not pack.is_active:
            raise NotFoundError("Pachetul nu este disponibil.")
        result = self.gateway.charge(pack.price_minor, pack.currency, card_number)
        base = dict(user_id=user_id, description=f"Pachet {pack.name}", amount_minor=pack.price_minor, currency=pack.currency,
                    card_last4=re.sub(r"\D", "", card_number or "")[-4:] or None)
        if not result.ok:
            self.payments.add(status="failed", failure_reason=result.reason, **base)
            self.bus.publish(ev.Event(ev.PAYMENT_FAILED, "payment", None, result.reason, user_id, {"title": pack.name}))
            raise PaymentError(result.reason)
        with transaction.atomic():                       # plata și tokenurile se salvează împreună sau deloc
            payment = self.payments.add(status="succeeded", reference=result.reference, **base)
            balance = self.wallets.change(user_id, pack.tokens, "pack", f"Pachet {pack.name}")
        logger.info("Pachet cumpărat user=%s pachet=%s", user_id, pack.name)
        self.bus.publish(ev.Event(ev.TOKENS_PURCHASED, "payment", None, str(pack.tokens), user_id, {"title": pack.name}))
        self.sender.send(COMMAND_QUEUE, SendPurchaseReceipt(payment.id, user_id, user.email, f"Pachet {pack.name}", pack.price_minor, pack.currency))
        return {"message": f"Ai primit {pack.tokens} tokenuri.", "balance": balance}
