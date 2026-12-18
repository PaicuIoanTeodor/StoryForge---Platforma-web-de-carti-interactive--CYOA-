"""Mapper automat entitate -> DTO (Laborator 7, ex. 2).
Câmpurile DTO-ului care au același nume ca atributele entității se copiază automat; cele diferite se definesc ca reguli proprii."""

from dataclasses import asdict, dataclass, fields


def map_to(dto_class, source, **custom):
    """Construiește dto_class din `source`. `custom` = {nume_câmp: valoare sau funcție(source)} pentru câmpurile fără corespondent direct."""
    values = {}
    for f in fields(dto_class):
        if f.name in custom:
            rule = custom[f.name]
            values[f.name] = rule(source) if callable(rule) else rule
        else:
            values[f.name] = getattr(source, f.name)
    return dto_class(**values)


@dataclass
class PlanDto:
    id: int
    name: str
    description: str
    price: float
    currency: str
    interval: str
    interval_label: str
    tokens_per_period: int
    unlimited_reading: bool
    is_active: bool


def to_plan_dto(plan):
    # id, name, description, currency, tokens_per_period, unlimited_reading, is_active -> copiate automat
    return map_to(PlanDto, plan,
                  price=lambda p: round(p.price_minor / 100, 2),
                  interval=lambda p: p.billing_interval,
                  interval_label=lambda p: p.get_billing_interval_display())


def plan_as_dict(plan):
    return asdict(to_plan_dto(plan))
