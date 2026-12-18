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


