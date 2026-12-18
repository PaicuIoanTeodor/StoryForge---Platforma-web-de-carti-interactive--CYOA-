"""Cei trei consumatori independenți ai evenimentelor (bonus): fiecare face un singur lucru și nu știe de ceilalți."""
import logging

from nivel_acces_date.audit_accessor import AuditAccessor, NotificationAccessor
from servicii import events as ev

logger = logging.getLogger("storyforge.events")


def audit_consumer(event):
    """Consumator 1 – scrie evenimentul în tabelul audit_logs."""
    AuditAccessor().add(event.type, event.entity, event.entity_id, event.detail)


NOTIFICATION_TEXT = {
    ev.USER_BANNED: "Contul tău a fost blocat. Motiv: {detail}",
    ev.USER_UNBANNED: "Contul tău a fost reactivat.",
    ev.STORY_CREATED: "Povestea „{title}” a fost salvată în contul tău de autor.",
    ev.STORY_BLOCKED: "Povestea ta „{title}” a fost blocată. Motiv: {detail}",
    ev.STORY_UNBLOCKED: "Povestea ta „{title}” a fost deblocată.",
    ev.STORY_DELETED: "Povestea ta „{title}” a fost ștearsă de administrator.",
    ev.SUBSCRIPTION_PURCHASED: "Abonamentul „{title}” este activ. Plata a fost înregistrată.",
    ev.SUBSCRIPTION_CANCELED: "Abonamentul „{title}” a fost anulat; rămâne valabil până la sfârșitul perioadei.",
    ev.SUBSCRIPTION_CHANGED: "Abonamentul tău a fost schimbat: {detail}.",
    ev.REVIEW_ADDED: "Povestea ta „{title}” a primit o recenzie: {detail}.",
    ev.REPORT_RESOLVED: "Raportarea ta pentru „{title}” a fost {detail}.",
    ev.TOKENS_PURCHASED: "Pachetul „{title}” a fost cumpărat: +{detail} tokenuri.",
    ev.PAYMENT_FAILED: "Plata a eșuat: {detail}",
}


def notification_consumer(event):
    """Consumator 2 – creează o notificare pentru utilizatorul vizat de eveniment."""
    template = NOTIFICATION_TEXT.get(event.type)
    if template and event.user_id:
        NotificationAccessor().add(event.user_id, template.format(detail=event.detail, title=event.data.get("title", "")))


def log_consumer(event):
    """Consumator 3 – scrie evenimentul în jurnalul aplicației (fișierul logs/storyforge.log)."""
    logger.info("EVENT %s %s#%s user=%s %s", event.type, event.entity, event.entity_id, event.user_id, event.detail)
