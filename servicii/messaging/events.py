"""Evenimentele tipizate (Laborator 13, Ex. 1). Un eveniment descrie un FAPT, deci are numele la timpul trecut,
și conține doar datele de care au nevoie consumatorii (de regulă id-ul entității)."""
from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class PlanUpdated:
    """Un plan de abonament a fost creat, modificat sau dezactivat."""
    plan_id: int | None = None


@dataclass(frozen=True)
class StoryCatalogChanged:
    """Catalogul poveștilor s-a schimbat (poveste nouă / modificată / blocată / ștearsă sau recenzie nouă)."""
    story_id: int | None = None
    reason: str = ""


EVENT_TYPES = {cls.__name__: cls for cls in (PlanUpdated, StoryCatalogChanged)}


def to_message(event):
    """Evenimentul ca dicționar JSON-serializabil, cu numele tipului (pentru exchange-ul fanout)."""
    return {"type": type(event).__name__, **asdict(event)}


def from_message(message):
    data = dict(message)
    cls = EVENT_TYPES.get(data.pop("type", None))
    if cls is None:
        raise ValueError(f"Tip de eveniment necunoscut: {message.get('type')!r}")
    return cls(**data)
