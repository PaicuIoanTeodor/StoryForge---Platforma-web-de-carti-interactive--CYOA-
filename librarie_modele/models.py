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


