"""Interfețele nivelului de servicii (echivalentul ICompanies din laborator).
Controllerele și celelalte servicii depind de aceste interfețe, nu de clasele concrete; implementarea se alege în ContainerConfigurer."""
from abc import ABC, abstractmethod


class ICache(ABC):
    """Cache în memorie (Laborator 11): Get / Set / IsSet / Remove / RemoveByPattern / Clear."""

    @abstractmethod
    def get(self, key, default=None):
        ...

    @abstractmethod
    def set(self, key, value, cache_time=None):
        ...

    @abstractmethod
    def is_set(self, key):
        ...

    @abstractmethod
    def remove(self, key):
        ...

    @abstractmethod
    def remove_by_pattern(self, pattern):
        ...

    @abstractmethod
    def clear(self):
        ...

    @abstractmethod
    def get_or_set(self, key, load, cache_time=None):
        ...

    @abstractmethod
    def stats(self):
        ...


class IUserService(ABC):
    """Utilizatori: CRUD, ban, ștergere logică, portofel."""

    @abstractmethod
    def list_users(self, include_deleted=False):
        ...

    @abstractmethod
    def summaries(self):
        ...

    @abstractmethod
    def payments_of(self, user_id):
        ...

    @abstractmethod
    def transactions_of(self, user_id):
        ...

    @abstractmethod
    def notifications_of(self, user_id):
        ...

    @abstractmethod
    def mark_notifications_read(self, user_id):
        ...

    @abstractmethod
    def recent_activity(self, user_id, limit=10):
        ...

    @abstractmethod
    def ban(self, user_id, reason):
        ...

    @abstractmethod
    def create(self, data):
        ...

    @abstractmethod
    def delete(self, user_id):
        ...

    @abstractmethod
    def get(self, user_id, include_deleted=False):
        ...

    @abstractmethod
    def profile(self, user_id, include_deleted=False):
        ...

    @abstractmethod
    def require_active(self, user_id):
        ...

    @abstractmethod
    def restore(self, user_id):
        ...

    @abstractmethod
    def unban(self, user_id):
        ...

    @abstractmethod
    def update(self, user_id, data):
        ...

class IAuthService(ABC):
    """Autentificare și token de acces."""

    @abstractmethod
    def authenticate(self, token):
        ...

    @abstractmethod
    def demo_accounts(self):
        ...

    @abstractmethod
    def issue_token(self, user):
        ...

    @abstractmethod
    def login(self, username, password):
        ...

    @abstractmethod
    def login_as(self, user_id):
        ...

class IStoryService(ABC):
    """Povești și capitole: catalog, zona autorului, administrare."""

    @abstractmethod
    def list_for_admin(self, include_deleted=False):
        ...

    @abstractmethod
    def chapter_choices(self, chapter_id):
        ...

    @abstractmethod
    def author_stats(self, user_id):
        ...

    @abstractmethod
    def block(self, story_id, reason):
        ...

    @abstractmethod
    def create(self, data):
        ...

    @abstractmethod
    def create_mine(self, user_id, data):
        ...

    @abstractmethod
    def delete(self, story_id):
        ...

    @abstractmethod
    def delete_chapter(self, chapter_id):
        ...

    @abstractmethod
    def delete_chapter_mine(self, user_id, story_id, chapter_id):
        ...

    @abstractmethod
    def delete_mine(self, user_id, story_id):
        ...

    @abstractmethod
    def get(self, story_id, include_deleted=True):
        ...

    @abstractmethod
    def get_chapter(self, chapter_id):
        ...

    @abstractmethod
    def get_chapter_mine(self, user_id, story_id, chapter_id):
        ...

    @abstractmethod
    def get_chapters(self, story_id):
        ...

    @abstractmethod
    def get_mine(self, user_id, story_id):
        ...

    @abstractmethod
    def get_story_for_reader(self, slug, user_id=None):
        ...

    @abstractmethod
    def list_catalog(self, query=''):
        ...

    @abstractmethod
    def list_mine(self, user_id):
        ...

    @abstractmethod
    def restore(self, story_id):
        ...

    @abstractmethod
    def save_chapter(self, story_id, data, chapter_id=None):
        ...

    @abstractmethod
    def save_chapter_mine(self, user_id, story_id, data, chapter_id=None):
        ...

    @abstractmethod
    def search_catalog(self, query='', language='', sort='new', page=1, page_size=6):
        ...

    @abstractmethod
    def unblock(self, story_id):
        ...

    @abstractmethod
    def update(self, story_id, data):
        ...

    @abstractmethod
    def update_mine(self, user_id, story_id, data):
        ...

class ISubscriptionService(ABC):
    """Planuri și abonamente: upgrade, downgrade, anulare."""

    @abstractmethod
    def create_plan(self, data):
        ...

    @abstractmethod
    def update_plan(self, plan_id, data):
        ...

    @abstractmethod
    def deactivate_plan(self, plan_id):
        ...

    @abstractmethod
    def cancel(self, user_id):
        ...

    @abstractmethod
    def downgrade(self, user_id, plan_id):
        ...

    @abstractmethod
    def get_plan(self, plan_id):
        ...

    @abstractmethod
    def list_active_plans(self):
        ...

    @abstractmethod
    def list_all_plans(self):
        ...

    @abstractmethod
    def purchase(self, user_id, plan_id, card_number):
        ...

    @abstractmethod
    def upgrade(self, user_id, plan_id, card_number):
        ...

class IReadingService(ABC):
    """Citirea capitolelor: deblocare, cost, progres."""

    @abstractmethod
    def open_chapter(self, user_id, chapter_id):
        ...

class IEngagementService(ABC):
    """Recenzii, favorite, continuă lectura, raportări."""

    @abstractmethod
    def continue_reading(self, user_id):
        ...

    @abstractmethod
    def delete_review(self, user_id, story_id):
        ...

    @abstractmethod
    def favorite_ids(self, user_id):
        ...

    @abstractmethod
    def list_favorites(self, user_id):
        ...

    @abstractmethod
    def list_reviews(self, story_id):
        ...

    @abstractmethod
    def my_reports(self, user_id):
        ...

    @abstractmethod
    def report(self, user_id, story_id, reason):
        ...

    @abstractmethod
    def review(self, user_id, story_id, rating, comment):
        ...

    @abstractmethod
    def set_favorite(self, user_id, story_id, value):
        ...

class ITokenPackService(ABC):
    """Pachete de tokenuri."""

    @abstractmethod
    def buy(self, user_id, pack_id, card_number):
        ...

    @abstractmethod
    def list_active(self):
        ...

class IForumService(ABC):
    """Forum."""

    @abstractmethod
    def categories(self):
        ...

    @abstractmethod
    def create_thread(self, user_id, title, category, body, story_id=None):
        ...

    @abstractmethod
    def delete_post(self, actor, post_id):
        ...

    @abstractmethod
    def delete_thread(self, actor, thread_id):
        ...

    @abstractmethod
    def get_thread(self, thread_id):
        ...

    @abstractmethod
    def list_threads(self, category=''):
        ...

    @abstractmethod
    def reply(self, user_id, thread_id, body):
        ...

class IAdminService(ABC):
    """Date agregate pentru panoul de administrare (statistici, plăți, audit)."""

    @abstractmethod
    def dashboard(self):
        ...

    @abstractmethod
    def list_payments(self, status=None):
        ...

    @abstractmethod
    def recent_audit(self, limit=150):
        ...


class IModerationService(ABC):
    """Moderare: raportări, blocarea poveștilor."""

    @abstractmethod
    def count_open(self):
        ...

    @abstractmethod
    def list(self, status=None):
        ...

    @abstractmethod
    def resolve(self, report_id, admin_id, action, note=''):
        ...

class IEventBus(ABC):
    """Magistrala de evenimente (publish / subscribe)."""

    @abstractmethod
    def publish(self, event):
        ...

    @abstractmethod
    def subscribe(self, consumer):
        ...

class IPaymentGateway(ABC):
    """Procesatorul de plăți (poate fi înlocuit cu unul real)."""

    @abstractmethod
    def charge(self, amount_minor, currency, card_number):
        ...


class IEventPublisher(ABC):
    """Publică un eveniment tipizat (Laborator 13, Ex. 1): îl primesc toți consumatorii înregistrați pentru tipul lui."""

    @abstractmethod
    def publish(self, event):
        ...


class ICommandSender(ABC):
    """Trimite o comandă într-o coadă (Laborator 13, Ex. 2); o procesează Worker-ul, nu cererea web."""

    @abstractmethod
    def send(self, queue, command):
        ...


class IMessageBroker(ABC):
    """Brokerul de mesaje: cozi durabile cu confirmare manuală (comenzi) și exchange de tip fanout (evenimente)."""

    @abstractmethod
    def send_command(self, queue, payload, message_id=None):
        ...

    @abstractmethod
    def consume_commands(self, queue, handler, stop=None, worker="worker", idle_exit=False):
        ...

    @abstractmethod
    def publish_event(self, exchange, payload):
        ...

    @abstractmethod
    def subscribe_event(self, exchange, callback, queue_name=None):
        ...

    @abstractmethod
    def describe(self):
        ...

    @abstractmethod
    def close(self):
        ...
