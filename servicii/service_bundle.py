"""ServiceBundle: toate serviciile și accesorii grupate într-un singur obiect construit prin injectare.
Din Laboratorul 12 controllerele NU îl mai primesc (fiecare cere în constructor doar interfețele de care are nevoie); a rămas ca fațadă
pentru teste și scripturi (`Container().stories`, `Container().wallet_accessor`, ...)."""
from nivel_acces_date.audit_accessor import NotificationAccessor
from nivel_acces_date.chapter_accessor import ChapterAccessor
from nivel_acces_date.subscription_accessor import PaymentAccessor, SubscriptionAccessor
from nivel_acces_date.subscription_plan_accessor import SubscriptionPlanAccessor
from nivel_acces_date.audit_accessor import AuditAccessor
from nivel_acces_date.story_accessor import StoryAccessor
from nivel_acces_date.user_accessor import UserAccessor
from nivel_acces_date.wallet_accessor import WalletAccessor
from servicii import interfaces as i


class ServiceBundle:

    def __init__(self, users: i.IUserService, auth: i.IAuthService, stories: i.IStoryService, subscriptions: i.ISubscriptionService,
                 reading: i.IReadingService, engagement: i.IEngagementService, token_packs: i.ITokenPackService, forum: i.IForumService,
                 moderation: i.IModerationService, admin: i.IAdminService, bus: i.IEventBus, cache: i.ICache, gateway: i.IPaymentGateway,
                 user_accessor: UserAccessor, story_accessor: StoryAccessor, chapter_accessor: ChapterAccessor,
                 plan_accessor: SubscriptionPlanAccessor, subscription_accessor: SubscriptionAccessor, payment_accessor: PaymentAccessor,
                 wallet_accessor: WalletAccessor, audit_accessor: AuditAccessor, notification_accessor: NotificationAccessor):
        self.users, self.auth, self.stories, self.subscriptions, self.reading = users, auth, stories, subscriptions, reading
        self.engagement, self.token_packs, self.forum, self.moderation, self.bus, self.gateway = engagement, token_packs, forum, moderation, bus, gateway
        self.admin = admin
        self.cache = cache
        self.user_accessor, self.story_accessor, self.chapter_accessor, self.plan_accessor = user_accessor, story_accessor, chapter_accessor, plan_accessor
        self.subscription_accessor, self.payment_accessor, self.wallet_accessor = subscription_accessor, payment_accessor, wallet_accessor
        self.audit_accessor, self.notification_accessor = audit_accessor, notification_accessor
