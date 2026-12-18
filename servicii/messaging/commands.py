"""Comenzile (Laborator 13, Ex. 2). Spre deosebire de eveniment, o comandă are numele la imperativ: cere cuiva să facă ceva
(exact un destinatar: Worker-ul care o preia din coadă)."""
from dataclasses import asdict, dataclass

from servicii.messaging.topology import COMMAND_QUEUE


@dataclass(frozen=True)
class SendPurchaseReceipt:
    """Trimite clientului chitanța (e-mail) pentru o plată reușită."""
    payment_id: int
    user_id: int
    email: str
    title: str
    amount_minor: int
    currency: str


COMMAND_TYPES = {SendPurchaseReceipt.__name__: SendPurchaseReceipt}
QUEUES = {SendPurchaseReceipt: COMMAND_QUEUE}


def to_message(command):
    return {"type": type(command).__name__, **asdict(command)}


def from_message(message):
    data = dict(message)
    cls = COMMAND_TYPES.get(data.pop("type", None))
    if cls is None:
        raise ValueError(f"Comandă necunoscută: {message.get('type')!r}")
    return cls(**data)
