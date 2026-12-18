"""UserService – logica de business pentru utilizatori: blocarea (ban) cu motiv și reactivarea."""

from django.contrib.auth.hashers import make_password

from servicii import events as ev
from servicii.exceptions import AccountBannedError, BusinessValidationError, NotFoundError
from nivel_acces_date.audit_accessor import NotificationAccessor
from nivel_acces_date.subscription_accessor import PaymentAccessor, SubscriptionAccessor
from nivel_acces_date.user_accessor import UserAccessor
from nivel_acces_date.wallet_accessor import WalletAccessor
from servicii.dto import notification_dto, payment_dto, transaction_dto, user_summary_dto
from servicii.interfaces import IEventBus, IUserService
from servicii.log import get_logger, logged

logger = get_logger("UserService")
MIN_REASON = 5


def clean_reason(reason):
    reason = (reason or "").strip()
    if len(reason) < MIN_REASON:
        raise BusinessValidationError(f"Motivul este obligatoriu (cel puțin {MIN_REASON} caractere).")
    return reason


@logged
class UserService(IUserService):

    def __init__(self, users: UserAccessor, wallets: WalletAccessor, subscriptions: SubscriptionAccessor, payments: PaymentAccessor,
                 notifications: NotificationAccessor, bus: IEventBus):
        self.users, self.wallets, self.subscriptions, self.payments, self.notifications, self.bus = users, wallets, subscriptions, payments, notifications, bus

    def get(self, user_id, include_deleted=False):
        user = self.users.get_by_id(user_id)
        if user is None or (user.status == "deleted" and not include_deleted):
            raise NotFoundError("Utilizatorul nu există.")
        return user

    def require_active(self, user_id):
        """Utilizatorul blocat nu poate face acțiuni; eroarea conține motivul scris de administrator."""
        user = self.get(user_id)
        if user.status == "suspended":
            raise AccountBannedError("Contul tău este blocat.", reason=user.ban_reason)
        return user

    def profile(self, user_id, include_deleted=False):
        """Datele pentru ecranul utilizatorului: cont, sold de tokenuri, abonament activ."""
        user = self.get(user_id, include_deleted)
        return user, self.wallets.get_balance(user_id), self.subscriptions.get_active(user_id)

    # ---------- interogări pentru panou și API (controllerele nu mai apelează accesorii) ----------
    def list_users(self, include_deleted=False):
        return self.users.get_all_users(include_deleted=include_deleted)

    def summaries(self):
        """Selectorul de utilizatori: id, nume, stare (DTO)."""
        return [user_summary_dto(u) for u in self.users.get_all_users()]

    def payments_of(self, user_id):
        self.get(user_id)
        return [payment_dto(p) for p in self.payments.get_by_user(user_id)]

    def transactions_of(self, user_id):
        self.get(user_id)
        return [transaction_dto(t) for t in self.wallets.get_transactions(user_id)]

    def notifications_of(self, user_id):
        self.get(user_id)
        return {"unread": self.notifications.unread_count(user_id), "items": [notification_dto(n) for n in self.notifications.get_by_user(user_id)]}

    def mark_notifications_read(self, user_id):
        self.get(user_id)
        return {"marked": self.notifications.mark_all_read(user_id)}

    def recent_activity(self, user_id, limit=10):
        """Ultimele plăți și tranzacții de tokenuri (entități, pentru pagina de detalii din panou)."""
        return {"payments": self.payments.get_by_user(user_id)[:limit], "transactions": self.wallets.get_transactions(user_id, limit)}

    def ban(self, user_id, reason):
        user = self.get(user_id)
        reason = clean_reason(reason)
        if user.status == "suspended":
            raise BusinessValidationError("Utilizatorul este deja blocat.")
        self.users.set_ban(user_id, reason)
        logger.warning("Utilizator blocat: %s (motiv: %s)", user.username, reason)
        self.bus.publish(ev.Event(ev.USER_BANNED, "user", user_id, reason, user_id, {"title": user.username}))

    def unban(self, user_id):
        user = self.get(user_id)
        if user.status != "suspended":
            raise BusinessValidationError("Utilizatorul nu este blocat.")
        self.users.clear_ban(user_id)
        logger.info("Utilizator reactivat: %s", user.username)
        self.bus.publish(ev.Event(ev.USER_UNBANNED, "user", user_id, "", user_id, {"title": user.username}))

    # ---------- administrare: CRUD ----------
    def create(self, data):
        """Cont nou creat de administrator; parola se salvează doar sub formă de hash."""
        data = {**data, "password_hash": make_password(data["password"])}
        user = self.users.add_entity(data)
        logger.info("Utilizator creat: %s", user.username)
        self.bus.publish(ev.Event(ev.USER_CREATED, "user", user.id, user.username))
        return user

    def update(self, user_id, data):
        self.get(user_id)
        data = {**data, "password_hash": make_password(data["password"]) if data.get("password") else None}
        user = self.users.update_entity(user_id, data)
        self.bus.publish(ev.Event(ev.USER_UPDATED, "user", user.id, user.username))
        return user

    def delete(self, user_id):
        """Ștergere logică: contul dispare din liste și din API, dar rămâne în baza de date (poate fi restaurat)."""
        user = self.get(user_id)
        self.users.set_deleted(user_id, True)
        logger.warning("Utilizator șters (logic): %s", user.username)
        self.bus.publish(ev.Event(ev.USER_DELETED, "user", user_id, user.username))

    def restore(self, user_id):
        user = self.get(user_id, include_deleted=True)
        if user.status != "deleted":
            raise BusinessValidationError("Utilizatorul nu este șters.")
        self.users.set_deleted(user_id, False)
        self.bus.publish(ev.Event(ev.USER_RESTORED, "user", user_id, user.username))
