"""AdminService – date agregate pentru panoul de administrare: statisticile din tabloul de bord, plățile și jurnalul de audit.
Calculele (numărări, încasări) sunt aici, nu în controller; controllerul doar afișează rezultatul."""
from nivel_acces_date.audit_accessor import AuditAccessor
from nivel_acces_date.story_accessor import StoryAccessor
from nivel_acces_date.subscription_accessor import PaymentAccessor
from nivel_acces_date.subscription_plan_accessor import SubscriptionPlanAccessor
from nivel_acces_date.user_accessor import UserAccessor
from servicii.interfaces import IAdminService, IModerationService
from servicii.log import get_logger, logged

logger = get_logger("AdminService")


@logged
class AdminService(IAdminService):

    def __init__(self, users: UserAccessor, stories: StoryAccessor, plans: SubscriptionPlanAccessor, payments: PaymentAccessor,
                 audit: AuditAccessor, moderation: IModerationService):
        self.users, self.stories, self.plans, self.payments, self.audit, self.moderation = users, stories, plans, payments, audit, moderation

    def dashboard(self):
        """Cifrele din tabloul de bord și ultimele evenimente de audit."""
        users, plans, payments = self.users.get_all_users(), self.plans.get_all(), self.payments.get_all()
        by_status = self.stories.count_by_status()
        stats = [("Utilizatori", len(users)), ("Utilizatori blocați", sum(u.status == "suspended" for u in users)),
                 ("Povești", sum(by_status.values())), ("Povești publicate", by_status.get("published", 0)),
                 ("Planuri active", sum(p.is_active for p in plans)), ("Plăți reușite", sum(p.status == "succeeded" for p in payments)),
                 ("Încasări (RON)", f"{self.payments.revenue_minor() / 100:.2f}"),
                 ("Raportări deschise", self.moderation.count_open())]
        return {"stats": stats, "audit": self.audit.get_recent(8)}

    def list_payments(self, status=None):
        return self.payments.get_all(status)

    def recent_audit(self, limit=150):
        return self.audit.get_recent(limit)
