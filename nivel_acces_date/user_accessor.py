"""UserAccessor – utilizatorii (autori, cititori), inclusiv blocarea (ban) cu motiv."""
from django.utils import timezone

from librarie_modele.models import Users


class UserAccessor:

    def get_all(self):
        """Utilizatorii care nu sunt șterși (lista de selecție pentru autor)."""
        return Users.objects.exclude(status="deleted").order_by("username")

    def get_all_users(self, include_deleted=False):
        qs = Users.objects.all() if include_deleted else Users.objects.exclude(status="deleted")
        return list(qs.order_by("status", "username"))

    def get_by_username(self, username):
        return Users.objects.filter(username__iexact=(username or "").strip()).first()

    def username_exists(self, username, exclude_id=None):
        found = Users.objects.filter(username__iexact=username)
        return (found.exclude(pk=exclude_id) if exclude_id else found).exists()

    def email_exists(self, email, exclude_id=None):
        found = Users.objects.filter(email__iexact=email)
        return (found.exclude(pk=exclude_id) if exclude_id else found).exists()

    def add_entity(self, data):
        return Users.objects.create(username=data["username"], email=data["email"], display_name=data.get("display_name") or None,
                                    password_hash=data["password_hash"])

    def update_entity(self, user_id, data):
        user = self.get_by_id(user_id)
        user.username, user.email, user.display_name = data["username"], data["email"], data.get("display_name") or None
        if data.get("password_hash"):
            user.password_hash = data["password_hash"]
        user.save()
        return user

    def set_deleted(self, user_id, deleted):
        """Ștergere logică: contul rămâne în baza de date (status = deleted) și poate fi restaurat."""
        user = self.get_by_id(user_id)
        user.status, user.ban_reason, user.banned_at = ("deleted" if deleted else "active"), None, None
        user.save(update_fields=["status", "ban_reason", "banned_at"])
        return user

    def get_by_id(self, user_id):
        return Users.objects.filter(pk=user_id).first()

    def set_ban(self, user_id, reason):
        """Blochează contul și salvează motivul scris de administrator."""
        user = self.get_by_id(user_id)
        user.status, user.ban_reason, user.banned_at = "suspended", reason, timezone.now()
        user.save(update_fields=["status", "ban_reason", "banned_at"])
        return user

    def clear_ban(self, user_id):
        user = self.get_by_id(user_id)
        user.status, user.ban_reason, user.banned_at = "active", None, None
        user.save(update_fields=["status", "ban_reason", "banned_at"])
        return user
