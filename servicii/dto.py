"""Modelele returnate de API (DTO), diferite de entitățile din baza de date – „mapper-ul” de la entitate la model de controller."""
from servicii.mapper import plan_as_dict

CHAPTER_DELETED = {"hard": "Capitolul a fost șters definitiv.",
                   "soft": "Capitolul are cititori sau deblocări, deci a fost ascuns (ștergere logică); istoricul plăților rămâne."}


def plan_dto(plan):
    """Planul se mapează automat prin servicii.mapper (vezi PlanDto)."""
    return plan_as_dict(plan)


def story_dto(story):
    return {"id": story.id, "slug": story.slug, "title": story.title, "author_id": story.author_id, "author": str(story.author), "synopsis": story.synopsis,
            "language": story.language, "maturity": story.get_maturity_rating_display(), "rating": float(story.rating_avg),
            "chapter_cost": story.default_chapter_cost}


def chapter_summary_dto(chapter, unlocked):
    return {"id": chapter.id, "number": chapter.number, "title": chapter.title, "cost": chapter.cost(), "unlocked": unlocked}


def user_dto(user, balance=0, subscription=None):
    return {"id": user.id, "username": user.username, "name": str(user), "role": user.role, "status": user.status,
            "is_banned": user.status == "suspended", "ban_reason": user.ban_reason if user.status == "suspended" else None,
            "wallet_balance": balance,
            "subscription": None if subscription is None else {
                "plan": subscription.plan.name, "status": subscription.status, "unlimited_reading": subscription.plan.unlimited_reading,
                "period_end": subscription.period_end.isoformat()}}


def payment_dto(p):
    return {"id": p.id, "description": p.description, "amount": round(p.amount_minor / 100, 2), "currency": p.currency,
            "status": p.status, "card_last4": p.card_last4, "failure_reason": p.failure_reason, "created_at": p.created_at.isoformat()}


def user_summary_dto(user):
    """Intrarea din selectorul de utilizatori (doar administrator)."""
    return {"id": user.id, "name": str(user), "status": user.status}


def notification_dto(n):
    return {"id": n.id, "message": n.message, "is_read": n.is_read, "created_at": n.created_at.isoformat()}


def transaction_dto(t):
    return {"id": t.id, "amount": t.amount, "kind": t.kind, "description": t.description, "created_at": t.created_at.isoformat()}


def my_story_dto(story, chapters=None):
    """Povestea văzută de autorul ei: include starea (ciornă / publicată), blocarea și, opțional, capitolele."""
    dto = {"id": story.id, "slug": story.slug, "title": story.title, "synopsis": story.synopsis, "language": story.language,
           "maturity_rating": story.maturity_rating, "status": story.status, "chapter_cost": story.default_chapter_cost,
           "is_blocked": story.is_blocked, "block_reason": story.block_reason if story.is_blocked else None}
    if chapters is not None:
        dto["chapters"] = [{"id": c.id, "number": c.number, "title": c.title, "cost": c.cost()} for c in chapters]
    return dto


def review_dto(review):
    return {"id": review.id, "user_id": review.user_id, "user": str(review.user), "rating": review.rating, "comment": review.comment,
            "created_at": review.created_at.isoformat()}


def token_pack_dto(pack):
    return {"id": pack.id, "name": pack.name, "tokens": pack.tokens, "price": round(pack.price_minor / 100, 2), "currency": pack.currency}


def progress_dto(progress):
    return {"story": {"slug": progress.story.slug, "title": progress.story.title},
            "chapter": {"id": progress.chapter_id, "number": progress.chapter.number, "title": progress.chapter.title},
            "updated_at": progress.updated_at.isoformat()}


def report_dto(report):
    return {"id": report.id, "story": {"id": report.story_id, "title": report.story.title}, "reason": report.reason,
            "status": report.status, "resolution": report.resolution, "created_at": report.created_at.isoformat()}
