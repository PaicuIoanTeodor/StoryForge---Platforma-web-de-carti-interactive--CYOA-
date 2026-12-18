"""ContainerConfigurer (Laborator 10): aici se înregistrează toate dependențele aplicației, într-un singur loc.

Echivalent cu clasa ContainerConfigurer din laborator (Autofac):
    builder.RegisterType<CompaniesService>().As<ICompanies>()   ->   builder.register_type(UserService, as_=IUserService, lifetime=...)

Duratele de viață alese:
    accesori la date, magistrala de evenimente, cache, procesatorul de plăți  SINGLETON (fără stare per cerere)
    servicii din nivelul de business ....................................... valoarea DI_LIFETIME (implicit SCOPED; se poate comuta)
    ServiceBundle și controllerele .......................................... SCOPED (câte unul pentru fiecare cerere HTTP)
"""
from django.conf import settings

from nivel_acces_date.audit_accessor import AuditAccessor, NotificationAccessor
from nivel_acces_date.chapter_accessor import ChapterAccessor
from nivel_acces_date.favorite_accessor import FavoriteAccessor, ProgressAccessor
from nivel_acces_date.forum_accessor import ForumAccessor
from nivel_acces_date.report_accessor import ReportAccessor
from nivel_acces_date.review_accessor import ReviewAccessor
from nivel_acces_date.story_accessor import StoryAccessor
from nivel_acces_date.subscription_accessor import PaymentAccessor, SubscriptionAccessor
from nivel_acces_date.subscription_plan_accessor import SubscriptionPlanAccessor
from nivel_acces_date.token_pack_accessor import TokenPackAccessor
from nivel_acces_date.user_accessor import UserAccessor
from nivel_acces_date.wallet_accessor import WalletAccessor
from servicii import interfaces as i
from servicii.cache import MemoryCacheService
from servicii.auth_service import AuthService
from servicii.consumers import audit_consumer, log_consumer, notification_consumer
from servicii.di import ContainerBuilder, Lifetime
from servicii.engagement_service import EngagementService
from servicii.events import EventBus
from servicii.forum_service import ForumService
from servicii.moderation_service import ModerationService
from servicii.payment_gateway import FakePaymentGateway
from servicii.reading_service import ReadingService
from servicii.service_bundle import ServiceBundle
from servicii.story_service import StoryService
from servicii.subscription_service import SubscriptionService
from servicii.token_pack_service import TokenPackService
from servicii.user_service import UserService
from servicii.admin_service import AdminService
from servicii.messaging.command_sender import CommandSender
from servicii.messaging.consumers import consumer_registry
from servicii.messaging.factory import build_broker, is_distributed
from servicii.messaging.pubsub import ConsumerService, EventPublisher, IConsumerService
from servicii.messaging.subscriber import CacheInvalidationSubscriber

ACCESSORS = (UserAccessor, StoryAccessor, ChapterAccessor, SubscriptionPlanAccessor, SubscriptionAccessor, PaymentAccessor, WalletAccessor,
             AuditAccessor, NotificationAccessor, ReviewAccessor, FavoriteAccessor, ProgressAccessor, ReportAccessor, TokenPackAccessor, ForumAccessor)

SERVICES = ((UserService, i.IUserService), (AuthService, i.IAuthService), (StoryService, i.IStoryService), (SubscriptionService, i.ISubscriptionService),
            (ReadingService, i.IReadingService), (EngagementService, i.IEngagementService), (TokenPackService, i.ITokenPackService),
            (ForumService, i.IForumService), (ModerationService, i.IModerationService), (AdminService, i.IAdminService))


def _event_bus(scope):
    bus = EventBus()                                           # comunicarea prin evenimente: trei consumatori independenți
    for consumer in (audit_consumer, notification_consumer, log_consumer):
        bus.subscribe(consumer)
    return bus


def configure_container(gateway=None, lifetime=None, controllers=(), broker=None, distributed=None):
    """Construiește containerul. `gateway` înlocuiește procesatorul de plăți (teste); `lifetime` suprascrie DI_LIFETIME;
    `broker` / `distributed` înlocuiesc brokerul de mesaje și modul evenimentelor (teste, Laborator 13)."""
    distributed = is_distributed(settings) if distributed is None else distributed
    services_lifetime = Lifetime.parse(lifetime or settings.DI_LIFETIME)
    builder = ContainerBuilder()
    for accessor in ACCESSORS:
        builder.register_type(accessor, lifetime=Lifetime.SINGLETON)
    builder.register_factory(i.IEventBus, _event_bus, Lifetime.SINGLETON)
    builder.register_type(MemoryCacheService, as_=i.ICache, lifetime=Lifetime.SINGLETON)   # un singur cache pentru tot procesul
    builder.register_factory(i.IMessageBroker, (lambda scope: broker) if broker is not None else (lambda scope: build_broker(settings)), Lifetime.SINGLETON)
    builder.register_type(CommandSender, as_=i.ICommandSender, lifetime=Lifetime.SINGLETON)                 # Ex. 2: comenzi prin coadă
    registry = consumer_registry(distributed)                                                               # Ex. 1 / Ex. 3: evenimente tipizate
    for _, consumer_class in registry:
        builder.register_type(consumer_class, lifetime=Lifetime.TRANSIENT)                                  # ~ RegisterType<X>().As<IConsumer<Event>>()
    builder.register_factory(IConsumerService, lambda scope: ConsumerService(scope, registry), Lifetime.SCOPED)
    builder.register_type(EventPublisher, as_=i.IEventPublisher, lifetime=Lifetime.SCOPED)
    builder.register_type(CacheInvalidationSubscriber, lifetime=Lifetime.SINGLETON)                         # abonatul instanței la exchange (Ex. 3)
    if gateway is not None:
        builder.register_instance(i.IPaymentGateway, gateway)
    else:
        builder.register_type(FakePaymentGateway, as_=i.IPaymentGateway, lifetime=Lifetime.SINGLETON)
    for implementation, interface in SERVICES:
        builder.register_type(implementation, as_=interface, lifetime=services_lifetime)
    builder.register_type(ServiceBundle, lifetime=Lifetime.SCOPED)
    for controller in controllers:                             # ~ builder.RegisterApiControllers(...)
        builder.register_type(controller, lifetime=Lifetime.SCOPED)
    provider = builder.build()
    provider.messaging_distributed = distributed
    return provider
