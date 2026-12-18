"""Procesatorul de plăți (simulat). Interfața permite înlocuirea lui cu unul real (Stripe etc.) fără a schimba serviciile.

Reguli pentru cardurile de test:  16 cifre; cardul care se termină în 0002 este refuzat; cardul care se termină în 9995 are fonduri insuficiente.
"""
import re
import uuid
from dataclasses import dataclass

from servicii.interfaces import IPaymentGateway


@dataclass
class PaymentResult:
    ok: bool
    reference: str | None = None
    reason: str | None = None


class FakePaymentGateway(IPaymentGateway):

    def charge(self, amount_minor, currency, card_number):
        digits = re.sub(r"[\s-]", "", card_number or "")
        if not re.fullmatch(r"\d{16}", digits):
            return PaymentResult(False, reason="Număr de card invalid (sunt necesare 16 cifre).")
        if digits.endswith("0002"):
            return PaymentResult(False, reason="Card refuzat de bancă.")
        if digits.endswith("9995"):
            return PaymentResult(False, reason="Fonduri insuficiente.")
        return PaymentResult(True, reference="pay_" + uuid.uuid4().hex[:16])
