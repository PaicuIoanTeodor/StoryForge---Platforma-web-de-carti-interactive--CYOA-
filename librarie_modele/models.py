"""Modelele (entitățile) aplicației, definite în cod (Code First) pe baza schemei StoryForge.

Sunt incluse tabelele folosite în laboratoarele MVC:
    users, stories (cheie străină author_id -> users)  – Laboratorul 6
    subscription_plans (entitate simplă, fără chei străine) – Laboratorul 5
    chapters, choices, subscriptions, payments, token_wallets, token_transactions, chapter_unlocks,
    notifications, audit_logs, token_packs, reviews, favorites, reading_progress, reports – extinderea aplicației (administrare, plăți, citire, evenimente)
Numele tabelelor și ale coloanelor sunt cele din schema.sql.
"""
from django.db import models
from django.db.models import Q
from django.db.models.functions import Now


class Users(models.Model):
    email = models.CharField(max_length=254)
    username = models.CharField(max_length=50, unique=True)
    password_hash = models.CharField(max_length=255)
    display_name = models.CharField(max_length=100, blank=True, null=True)
    status = models.CharField(max_length=20, db_default="active",
                              choices=[("active", "activ"), ("suspended", "blocat (ban)"), ("deleted", "șters")])
    role = models.CharField(max_length=10, db_default="user", choices=[("user", "utilizator"), ("admin", "administrator")])
    ban_reason = models.CharField(max_length=500, blank=True, null=True)     # motivul scris de administrator
    banned_at = models.DateTimeField(blank=True, null=True)
    created_at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "users"
        ordering = ["username"]

    def __str__(self):
        return self.display_name or self.username


class SubscriptionPlans(models.Model):
    """Plan de abonament: entitate simplă, fără chei străine (ea este referită de alte tabele, dar nu referă nimic)."""
    name = models.CharField(max_length=80)
    description = models.CharField(max_length=500, blank=True, null=True)
    price_minor = models.IntegerField()                                   # prețul în unități minore (bani)
    currency = models.CharField(max_length=3, db_default="RON", choices=[("RON", "RON"), ("EUR", "EUR")])
    billing_interval = models.CharField(max_length=10, choices=[("month", "lunar"), ("year", "anual")])
    tokens_per_period = models.IntegerField(db_default=0)
    unlimited_reading = models.BooleanField(db_default=False)
    provider_price_id = models.CharField(max_length=100, blank=True, null=True)
    is_active = models.BooleanField(db_default=True)
    created_at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "subscription_plans"
        ordering = ["billing_interval", "price_minor"]
        constraints = [
            models.CheckConstraint(condition=Q(price_minor__gte=0), name="subscription_plans_price_ck"),
            models.CheckConstraint(condition=Q(tokens_per_period__gte=0), name="subscription_plans_tokens_ck"),
            models.CheckConstraint(condition=Q(tokens_per_period__gt=0) | Q(unlimited_reading=True),
                                   name="subscription_plans_access_ck"),
        ]

    @property
    def price(self):
        return self.price_minor / 100


class ActiveStoriesManager(models.Manager):
    """Manager-ul implicit: ascunde poveștile șterse logic (is_deleted = true)."""
    def get_queryset(self):
        return super().get_queryset().filter(is_deleted=False)


class Stories(models.Model):
    """Povestea (cartea interactivă); cheia străină author_id leagă povestea de utilizatorul-autor."""
    author = models.ForeignKey(Users, on_delete=models.PROTECT, db_column="author_id", related_name="stories")
    title = models.CharField(max_length=200)
    slug = models.CharField(max_length=220, unique=True)
    synopsis = models.TextField(blank=True, null=True)
    language = models.CharField(max_length=5, db_default="ro")
    maturity_rating = models.CharField(max_length=10, db_default="all",
                                       choices=[("all", "toate vârstele"), ("teen", "adolescenți"), ("mature", "adulți")])
    status = models.CharField(max_length=15, db_default="draft", choices=[
        ("draft", "ciornă"), ("in_review", "în revizuire"), ("published", "publicată"),
        ("rejected", "respinsă"), ("suspended", "suspendată"), ("archived", "arhivată")])
    default_chapter_cost = models.SmallIntegerField(db_default=1)
    rating_avg = models.DecimalField(max_digits=3, decimal_places=2, db_default=0)
    is_blocked = models.BooleanField(db_default=False)                       # blocată de administrator
    block_reason = models.CharField(max_length=500, blank=True, null=True)
    is_deleted = models.BooleanField(db_default=False)                       # ștergere logică
    deleted_at = models.DateTimeField(blank=True, null=True)
    created_at = models.DateTimeField(db_default=Now())

    objects = ActiveStoriesManager()          # fără poveștile șterse logic
    all_objects = models.Manager()            # toate (pentru administrare și restaurare)

    class Meta:
        db_table = "stories"
        ordering = ["-created_at"]
        constraints = [models.CheckConstraint(condition=Q(default_chapter_cost__gte=0), name="stories_cost_ck")]


    @property
    def is_visible(self):
        """Povestea poate fi citită de clienți."""
        return self.status == "published" and not self.is_blocked and not self.is_deleted


class Chapters(models.Model):
    story = models.ForeignKey(Stories, on_delete=models.CASCADE, db_column="story_id", related_name="chapters")
    number = models.SmallIntegerField()
    title = models.CharField(max_length=200)
    content = models.TextField()
    token_cost = models.SmallIntegerField(blank=True, null=True)           # null = costul implicit al poveștii
    is_deleted = models.BooleanField(db_default=False)                      # ștergere logică: capitolul cu deblocări/progres rămâne în baza de date

    class Meta:
        db_table = "chapters"
        ordering = ["story_id", "number"]
        # numărul e unic doar între capitolele vizibile: un capitol ascuns eliberează numărul
        constraints = [models.UniqueConstraint(fields=["story", "number"], condition=models.Q(is_deleted=False), name="chapters_story_number_uq")]

    def cost(self):
        return self.story.default_chapter_cost if self.token_cost is None else self.token_cost


class Choices(models.Model):
    """O alegere afișată la finalul unui capitol; next_number = capitolul următor (null = final)."""
    chapter = models.ForeignKey(Chapters, on_delete=models.CASCADE, db_column="chapter_id", related_name="choices")
    text = models.CharField(max_length=300)
    next_number = models.SmallIntegerField(blank=True, null=True)
    sort_order = models.SmallIntegerField(db_default=0)

    class Meta:
        db_table = "choices"
        ordering = ["chapter_id", "sort_order", "id"]


class Subscriptions(models.Model):
    user = models.ForeignKey(Users, on_delete=models.PROTECT, db_column="user_id", related_name="subscriptions")
    plan = models.ForeignKey(SubscriptionPlans, on_delete=models.PROTECT, db_column="plan_id", related_name="subscriptions")
    status = models.CharField(max_length=10, db_default="active",
                              choices=[("active", "activ"), ("canceled", "anulat"), ("expired", "expirat")])
    period_start = models.DateTimeField()
    period_end = models.DateTimeField()
    created_at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "subscriptions"
        ordering = ["-created_at", "-id"]


class Payments(models.Model):
    """Plată (simulată). Se păstrează doar ultimele 4 cifre ale cardului."""
    user = models.ForeignKey(Users, on_delete=models.PROTECT, db_column="user_id", related_name="payments")
    subscription = models.ForeignKey(Subscriptions, on_delete=models.SET_NULL, db_column="subscription_id",
                                     related_name="payments", blank=True, null=True)
    description = models.CharField(max_length=200)
    amount_minor = models.IntegerField()
    currency = models.CharField(max_length=3)
    status = models.CharField(max_length=10, choices=[("succeeded", "reușită"), ("failed", "eșuată")])
    card_last4 = models.CharField(max_length=4, blank=True, null=True)
    reference = models.CharField(max_length=60, blank=True, null=True)
    failure_reason = models.CharField(max_length=200, blank=True, null=True)
    created_at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "payments"
        ordering = ["-created_at", "-id"]

    @property
    def amount(self):
        return self.amount_minor / 100


class TokenWallets(models.Model):
    user = models.OneToOneField(Users, on_delete=models.CASCADE, db_column="user_id", related_name="wallet")
    balance = models.IntegerField(db_default=0)

    class Meta:
        db_table = "token_wallets"
        constraints = [models.CheckConstraint(condition=Q(balance__gte=0), name="token_wallets_balance_ck")]


class TokenTransactions(models.Model):
    user = models.ForeignKey(Users, on_delete=models.CASCADE, db_column="user_id", related_name="token_transactions")
    amount = models.IntegerField()                                          # + credit, - cheltuială
    kind = models.CharField(max_length=15, choices=[("purchase", "abonament"), ("pack", "pachet"), ("reading", "citire"),
                                                    ("adjustment", "ajustare")])
    description = models.CharField(max_length=200)
    created_at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "token_transactions"
        ordering = ["-created_at", "-id"]


class ChapterUnlocks(models.Model):
    """Capitolele deblocate de un utilizator (după deblocare se pot reciti gratuit)."""
    user = models.ForeignKey(Users, on_delete=models.CASCADE, db_column="user_id", related_name="unlocks")
    chapter = models.ForeignKey(Chapters, on_delete=models.CASCADE, db_column="chapter_id", related_name="unlocks")
    tokens_spent = models.SmallIntegerField(db_default=0)                    # tokenii plătiți la deblocare (pentru statisticile autorului)
    created_at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "chapter_unlocks"
        constraints = [models.UniqueConstraint(fields=["user", "chapter"], name="chapter_unlocks_uq")]


class Notifications(models.Model):
    """Creată de consumatorul de evenimente „notificări”."""
    user = models.ForeignKey(Users, on_delete=models.CASCADE, db_column="user_id", related_name="notifications")
    message = models.CharField(max_length=500)
    is_read = models.BooleanField(db_default=False)
    created_at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "notifications"
        ordering = ["-created_at", "-id"]


class AuditLogs(models.Model):
    """Creată de consumatorul de evenimente „audit”."""
    event = models.CharField(max_length=40)
    entity = models.CharField(max_length=30)
    entity_id = models.BigIntegerField(blank=True, null=True)
    detail = models.CharField(max_length=500, blank=True, null=True)
    created_at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "audit_logs"
        ordering = ["-created_at", "-id"]


class TokenPacks(models.Model):
    """Pachet de tokenuri care se cumpără o singură dată (fără abonament)."""
    name = models.CharField(max_length=80)
    tokens = models.IntegerField()
    price_minor = models.IntegerField()
    currency = models.CharField(max_length=3, db_default="RON", choices=[("RON", "RON"), ("EUR", "EUR")])
    is_active = models.BooleanField(db_default=True)

    class Meta:
        db_table = "token_packs"
        ordering = ["price_minor"]
        constraints = [models.CheckConstraint(condition=Q(tokens__gt=0), name="token_packs_tokens_ck"),
                       models.CheckConstraint(condition=Q(price_minor__gte=0), name="token_packs_price_ck")]


class Reviews(models.Model):
    """Recenzia unui utilizator pentru o poveste (nota 1-5 + comentariu); un utilizator are cel mult o recenzie per poveste."""
    user = models.ForeignKey(Users, on_delete=models.CASCADE, db_column="user_id", related_name="reviews")
    story = models.ForeignKey(Stories, on_delete=models.CASCADE, db_column="story_id", related_name="reviews")
    rating = models.SmallIntegerField()
    comment = models.CharField(max_length=1000, blank=True, null=True)
    created_at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "reviews"
        ordering = ["-created_at", "-id"]
        constraints = [models.UniqueConstraint(fields=["user", "story"], name="reviews_uq"),
                       models.CheckConstraint(condition=Q(rating__gte=1, rating__lte=5), name="reviews_rating_ck")]


class Favorites(models.Model):
    user = models.ForeignKey(Users, on_delete=models.CASCADE, db_column="user_id", related_name="favorites")
    story = models.ForeignKey(Stories, on_delete=models.CASCADE, db_column="story_id", related_name="favorited_by")
    created_at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "favorites"
        ordering = ["-created_at", "-id"]
        constraints = [models.UniqueConstraint(fields=["user", "story"], name="favorites_uq")]


class ReadingProgress(models.Model):
    """Ultimul capitol deschis de un utilizator într-o poveste („continuă de unde ai rămas”)."""
    user = models.ForeignKey(Users, on_delete=models.CASCADE, db_column="user_id", related_name="reading_progress")
    story = models.ForeignKey(Stories, on_delete=models.CASCADE, db_column="story_id", related_name="progress")
    chapter = models.ForeignKey(Chapters, on_delete=models.CASCADE, db_column="chapter_id", related_name="progress")
    updated_at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "reading_progress"
        ordering = ["-updated_at", "-id"]
        constraints = [models.UniqueConstraint(fields=["user", "story"], name="reading_progress_uq")]


class Reports(models.Model):
    """Raportarea unei povești de către un cititor; administratorul o rezolvă din coada de moderare."""
    reporter = models.ForeignKey(Users, on_delete=models.CASCADE, db_column="reporter_id", related_name="reports_made")
    story = models.ForeignKey(Stories, on_delete=models.CASCADE, db_column="story_id", related_name="reports")
    reason = models.CharField(max_length=500)
    status = models.CharField(max_length=10, db_default="open",
                              choices=[("open", "deschisă"), ("resolved", "rezolvată"), ("dismissed", "respinsă")])
    resolution = models.CharField(max_length=500, blank=True, null=True)
    resolved_by = models.ForeignKey(Users, on_delete=models.SET_NULL, db_column="resolved_by_id", related_name="reports_resolved",
                                    blank=True, null=True)
    created_at = models.DateTimeField(db_default=Now())
    resolved_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        db_table = "reports"
        ordering = ["status", "-created_at", "-id"]
        constraints = [models.UniqueConstraint(fields=["reporter", "story"], condition=Q(status="open"), name="reports_open_uq")]


class ForumThreads(models.Model):
    """Subiect de discuție din forum (recenzii, ajutor, anunțuri ale autorilor, discuții generale); poate fi legat de o poveste."""
    CATEGORIES = [("general", "General"), ("recenzii", "Recenzii și recomandări"), ("autori", "Colțul autorilor"), ("ajutor", "Ajutor și sugestii")]
    author = models.ForeignKey(Users, on_delete=models.CASCADE, db_column="author_id", related_name="forum_threads")
    story = models.ForeignKey(Stories, on_delete=models.SET_NULL, db_column="story_id", related_name="forum_threads", blank=True, null=True)
    category = models.CharField(max_length=10, db_default="general", choices=CATEGORIES)
    title = models.CharField(max_length=150)
    is_deleted = models.BooleanField(db_default=False)
    created_at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "forum_threads"
        ordering = ["-created_at", "-id"]


class ForumPosts(models.Model):
    """Mesaj dintr-un subiect; ștergerea este logică (is_deleted), ca moderatorul să poată vedea ce s-a întâmplat."""
    thread = models.ForeignKey(ForumThreads, on_delete=models.CASCADE, db_column="thread_id", related_name="posts")
    author = models.ForeignKey(Users, on_delete=models.CASCADE, db_column="author_id", related_name="forum_posts")
    body = models.CharField(max_length=2000)
    is_deleted = models.BooleanField(db_default=False)
    created_at = models.DateTimeField(db_default=Now())

    class Meta:
        db_table = "forum_posts"
        ordering = ["created_at", "id"]
