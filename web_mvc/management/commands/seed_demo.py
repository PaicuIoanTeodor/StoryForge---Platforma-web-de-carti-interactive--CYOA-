"""python manage.py seed_demo – date de test; se poate rula de mai multe ori (idempotent)."""
from datetime import timedelta

from django.contrib.auth.hashers import make_password
from django.core.management.base import BaseCommand
from django.utils import timezone

from librarie_modele.models import (Chapters, Choices, ForumPosts, ForumThreads, Payments, Reviews, Stories, Subscriptions, SubscriptionPlans, TokenPacks,
                                    TokenTransactions, TokenWallets, Users)

DEMO_PASSWORD = "parola123"            # parola tuturor conturilor de test

CASTEL = [
    (1, "Poarta", "Un castel părăsit se ridică din ceață. Poarta grea este întredeschisă.", 0,
     [("Intri prin poartă", 2), ("Ocolești castelul", 3)]),
    (2, "Holul întunecat", "În hol, o scară coboară în beznă, iar alta urcă spre o lumină palidă.", 1,
     [("Cobori în pivniță", 4), ("Urci spre lumină", 4)]),
    (3, "Grădina uitată", "Printre trandafiri ofiliți găsești o cheie ruginită.", 1, [("Te întorci la poartă", 1)]),
    (4, "Secretul", "Ai găsit camera ascunsă. Secretul castelului este al tău.", 2, [("Sfârșit", None)]),
]
TREN = [
    (1, "Peronul 9", "Ultimul tren al nopții staționează la peronul 9.", 0, [("Urci în tren", 2)]),
    (2, "Vagonul gol", "Vagonul este gol, iar destinația nu apare pe niciun orar.", 1, [("Sfârșit", None)]),
]


class Command(BaseCommand):
    help = "Încarcă utilizatori, planuri, povești cu capitole, abonamente și plăți de test (idempotent)."

    def handle(self, *args, **options):
        users = {}
        for username, name in [("admin", "Administrator"), ("mihai", "Mihai Popescu"), ("ioana", "Ioana Marin"),
                               ("elena", "Elena Dumitru"), ("andrei", "Andrei Stan")]:
            users[username], created = Users.objects.get_or_create(username=username, defaults={
                "email": f"{username}@example.com", "password_hash": make_password(DEMO_PASSWORD), "display_name": name,
                "role": "admin" if username == "admin" else "user"})
            if not created and users[username].password_hash == "hash-fictiv":          # date vechi, fără parolă reală
                users[username].password_hash, users[username].role = make_password(DEMO_PASSWORD), ("admin" if username == "admin" else "user")
                users[username].save()
            TokenWallets.objects.get_or_create(user=users[username], defaults={"balance": 10})
        plans = {}
        for name, desc, price, per, tokens, unlimited, pid in [
                ("Lunar Plus", "30 de tokenuri pe lună", 2900, "month", 30, False, "price_test_plus"),
                ("Lunar Nelimitat", "Citire nelimitată pe durata abonamentului", 4900, "month", 0, True, "price_test_nelimitat"),
                ("Anual Plus", "Două luni gratuite", 29000, "year", 360, False, "price_test_anual")]:
            plans[name], _ = SubscriptionPlans.objects.get_or_create(name=name, defaults={
                "description": desc, "price_minor": price, "billing_interval": per, "tokens_per_period": tokens,
                "unlimited_reading": unlimited, "provider_price_id": pid})
        for name, tokens, price in [("Mic", 10, 900), ("Mediu", 30, 2400), ("Mare", 100, 6900)]:
            TokenPacks.objects.get_or_create(name=name, defaults={"tokens": tokens, "price_minor": price})
        stories = {}
        for author, title, slug, syn, mat, rating, chapters in [
                ("mihai", "Castelul Uitat", "castelul-uitat", "Un castel părăsit ascunde un secret.", "teen", 5, CASTEL),
                ("ioana", "Ultimul Tren", "ultimul-tren", "Un tren spre o destinație care nu apare pe orar.", "all", 4, TREN)]:
            stories[slug], created = Stories.all_objects.get_or_create(slug=slug, defaults={
                "author": users[author], "title": title, "synopsis": syn, "maturity_rating": mat,
                "status": "published", "rating_avg": rating})
            for number, ctitle, content, cost, choices in chapters:
                chapter, new = Chapters.objects.get_or_create(story=stories[slug], number=number, defaults={
                    "title": ctitle, "content": content, "token_cost": cost})
                if new:
                    Choices.objects.bulk_create([Choices(chapter=chapter, text=t, next_number=n, sort_order=i) for i, (t, n) in enumerate(choices)])
        # un utilizator blocat, cu motiv (pentru a vedea cum apare în administrare și în pagina utilizatorului)
        elena = users["elena"]
        if elena.status == "active" and not elena.ban_reason:
            elena.status, elena.ban_reason, elena.banned_at = "suspended", "Comentarii abuzive la povești (raportat de 3 cititori).", timezone.now()
            elena.save()
        # un abonament cu plată
        mihai = users["mihai"]
        if not Subscriptions.objects.filter(user=mihai).exists():
            now = timezone.now()
            sub = Subscriptions.objects.create(user=mihai, plan=plans["Lunar Plus"], period_start=now, period_end=now + timedelta(days=30))
            Payments.objects.create(user=mihai, subscription=sub, description="Abonament Lunar Plus", amount_minor=2900,
                                    currency="RON", status="succeeded", card_last4="4242", reference="pay_seed_0001")
            wallet = TokenWallets.objects.get(user=mihai); wallet.balance += 30; wallet.save()
            TokenTransactions.objects.create(user=mihai, amount=30, kind="purchase", description="Tokenuri din abonamentul Lunar Plus")
        # forum: două subiecte cu mesaje
        if not ForumThreads.objects.exists():
            first_story = next(iter(stories.values()), None)
            for author, cat, title, body, replies in [
                    ("ioana", "recenzii", "Ce poveste mi-ați recomanda?", "Caut o poveste cu multe alegeri și finaluri diferite.", [("mihai", "Încearcă una dintre poveștile din Descoperă, sortate după notă.")]),
                    ("andrei", "autori", "Cum scriu un capitol cu alegeri?", "La capitol, pe fiecare linie: text => numărul capitolului următor.", [("ioana", "Merge și „=> final” pentru sfârșitul poveștii.")])]:
                thread = ForumThreads.objects.create(author=users[author], category=cat, title=title, story=first_story if cat == "recenzii" else None)
                ForumPosts.objects.create(thread=thread, author=users[author], body=body)
                for who, text in replies:
                    ForumPosts.objects.create(thread=thread, author=users[who], body=text)
        self.stdout.write(self.style.SUCCESS(
            f"Date de test: {Users.objects.count()} utilizatori, {SubscriptionPlans.objects.count()} planuri, "
            f"{Stories.objects.count()} povești, {Chapters.objects.count()} capitole"))
