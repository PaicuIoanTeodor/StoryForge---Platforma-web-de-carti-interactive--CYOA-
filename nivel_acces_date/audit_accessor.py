"""AuditAccessor și NotificationAccessor – scrise de consumatorii de evenimente."""
from librarie_modele.models import AuditLogs, Notifications


class AuditAccessor:

    def add(self, event, entity, entity_id, detail):
        return AuditLogs.objects.create(event=event, entity=entity, entity_id=entity_id, detail=(detail or "")[:500])

    def get_recent(self, limit=100):
        return list(AuditLogs.objects.all()[:limit])


class NotificationAccessor:

    def add(self, user_id, message):
        return Notifications.objects.create(user_id=user_id, message=message[:500])

    def get_by_user(self, user_id, limit=30):
        return list(Notifications.objects.filter(user_id=user_id)[:limit])

    def unread_count(self, user_id):
        return Notifications.objects.filter(user_id=user_id, is_read=False).count()

    def mark_all_read(self, user_id):
        return Notifications.objects.filter(user_id=user_id, is_read=False).update(is_read=True)
