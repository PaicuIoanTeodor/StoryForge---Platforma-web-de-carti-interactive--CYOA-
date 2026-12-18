"""Teste automate pentru controllere (Laboratoarele 5 și 6).   Rulare:  python manage.py test web_mvc
Django folosește o bază de test separată, creată din migrări și ștearsă la final; baza reală nu este modificată."""

import re

from django.test import Client, TestCase
from django.urls import reverse

from librarie_modele.models import Choices, Favorites, ForumPosts, ReadingProgress, Reviews, Stories, SubscriptionPlans, Users


class AuthClient(Client):
    """Client de test care se autentifică singur, ca să nu repetăm tokenul în fiecare test:
    /api/users/<id>/... -> tokenul utilizatorului din rută; rutele de administrator și /admin-panel/ -> administratorul;
    paginile de utilizator -> o sesiune de utilizator. Pentru teste fără autentificare se folosește un Client obișnuit (self.anon)."""

    def __init__(self, test, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.test = test

    def _who(self, path, method):
        t = self.test
        m = re.match(r"/api/users/(\d+)", path)
        if m:
            user = Users.objects.filter(pk=int(m.group(1))).first()
            return user if user and user.status != "deleted" else t.admin
        if path.startswith(("/admin-panel/", "/api/admin/")) or path == "/api/users" or (path.startswith("/api/plans") and method in ("POST", "PUT")):
            return t.admin
        return t.ana

    def request(self, **request):
        path, method = request.get("PATH_INFO", ""), request.get("REQUEST_METHOD", "GET")
        if path.startswith("/api/"):
            if "HTTP_AUTHORIZATION" not in request and not path.startswith("/api/login") and (
                    re.match(r"/api/users", path) or path.startswith(("/api/admin/", "/api/plans", "/api/forum/posts"))):
                request["HTTP_AUTHORIZATION"] = "Bearer " + self.test.c.auth.issue_token(self._who(path, method))
        elif not path.startswith(("/static/", "/login/")):
            session = self.session
            session["uid"] = self._who(path, method).id
            session.save()
        return super().request(**request)


class SubscriptionPlansControllerTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.plan = SubscriptionPlans.objects.create(name="Lunar Plus", billing_interval="month", currency="RON",
                                                    price_minor=2900, tokens_per_period=30)

    def payload(self, **extra):
        data = {"name": "Anual Plus", "description": "Două luni gratuite", "billing_interval": "year", "currency": "EUR",
                "price": "99.50", "tokens_per_period": "360", "provider_price_id": "price_x", "is_active": "on"}
        data.update(extra)
        return data

    def test_index_lists_plans(self):
        r = self.client.get(reverse("subscriptions_index"))
        self.assertContains(r, "Lunar Plus")
        self.assertContains(r, "29,00 RON")
        self.assertContains(r, reverse("subscriptions_edit", args=[self.plan.id]))

    def test_details_and_404(self):
        self.assertContains(self.client.get(reverse("subscriptions_details", args=[self.plan.id])), "Lunar Plus")
        self.assertEqual(self.client.get(reverse("subscriptions_details", args=[9999])).status_code, 404)

    def test_create_get_has_select_and_checkboxes(self):
        r = self.client.get(reverse("subscriptions_create"))
        self.assertContains(r, 'name="billing_interval"')
        self.assertContains(r, 'type="checkbox"')
        self.assertContains(r, "csrfmiddlewaretoken")

    def test_create_post_saves_price_in_minor_units(self):
        r = self.client.post(reverse("subscriptions_create"), self.payload())
        plan = SubscriptionPlans.objects.get(name="Anual Plus")
        self.assertRedirects(r, reverse("subscriptions_details", args=[plan.id]))
        self.assertEqual((plan.price_minor, plan.billing_interval, plan.currency, plan.is_active, plan.unlimited_reading),
                         (9950, "year", "EUR", True, False))

    def test_unchecked_active_box_means_inactive(self):
        data = self.payload(); del data["is_active"]
        self.client.post(reverse("subscriptions_create"), data)
        self.assertFalse(SubscriptionPlans.objects.get(name="Anual Plus").is_active)

    def test_validation_messages_in_romanian(self):
        r = self.client.post(reverse("subscriptions_create"), self.payload(name="", price="-1"))
        self.assertContains(r, "Câmpul este obligatoriu.")
        self.assertContains(r, "cel puțin 0")
        self.assertEqual(SubscriptionPlans.objects.count(), 1)

    def test_plan_needs_tokens_or_unlimited(self):
        r = self.client.post(reverse("subscriptions_create"), self.payload(tokens_per_period="0"))
        self.assertContains(r, "tokenuri sau citire nelimitată")
        ok = self.client.post(reverse("subscriptions_create"), self.payload(tokens_per_period="0", unlimited_reading="on"))
        self.assertEqual(ok.status_code, 302)

    def test_edit_get_prefilled_and_post_updates(self):
        r = self.client.get(reverse("subscriptions_edit", args=[self.plan.id]))
        self.assertContains(r, 'value="Lunar Plus"')
        self.assertContains(r, 'value="29.00"')
        r = self.client.post(reverse("subscriptions_edit", args=[self.plan.id]), self.payload(name="Lunar Plus+", price="31"))
        self.assertRedirects(r, reverse("subscriptions_details", args=[self.plan.id]))
        self.plan.refresh_from_db()
        self.assertEqual((self.plan.name, self.plan.price_minor), ("Lunar Plus+", 3100))

    def test_edit_unknown_404_and_wrong_method_405(self):
        self.assertEqual(self.client.get(reverse("subscriptions_edit", args=[9999])).status_code, 404)
        self.assertEqual(self.client.post(reverse("subscriptions_index")).status_code, 405)


class StoriesControllerTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.mihai = Users.objects.create(username="mihai", email="m@x.ro", password_hash="x", display_name="Mihai Popescu")
        cls.ioana = Users.objects.create(username="ioana", email="i@x.ro", password_hash="x", display_name="Ioana Marin")
        cls.gone = Users.objects.create(username="vechi", email="v@x.ro", password_hash="x", status="deleted")
        Stories.objects.create(author=cls.mihai, title="Castelul Uitat", slug="castelul-uitat", status="published")

    def payload(self, **extra):
        data = {"author": str(self.ioana.id), "title": "Ultimul Tren", "slug": "", "synopsis": "Un tren fără orar.",
                "language": "ro", "maturity_rating": "all", "status": "draft", "default_chapter_cost": "2"}
        data.update(extra)
        return data

    def test_index_shows_author_name_from_other_table(self):
        r = self.client.get(reverse("stories_index"))
        self.assertContains(r, "Mihai Popescu")          # câmp din tabelul users
        self.assertContains(r, "Castelul Uitat")         # câmp din tabelul stories
        self.assertContains(r, "publicată")

    def test_index_uses_a_single_query(self):
        with self.assertNumQueries(1):                   # select_related: povestea și autorul într-un singur JOIN
            self.client.get(reverse("stories_index"))

    def test_create_get_lists_active_authors_only(self):
        r = self.client.get(reverse("stories_create"))
        self.assertContains(r, "Mihai Popescu (mihai)")
        self.assertContains(r, "Ioana Marin (ioana)")
        self.assertNotContains(r, "vechi")
        self.assertContains(r, "csrfmiddlewaretoken")

    def test_create_post_saves_with_foreign_key_and_auto_slug(self):
        r = self.client.post(reverse("stories_create"), self.payload())
        self.assertRedirects(r, reverse("stories_index"))
        story = Stories.objects.get(title="Ultimul Tren")
        self.assertEqual((story.author_id, story.slug, story.default_chapter_cost), (self.ioana.id, "ultimul-tren", 2))

    def test_create_requires_author_and_title_in_romanian(self):
        r = self.client.post(reverse("stories_create"), self.payload(author="", title=""))
        self.assertContains(r, "Câmpul este obligatoriu.")
        self.assertEqual(Stories.objects.count(), 1)

    def test_create_rejects_unknown_author_and_duplicate_slug(self):
        self.assertContains(self.client.post(reverse("stories_create"), self.payload(author="9999")), "Alegere invalidă")
        self.assertContains(self.client.post(reverse("stories_create"), self.payload(title="Castelul Uitat")), "deja folosit")
        self.assertEqual(Stories.objects.count(), 1)


# ============================ nivelul Services, API și administrare ============================
import json

from django.core.cache import cache

from librarie_modele.models import (AuditLogs, ChapterUnlocks, Chapters, Notifications, Payments, Subscriptions,
                                    TokenWallets)
from servicii.container import Container, reset_provider
from servicii.di import ContainerBuilder, DependencyError, Lifetime
from servicii.interfaces import IForumService, IPaymentGateway, IUserService
from servicii.exceptions import (AccountBannedError, BusinessValidationError, ContentBlockedError, InsufficientTokensError, NotFoundError,
                                 PaymentError)
from servicii.payment_gateway import FakePaymentGateway, PaymentResult
from servicii.story_service import parse_choices

GOOD_CARD = "4242 4242 4242 4242"


class ServiceTestBase(TestCase):
    """Baza pentru testele de business: fiecare test are propriul container (Dependency Injection) și cache curat."""

    def setUp(self):
        cache.clear()
        reset_provider()                                  # container nou = MemoryCacheService nou (cache curat)
        self.c = Container()
        self.ana = Users.objects.create(username="ana", email="a@x.ro", password_hash="x", display_name="Ana Pop")
        self.bob = Users.objects.create(username="bob", email="b@x.ro", password_hash="x", display_name="Bob")
        self.story = Stories.objects.create(author=self.ana, title="Povestea", slug="povestea", status="published", default_chapter_cost=2)
        self.ch1 = Chapters.objects.create(story=self.story, number=1, title="Unu", content="Text 1", token_cost=0)
        self.ch2 = Chapters.objects.create(story=self.story, number=2, title="Doi", content="Text 2")
        self.admin = Users.objects.create(username="admin", email="admin@x.ro", password_hash="x", display_name="Admin", role="admin")
        self.client, self.anon = AuthClient(self), Client()
        self.cheap = SubscriptionPlans.objects.create(name="Mic", billing_interval="month", price_minor=1000, tokens_per_period=10)
        self.big = SubscriptionPlans.objects.create(name="Mare", billing_interval="month", price_minor=3000, tokens_per_period=0, unlimited_reading=True)

    def bearer(self, user):
        return "Bearer " + self.c.auth.issue_token(user)

    def balance(self, user):
        return self.c.wallet_accessor.get_balance(user.id)


class SubscriptionServiceTests(ServiceTestBase):

    def test_purchase_creates_subscription_payment_tokens_and_events(self):
        sub = self.c.subscriptions.purchase(self.ana.id, self.cheap.id, GOOD_CARD)
        self.assertEqual(sub.status, "active")
        self.assertEqual(self.balance(self.ana), 10)
        pay = Payments.objects.get(user=self.ana)
        self.assertEqual((pay.status, pay.card_last4, pay.amount_minor), ("succeeded", "4242", 1000))
        self.assertTrue(AuditLogs.objects.filter(event="SubscriptionPurchased").exists())            # consumator 1: audit
        self.assertTrue(Notifications.objects.filter(user=self.ana, message__contains="Mic").exists())  # consumator 2: notificări

    def test_declined_card_records_failed_payment_and_no_subscription(self):
        with self.assertRaises(PaymentError):
            self.c.subscriptions.purchase(self.ana.id, self.cheap.id, "4242 4242 4242 0002")
        self.assertFalse(Subscriptions.objects.exists())
        self.assertEqual(Payments.objects.get().status, "failed")
        self.assertEqual(self.balance(self.ana), 0)
        self.assertTrue(Notifications.objects.filter(user=self.ana, message__contains="eșuat").exists())

    def test_invalid_card_number_rejected(self):
        with self.assertRaises(PaymentError):
            self.c.subscriptions.purchase(self.ana.id, self.cheap.id, "123")

    def test_banned_user_cannot_buy_and_gets_reason(self):
        self.c.users.ban(self.ana.id, "Fraudă cu cardul")
        with self.assertRaises(AccountBannedError) as ctx:
            self.c.subscriptions.purchase(self.ana.id, self.cheap.id, GOOD_CARD)
        self.assertEqual(ctx.exception.extra["reason"], "Fraudă cu cardul")

    def test_upgrade_replaces_subscription_and_downgrade_keeps_period(self):
        first = self.c.subscriptions.purchase(self.ana.id, self.cheap.id, GOOD_CARD)
        up = self.c.subscriptions.upgrade(self.ana.id, self.big.id, GOOD_CARD)
        self.assertEqual(Subscriptions.objects.get(pk=first.id).status, "canceled")
        self.assertEqual(self.c.subscription_accessor.get_active(self.ana.id).plan, self.big)
        down = self.c.subscriptions.downgrade(self.ana.id, self.cheap.id)
        self.assertEqual(down.period_end, up.period_end)
        self.assertEqual(Payments.objects.filter(status="succeeded").count(), 2)       # downgrade nu plătește

    def test_upgrade_and_downgrade_direction_rules(self):
        self.c.subscriptions.purchase(self.ana.id, self.big.id, GOOD_CARD)
        with self.assertRaises(BusinessValidationError):
            self.c.subscriptions.upgrade(self.ana.id, self.cheap.id, GOOD_CARD)        # nu e mai scump
        with self.assertRaises(BusinessValidationError):
            self.c.subscriptions.upgrade(self.ana.id, self.big.id, GOOD_CARD)          # același plan
        with self.assertRaises(BusinessValidationError):
            self.c.subscriptions.downgrade(self.bob.id, self.cheap.id)                 # bob nu are abonament

    def test_plans_list_is_cached_and_invalidated_on_change(self):
        self.assertEqual(len(self.c.subscriptions.list_active_plans()), 2)
        with self.assertNumQueries(0):
            self.c.subscriptions.list_active_plans()                                   # al doilea apel vine din cache
        self.c.subscriptions.create_plan({"name": "Nou", "billing_interval": "year", "currency": "RON", "price_minor": 100, "is_active": True,
                                          "tokens_per_period": 1})                     # serviciul invalidează cache-ul
        self.assertEqual(len(self.c.subscriptions.list_active_plans()), 3)

    def test_cancel_keeps_access_until_period_end(self):
        self.c.subscriptions.purchase(self.ana.id, self.cheap.id, GOOD_CARD)
        self.c.subscriptions.cancel(self.ana.id)
        self.assertEqual(self.c.subscription_accessor.get_active(self.ana.id).status, "canceled")
        with self.assertRaises(BusinessValidationError):
            self.c.subscriptions.cancel(self.ana.id)

    def test_failing_gateway_can_be_injected(self):
        class Down:
            def charge(self, *a):
                return PaymentResult(False, reason="Procesator indisponibil")
        c = Container(gateway=Down())
        with self.assertRaises(PaymentError):
            c.subscriptions.purchase(self.ana.id, self.cheap.id, GOOD_CARD)


class ReadingServiceTests(ServiceTestBase):

    def test_free_chapter_unlocks_without_charge(self):
        r = self.c.reading.open_chapter(self.bob.id, self.ch1.id)
        self.assertEqual((r["charged"], r["balance"]), (0, 0))
        self.assertTrue(ChapterUnlocks.objects.filter(user=self.bob, chapter=self.ch1).exists())

    def test_paid_chapter_needs_tokens_then_charges_once(self):
        with self.assertRaises(InsufficientTokensError):
            self.c.reading.open_chapter(self.bob.id, self.ch2.id)
        self.c.wallet_accessor.change(self.bob.id, 5, "adjustment", "test")
        self.assertEqual(self.c.reading.open_chapter(self.bob.id, self.ch2.id)["charged"], 2)    # costul implicit al poveștii
        self.assertEqual(self.c.reading.open_chapter(self.bob.id, self.ch2.id)["charged"], 0)    # reciteste gratuit
        self.assertEqual(self.balance(self.bob), 3)

    def test_unlimited_plan_reads_for_free(self):
        self.c.subscriptions.purchase(self.bob.id, self.big.id, GOOD_CARD)
        self.assertEqual(self.c.reading.open_chapter(self.bob.id, self.ch2.id)["charged"], 0)

    def test_blocked_story_and_banned_user_cannot_read(self):
        self.c.stories.block(self.story.id, "Conținut nepotrivit")
        with self.assertRaises(ContentBlockedError) as ctx:
            self.c.reading.open_chapter(self.bob.id, self.ch1.id)
        self.assertEqual(ctx.exception.extra["reason"], "Conținut nepotrivit")
        self.c.stories.unblock(self.story.id)
        self.c.users.ban(self.bob.id, "Spam în comentarii")
        with self.assertRaises(AccountBannedError):
            self.c.reading.open_chapter(self.bob.id, self.ch1.id)

    def test_choices_point_to_existing_chapters(self):
        self.c.chapter_accessor.save(self.story.id, {"number": 1, "title": "Unu", "content": "T", "token_cost": 0,
                                                     "choices": [("Mergi", 2), ("Final", None), ("Spre nicăieri", 9)]}, self.ch1.id)
        choices = self.c.reading.open_chapter(self.bob.id, self.ch1.id)["choices"]
        self.assertEqual([(c["text"], c["chapter_id"]) for c in choices], [("Mergi", self.ch2.id), ("Final", None), ("Spre nicăieri", None)])


class AdminServiceTests(ServiceTestBase):

    def test_ban_requires_reason_and_stores_it(self):
        with self.assertRaises(BusinessValidationError):
            self.c.users.ban(self.ana.id, "  ")
        self.c.users.ban(self.ana.id, "Limbaj injurios")
        self.ana.refresh_from_db()
        self.assertEqual((self.ana.status, self.ana.ban_reason), ("suspended", "Limbaj injurios"))
        self.assertIsNotNone(self.ana.banned_at)
        self.assertTrue(Notifications.objects.filter(user=self.ana, message__contains="Limbaj injurios").exists())
        self.c.users.unban(self.ana.id)
        self.ana.refresh_from_db()
        self.assertEqual((self.ana.status, self.ana.ban_reason), ("active", None))

    def test_soft_delete_hides_story_but_keeps_row_and_restore_works(self):
        self.c.stories.delete(self.story.id)
        self.assertFalse(Stories.objects.filter(pk=self.story.id).exists())
        self.assertTrue(Stories.all_objects.filter(pk=self.story.id, is_deleted=True).exists())
        self.assertEqual(self.c.stories.list_catalog(), [])
        self.c.stories.restore(self.story.id)
        self.assertEqual(len(self.c.stories.list_catalog()), 1)

    def test_blocked_story_leaves_catalog_and_author_is_notified(self):
        self.assertEqual(len(self.c.stories.list_catalog()), 1)
        self.c.stories.block(self.story.id, "Drepturi de autor")
        self.assertEqual(self.c.stories.list_catalog(), [])                            # cache invalidat de serviciu
        self.assertTrue(Notifications.objects.filter(user=self.ana, message__contains="Drepturi de autor").exists())

    def test_every_event_reaches_three_independent_consumers(self):
        received = {"a": [], "b": []}
        self.c.bus.subscribe(lambda e: received["a"].append(e.type))
        self.c.bus.subscribe(lambda e: received["b"].append(e.type))
        self.c.users.ban(self.ana.id, "Motiv valid")
        self.assertEqual(received["a"], ["UserBanned"]); self.assertEqual(received["b"], ["UserBanned"])
        self.assertEqual(AuditLogs.objects.filter(event="UserBanned").count(), 1)

    def test_failing_consumer_does_not_break_business_operation(self):
        def broken(event):
            raise RuntimeError("boom")
        self.c.bus.subscribe(broken)
        self.c.users.ban(self.ana.id, "Motiv valid")
        self.ana.refresh_from_db()
        self.assertEqual(self.ana.status, "suspended")

    def test_parse_choices(self):
        self.assertEqual(parse_choices("Mergi => 3\nStop\n\nÎnapoi => final"), [("Mergi", 3), ("Stop", None), ("Înapoi", None)])
        with self.assertRaises(BusinessValidationError):
            parse_choices("Rău => abc")


class ApiTests(ServiceTestBase):

    def post(self, url, data=None):
        return self.client.post(url, json.dumps(data or {}), content_type="application/json")

    def test_get_plans_returns_dto_not_entity(self):
        r = self.client.get("/api/plans")
        self.assertEqual(r.status_code, 200)
        plan = next(p for p in r.json() if p["name"] == "Mic")
        self.assertEqual((plan["price"], plan["interval_label"]), (10.0, "lunar"))
        self.assertNotIn("price_minor", plan)

    def test_get_plan_by_id_and_404(self):
        self.assertEqual(self.client.get(f"/api/plans/{self.cheap.id}").json()["name"], "Mic")
        self.assertEqual(self.client.get("/api/plans/9999").status_code, 404)

    def test_post_and_put_plan(self):
        body = {"name": "Via API", "billing_interval": "year", "currency": "EUR", "price": "99.5", "tokens_per_period": 100, "is_active": True}
        r = self.post("/api/plans", body)
        self.assertEqual((r.status_code, r.json()["price"]), (201, 99.5))
        put = self.client.put(f"/api/plans/{r.json()['id']}", json.dumps({**body, "name": "Schimbat", "price": "10"}), content_type="application/json")
        self.assertEqual((put.status_code, put.json()["name"]), (200, "Schimbat"))
        bad = self.post("/api/plans", {**body, "price": "-1"})
        self.assertEqual(bad.status_code, 422)
        self.assertIn("price", bad.json()["fields"])
        self.assertEqual(self.client.put("/api/plans/9999", json.dumps(body), content_type="application/json").status_code, 404)

    def test_upgrade_route_with_plan_id_then_downgrade_route(self):
        r = self.post(f"/api/users/{self.ana.id}/upgrade/{self.big.id}", {"card_number": GOOD_CARD})
        self.assertEqual(r.status_code, 201)
        self.assertEqual(self.client.get(f"/api/users/{self.ana.id}").json()["subscription"]["plan"], "Mare")
        r = self.post(f"/api/users/{self.ana.id}/downgrade/{self.cheap.id}")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.client.get(f"/api/users/{self.ana.id}").json()["subscription"]["plan"], "Mic")

    def test_payment_failure_is_402_with_message(self):
        r = self.post(f"/api/users/{self.ana.id}/upgrade/{self.cheap.id}", {"card_number": "4242 4242 4242 0002"})
        self.assertEqual(r.status_code, 402)
        self.assertEqual(r.json()["error"], "payment_failed")

    def test_banned_user_gets_403_with_reason_but_can_read_profile(self):
        self.c.users.ban(self.ana.id, "Spam repetat")
        r = self.post(f"/api/users/{self.ana.id}/upgrade/{self.cheap.id}", {"card_number": GOOD_CARD})
        self.assertEqual((r.status_code, r.json()["reason"]), (403, "Spam repetat"))
        me = self.client.get(f"/api/users/{self.ana.id}").json()
        self.assertEqual((me["is_banned"], me["ban_reason"]), (True, "Spam repetat"))

    def test_open_chapter_flow_and_insufficient_tokens(self):
        r = self.post(f"/api/users/{self.bob.id}/chapters/{self.ch2.id}/open")
        self.assertEqual((r.status_code, r.json()["error"]), (402, "insufficient_tokens"))
        self.assertEqual(self.post(f"/api/users/{self.bob.id}/chapters/{self.ch1.id}/open").json()["chapter"]["title"], "Unu")

    def test_catalog_search_story_and_unlocked_flags(self):
        self.assertEqual(len(self.client.get("/api/stories?q=povest").json()["items"]), 1)
        self.assertEqual(self.client.get("/api/stories?q=zzz").json()["items"], [])
        self.post(f"/api/users/{self.bob.id}/chapters/{self.ch1.id}/open")
        chapters = self.client.get("/api/stories/povestea", HTTP_AUTHORIZATION=self.bearer(self.bob)).json()["chapters"]
        self.assertEqual([c["unlocked"] for c in chapters], [True, False])

    def test_blocked_story_is_403_and_unknown_user_404_and_bad_json_422(self):
        self.c.stories.block(self.story.id, "Motiv blocare")
        self.assertEqual(self.client.get("/api/stories/povestea").status_code, 403)
        self.assertEqual(self.client.get("/api/users/9999").status_code, 404)
        self.assertEqual(self.client.post(f"/api/users/{self.ana.id}/upgrade/{self.cheap.id}", "{nu json", content_type="application/json").status_code, 422)
        self.assertEqual(self.client.delete("/api/plans").status_code, 405)

    def test_notifications_and_payments_endpoints(self):
        self.post(f"/api/users/{self.ana.id}/upgrade/{self.cheap.id}", {"card_number": GOOD_CARD})
        n = self.client.get(f"/api/users/{self.ana.id}/notifications").json()
        self.assertEqual(n["unread"], 1)
        self.post(f"/api/users/{self.ana.id}/notifications/read")
        self.assertEqual(self.client.get(f"/api/users/{self.ana.id}/notifications").json()["unread"], 0)
        self.assertEqual(self.client.get(f"/api/users/{self.ana.id}/payments").json()[0]["status"], "succeeded")


class AdminPagesTests(ServiceTestBase):

    def test_pages_render(self):
        for url in ["/admin-panel/", "/admin-panel/utilizatori/", f"/admin-panel/utilizatori/{self.ana.id}/", "/admin-panel/povesti/",
                    f"/admin-panel/povesti/{self.story.id}/", "/admin-panel/povesti/create/", f"/admin-panel/povesti/{self.story.id}/edit/",
                    f"/admin-panel/povesti/{self.story.id}/capitole/create/", f"/admin-panel/povesti/{self.story.id}/capitole/{self.ch1.id}/edit/",
                    "/admin-panel/plati/", "/admin-panel/audit/", "/"]:
            self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_ban_from_admin_shows_reason_on_user_page_and_list(self):
        r = self.client.post(f"/admin-panel/utilizatori/{self.ana.id}/ban/", {"reason": "Hărțuire în comentarii"}, follow=True)
        self.assertContains(r, "Utilizator blocat")
        self.assertContains(r, "Hărțuire în comentarii")
        self.assertContains(self.client.get("/admin-panel/utilizatori/"), "Hărțuire în comentarii")
        r = self.client.post(f"/admin-panel/utilizatori/{self.ana.id}/unban/", follow=True)
        self.assertNotContains(r, "Utilizator blocat")

    def test_ban_without_reason_is_rejected(self):
        r = self.client.post(f"/admin-panel/utilizatori/{self.ana.id}/ban/", {"reason": "x"}, follow=True)
        self.assertContains(r, "Motivul blocării este obligatoriu")
        self.ana.refresh_from_db(); self.assertEqual(self.ana.status, "active")

    def test_story_crud_with_logical_delete_and_restore(self):
        data = {"author": self.bob.id, "title": "Poveste Nouă", "slug": "", "synopsis": "S", "language": "ro", "maturity_rating": "all",
                "status": "published", "default_chapter_cost": "1"}
        r = self.client.post("/admin-panel/povesti/create/", data)
        story = Stories.objects.get(slug="poveste-noua")
        self.assertRedirects(r, f"/admin-panel/povesti/{story.id}/")
        self.client.post(f"/admin-panel/povesti/{story.id}/edit/", {**data, "title": "Titlu Modificat", "slug": "poveste-noua"})
        story.refresh_from_db(); self.assertEqual(story.title, "Titlu Modificat")
        self.client.post(f"/admin-panel/povesti/{story.id}/delete/")
        self.assertNotContains(self.client.get("/admin-panel/povesti/"), "Titlu Modificat")
        self.assertContains(self.client.get("/admin-panel/povesti/?sterse=1"), "Titlu Modificat")
        self.client.post(f"/admin-panel/povesti/{story.id}/restore/")
        self.assertContains(self.client.get("/admin-panel/povesti/"), "Titlu Modificat")

    def test_edit_keeps_banned_author_and_own_slug(self):
        self.c.users.ban(self.ana.id, "Motiv de blocare")
        data = {"author": self.ana.id, "title": "Povestea", "slug": "povestea", "synopsis": "", "language": "ro", "maturity_rating": "all",
                "status": "published", "default_chapter_cost": "2"}
        self.assertEqual(self.client.post(f"/admin-panel/povesti/{self.story.id}/edit/", data).status_code, 302)

    def test_story_block_requires_reason_and_shows_it(self):
        self.client.post(f"/admin-panel/povesti/{self.story.id}/block/", {"reason": "ab"})
        self.story.refresh_from_db(); self.assertFalse(self.story.is_blocked)
        r = self.client.post(f"/admin-panel/povesti/{self.story.id}/block/", {"reason": "Încalcă regulile"}, follow=True)
        self.assertContains(r, "Poveste blocată")
        self.assertContains(r, "Încalcă regulile")
        r = self.client.post(f"/admin-panel/povesti/{self.story.id}/unblock/", follow=True)
        self.assertNotContains(r, "Poveste blocată")

    def test_chapter_crud_with_choices(self):
        url = f"/admin-panel/povesti/{self.story.id}/capitole/create/"
        self.assertContains(self.client.post(url, {"number": 1, "title": "X", "content": "Y"}), "există deja")
        r = self.client.post(url, {"number": 3, "title": "Trei", "content": "Text", "token_cost": "", "choices_text": "Mergi => 1\nStop"})
        self.assertEqual(r.status_code, 302)
        ch = Chapters.objects.get(story=self.story, number=3)
        self.assertEqual([(c.text, c.next_number) for c in ch.choices.all()], [("Mergi", 1), ("Stop", None)])
        self.assertContains(self.client.get(f"/admin-panel/povesti/{self.story.id}/capitole/{ch.id}/edit/"), "Mergi =&gt; 1")
        self.client.post(f"/admin-panel/povesti/{self.story.id}/capitole/{ch.id}/delete/")
        self.assertFalse(Chapters.objects.filter(pk=ch.id).exists())
        self.assertContains(self.client.post(url, {"number": 4, "title": "Patru", "content": "T", "choices_text": "Rău => abc"}), "Număr de capitol invalid")

    def test_payments_filter(self):
        self.c.subscriptions.purchase(self.ana.id, self.cheap.id, GOOD_CARD)
        try:
            self.c.subscriptions.purchase(self.bob.id, self.cheap.id, "4242 4242 4242 0002")
        except PaymentError:
            pass
        self.assertContains(self.client.get("/admin-panel/plati/?stare=failed"), "Card refuzat")
        self.assertNotContains(self.client.get("/admin-panel/plati/?stare=succeeded"), "Card refuzat")

    def test_admin_actions_are_post_only(self):
        self.assertEqual(self.client.get(f"/admin-panel/utilizatori/{self.ana.id}/ban/").status_code, 405)
        self.assertEqual(self.client.get(f"/admin-panel/povesti/{self.story.id}/delete/").status_code, 405)
        self.assertEqual(self.client.get("/admin-panel/utilizatori/9999/").status_code, 404)


class AdminUserCrudTests(ServiceTestBase):
    """Administratorul creează, editează, șterge (logic) și restaurează utilizatori."""

    def payload(self, **extra):
        data = {"username": "maria", "email": "maria@example.com", "display_name": "Maria", "password": "parola123"}
        data.update(extra)
        return data

    def test_create_user_hashes_password_and_logs_event(self):
        r = self.client.post(reverse("admin_user_create"), self.payload())
        user = Users.objects.get(username="maria")
        self.assertRedirects(r, reverse("admin_user", args=[user.id]))
        self.assertNotEqual(user.password_hash, "parola123")
        self.assertTrue(user.password_hash.startswith("pbkdf2_"))
        from librarie_modele.models import AuditLogs
        self.assertTrue(AuditLogs.objects.filter(event="UserCreated").exists())

    def test_create_validation(self):
        self.client.post(reverse("admin_user_create"), self.payload())
        r = self.client.post(reverse("admin_user_create"), self.payload(email="altul@example.com"))
        self.assertContains(r, "există deja")
        r = self.client.post(reverse("admin_user_create"), self.payload(username="nou", password=""))
        self.assertContains(r, "obligatoriu")
        self.assertFalse(Users.objects.filter(username="nou").exists())

    def test_edit_keeps_password_when_blank(self):
        self.client.post(reverse("admin_user_create"), self.payload())
        user = Users.objects.get(username="maria")
        old = user.password_hash
        self.client.post(reverse("admin_user_edit", args=[user.id]), self.payload(display_name="Maria P.", password=""))
        user.refresh_from_db()
        self.assertEqual(user.display_name, "Maria P.")
        self.assertEqual(user.password_hash, old)
        self.client.post(reverse("admin_user_edit", args=[user.id]), self.payload(password="altaparola1"))
        user.refresh_from_db()
        self.assertNotEqual(user.password_hash, old)

    def test_logical_delete_hides_from_lists_and_api_then_restore(self):
        self.client.post(reverse("admin_user_create"), self.payload())
        user = Users.objects.get(username="maria")
        self.client.post(reverse("admin_user_delete", args=[user.id]))
        user.refresh_from_db()
        self.assertEqual(user.status, "deleted")                      # rândul rămâne în baza de date
        self.assertNotContains(self.client.get(reverse("admin_users")), "maria@example.com")
        self.assertContains(self.client.get(reverse("admin_users") + "?sterse=1"), "maria@example.com")
        self.assertEqual(self.client.get(f"/api/users/{user.id}").status_code, 404)
        self.assertContains(self.client.get(reverse("admin_user", args=[user.id])), "Restaurează")
        self.client.post(reverse("admin_user_restore", args=[user.id]))
        user.refresh_from_db()
        self.assertEqual(user.status, "active")
        self.assertEqual(self.client.get(f"/api/users/{user.id}").status_code, 200)

    def test_ban_still_works_and_user_actions_are_post_only(self):
        self.client.post(reverse("admin_user_create"), self.payload())
        user = Users.objects.get(username="maria")
        self.client.post(reverse("admin_user_ban", args=[user.id]), {"reason": "Spam repetat în comentarii"})
        user.refresh_from_db()
        self.assertEqual(user.status, "suspended")
        self.assertContains(self.client.get(reverse("admin_user", args=[user.id])), "Spam repetat")
        self.assertEqual(self.client.get(reverse("admin_user_delete", args=[user.id])).status_code, 405)


class MapperTests(ServiceTestBase):
    def test_automatic_mapper_copies_same_name_fields_and_applies_custom_rules(self):
        from servicii.mapper import PlanDto, to_plan_dto
        dto = to_plan_dto(self.cheap)
        self.assertIsInstance(dto, PlanDto)
        self.assertEqual((dto.id, dto.name, dto.tokens_per_period), (self.cheap.id, "Mic", 10))   # copiate automat
        self.assertEqual(dto.price, 10.0)                                                         # regulă proprie: price_minor / 100
        self.assertFalse(hasattr(dto, "price_minor"))                                             # DTO diferit de entitate


class AuthorApiTests(ServiceTestBase):
    """Orice utilizator poate scrie povești prin API; cine vrea doar citește. Fiecare autor modifică doar poveștile lui."""
    import json as _json

    def call(self, method, url, body=None):
        return getattr(self.client, method)(url, data=self._json.dumps(body) if body is not None else "", content_type="application/json")

    def test_user_creates_story_chapters_and_publishes(self):
        r = self.call("post", f"/api/users/{self.bob.id}/stories", {"title": "Drumul meu", "synopsis": "Test"})
        self.assertEqual(r.status_code, 201)
        story = r.json()
        self.assertEqual((story["status"], story["slug"]), ("draft", "drumul-meu"))        # implicit ciornă, slug generat
        self.assertEqual(Stories.objects.get(pk=story["id"]).author_id, self.bob.id)       # autorul = utilizatorul din rută
        url = f"/api/users/{self.bob.id}/stories/{story['id']}"
        r = self.call("post", url + "/chapters", {"number": 1, "title": "Început", "content": "Text",
                                                  "choices": [{"text": "Mergi", "next": 2}, {"text": "Oprești"}]})
        self.assertEqual(r.status_code, 201)
        self.assertEqual(self.call("get", url).json()["chapters"][0]["title"], "Început")
        self.assertNotIn("Drumul meu", [s["title"] for s in self.client.get("/api/stories").json()["items"]])   # ciorna nu apare în catalog
        r = self.call("put", url, {"status": "published"})
        self.assertEqual((r.status_code, r.json()["status"], r.json()["title"]), (200, "published", "Drumul meu"))
        self.assertIn("Drumul meu", [s["title"] for s in self.client.get("/api/stories").json()["items"]])
        self.assertEqual(len(self.call("get", f"/api/users/{self.bob.id}/stories").json()), 1)

    def test_validation_and_unique_slug(self):
        r = self.call("post", f"/api/users/{self.bob.id}/stories", {"synopsis": "fără titlu"})
        self.assertEqual(r.status_code, 422)
        self.assertIn("title", r.json()["fields"])
        r = self.call("post", f"/api/users/{self.bob.id}/stories", {"title": "Povestea"})        # slug „povestea” există deja
        self.assertEqual(r.status_code, 422)
        self.assertIn("slug", r.json()["fields"])

    def test_cannot_touch_other_authors_story(self):
        url = f"/api/users/{self.bob.id}/stories/{self.story.id}"               # povestea aparține Anei
        self.assertEqual(self.call("put", url, {"title": "Furat"}).status_code, 403)
        self.assertEqual(self.call("delete", url).status_code, 403)
        self.assertEqual(self.call("post", url + "/chapters", {"number": 9, "title": "x", "content": "y"}).status_code, 403)
        self.story.refresh_from_db()
        self.assertEqual(self.story.title, "Povestea")

    def test_banned_user_cannot_write_and_blocked_story_cannot_be_edited(self):
        self.c.stories.block(self.story.id, "Conținut nepotrivit")
        url = f"/api/users/{self.ana.id}/stories/{self.story.id}"
        r = self.call("put", url, {"title": "Altceva"})
        self.assertEqual((r.status_code, r.json()["error"]), (403, "content_blocked"))
        self.assertEqual(self.call("get", url).json()["block_reason"], "Conținut nepotrivit")   # autorul vede motivul
        self.c.users.ban(self.bob.id, "Spam repetat")
        r = self.call("post", f"/api/users/{self.bob.id}/stories", {"title": "Nou"})
        self.assertEqual((r.status_code, r.json()["error"]), (403, "account_banned"))

    def test_delete_story_is_logical_and_deleted_chapter_removed(self):
        url = f"/api/users/{self.ana.id}/stories/{self.story.id}"
        self.assertEqual(self.call("delete", f"{url}/chapters/{self.ch2.id}").status_code, 200)
        self.assertEqual(self.call("delete", url).status_code, 200)
        self.assertTrue(Stories.all_objects.get(pk=self.story.id).is_deleted)                  # rămâne în baza de date
        self.assertEqual(self.call("get", url).status_code, 404)
        self.assertEqual(self.call("get", f"/api/users/{self.ana.id}/stories").json(), [])

    def test_author_can_load_full_chapter_for_editing(self):
        url = f"/api/users/{self.ana.id}/stories/{self.story.id}/chapters/{self.ch1.id}"
        d = self.call("get", url).json()
        self.assertEqual((d["title"], d["content"]), ("Unu", "Text 1"))
        self.assertEqual(self.anon.get(f"/api/users/{self.bob.id}/stories/{self.story.id}/chapters/{self.ch1.id}",
                                       HTTP_AUTHORIZATION=self.bearer(self.bob)).status_code, 403)         # alt autor nu o poate citi

    def test_each_author_sees_only_own_stories(self):
        draft_bob = self.call("post", f"/api/users/{self.bob.id}/stories", {"title": "Ciorna lui Bob"}).json()
        self.assertEqual([s["title"] for s in self.call("get", f"/api/users/{self.ana.id}/stories").json()], ["Povestea"])
        self.assertEqual([s["title"] for s in self.call("get", f"/api/users/{self.bob.id}/stories").json()], ["Ciorna lui Bob"])
        self.assertEqual(self.call("get", f"/api/users/{self.ana.id}/stories/{draft_bob['id']}").status_code, 403)   # nici prin id
        self.assertNotIn("Ciorna lui Bob", [s["title"] for s in self.client.get("/api/stories").json()["items"]])            # ciorna nu e publică

    def test_app_shell_has_menu_and_old_url_redirects(self):
        main = self.client.get("/")
        self.assertContains(main, "vue.global.prod.js")
        self.assertContains(main, 'id="app"')
        self.assertRedirects(self.client.get("/povestile-mele/"), "/#/povestile-mele", fetch_redirect_response=False)
        self.assertEqual(self.client.get("/api/stories").json()["items"][0]["author_id"], self.ana.id)   # pentru marcajul „povestea ta”


class AuthTests(ServiceTestBase):
    """Token de acces, login, roluri și protejarea API-ului și a panoului de administrare."""

    def setUp(self):
        super().setUp()
        from django.contrib.auth.hashers import make_password
        self.ana.password_hash = make_password("parola123")
        self.ana.save()

    def login(self, username="ana", password="parola123"):
        return self.anon.post("/api/login", json.dumps({"username": username, "password": password}), content_type="application/json")

    def test_login_returns_token_that_works_and_wrong_password_is_401(self):
        r = self.login()
        self.assertEqual(r.status_code, 200)
        data = r.json()
        self.assertEqual((data["token_type"], data["user"]["username"], data["user"]["role"]), ("Bearer", "ana", "user"))
        me = self.anon.get("/api/me", HTTP_AUTHORIZATION="Bearer " + data["token"])
        self.assertEqual(me.json()["id"], self.ana.id)
        bad = self.login(password="gresita")
        self.assertEqual((bad.status_code, bad.json()["error"]), (401, "unauthorized"))
        self.assertEqual(self.login(username="nimeni").status_code, 401)

    def test_missing_invalid_expired_and_deleted_tokens_are_401(self):
        url = f"/api/users/{self.ana.id}"
        self.assertEqual(self.anon.get(url).status_code, 401)
        self.assertEqual(self.anon.get(url, HTTP_AUTHORIZATION="Bearer abc.def").status_code, 401)
        token = self.c.auth.issue_token(self.ana)
        self.assertEqual(self.anon.get(url, HTTP_AUTHORIZATION="Bearer " + token + "x").status_code, 401)      # modificat
        with self.settings(TOKEN_SECONDS=-1):
            self.assertEqual(self.anon.get(url, HTTP_AUTHORIZATION="Bearer " + token).status_code, 401)        # expirat
        self.c.users.delete(self.ana.id)
        self.assertEqual(self.anon.get(url, HTTP_AUTHORIZATION="Bearer " + token).status_code, 401)           # cont șters

    def test_user_cannot_use_another_users_routes_but_admin_can_read(self):
        bob_token = "Bearer " + self.c.auth.issue_token(self.bob)
        self.assertEqual(self.anon.get(f"/api/users/{self.ana.id}", HTTP_AUTHORIZATION=bob_token).status_code, 403)
        self.assertEqual(self.anon.post(f"/api/users/{self.ana.id}/upgrade/{self.cheap.id}", "{}", content_type="application/json",
                                        HTTP_AUTHORIZATION=bob_token).status_code, 403)
        self.assertEqual(self.anon.get(f"/api/users/{self.ana.id}", HTTP_AUTHORIZATION=self.bearer(self.admin)).status_code, 200)
        self.assertEqual(self.anon.post(f"/api/users/{self.ana.id}/cancel", "{}", content_type="application/json",
                                        HTTP_AUTHORIZATION=self.bearer(self.admin)).status_code, 403)      # administratorul nu acționează în numele altora

    def test_admin_only_endpoints(self):
        plan = {"name": "X", "billing_interval": "month", "currency": "RON", "price": "5", "tokens_per_period": 1, "is_active": True}
        for token, expected in [(None, 401), (self.bearer(self.ana), 403), (self.bearer(self.admin), 201)]:
            extra = {"HTTP_AUTHORIZATION": token} if token else {}
            r = self.anon.post("/api/plans", json.dumps(plan), content_type="application/json", **extra)
            self.assertEqual(r.status_code, expected)
        self.assertEqual(self.anon.get("/api/users", HTTP_AUTHORIZATION=self.bearer(self.ana)).status_code, 403)
        self.assertEqual(self.anon.get("/api/users", HTTP_AUTHORIZATION=self.bearer(self.admin)).status_code, 200)

    def test_catalog_and_plans_are_public(self):
        self.assertEqual(self.anon.get("/api/plans").status_code, 200)
        self.assertEqual(self.anon.get("/api/stories").status_code, 200)
        self.assertEqual(self.anon.get("/api/stories/povestea").status_code, 200)

    def test_admin_panel_requires_admin_session(self):
        r = self.anon.get("/admin-panel/utilizatori/")
        self.assertEqual(r.status_code, 302)
        self.assertTrue(r["Location"].startswith("/login/"))
        user_client = Client()
        self.assertEqual(user_client.post("/login/", {"username": "ana", "password": "parola123"}).status_code, 302)
        self.assertEqual(user_client.get("/admin-panel/").status_code, 403)         # utilizator obișnuit
        self.assertEqual(user_client.get("/").status_code, 200)                       # dar pagina utilizatorului merge
        self.assertEqual(self.client.get("/admin-panel/").status_code, 200)          # administrator

    def test_login_page_creates_session_and_logout_closes_it(self):
        self.assertEqual(self.anon.get("/").status_code, 302)
        self.assertContains(self.anon.get("/login/"), "Autentificare")
        c = Client()
        bad = c.post("/login/", {"username": "ana", "password": "gresit"})
        self.assertContains(bad, "Utilizator sau parolă greșite")
        r = c.post("/login/", {"username": "ana", "password": "parola123", "next": "/"})
        self.assertEqual((r.status_code, r["Location"]), (302, "/"))
        self.assertEqual(c.get("/").status_code, 200)
        c.post("/login/", {"username": "ana", "password": "parola123", "next": "http://evil.example/"})   # redirecționare externă respinsă
        self.assertEqual(c.post("/login/", {"username": "ana", "password": "parola123", "next": "http://evil.example/"})["Location"], "/")
        c.post("/logout/")
        self.assertEqual(c.get("/").status_code, 302)

    def test_api_login_is_token_only_without_session(self):
        c = Client()
        r = self.login()
        self.assertEqual(r.status_code, 200)
        self.assertIn("token", r.json())
        self.assertNotIn("sessionid", r.cookies)
        self.assertEqual(c.get("/").status_code, 302)

    def test_demo_switch_only_in_demo_mode(self):
        c = Client()
        r = c.post("/login/demo/", {"user_id": self.admin.id})
        self.assertEqual((r.status_code, r["Location"]), (302, "/admin-panel/"))
        self.assertEqual(c.get("/admin-panel/").status_code, 200)
        r = c.post("/login/demo/", {"user_id": self.ana.id, "next": "/admin-panel/utilizatori/"})
        self.assertEqual(r["Location"], "/")                                          # utilizatorul obișnuit nu ajunge în zona de administrare
        with self.settings(DEMO_MODE=False):
            self.assertEqual(Client().post("/login/demo/", {"user_id": self.admin.id})["Location"], "/login/")
        self.assertEqual(self.anon.post("/api/dev/login-as").status_code, 404)        # rutele vechi din API au dispărut

    def test_banned_user_can_login_but_not_act(self):
        self.c.users.ban(self.ana.id, "Spam repetat")
        self.assertEqual(self.login().status_code, 200)
        r = self.anon.post(f"/api/users/{self.ana.id}/upgrade/{self.cheap.id}", json.dumps({"card_number": GOOD_CARD}),
                           content_type="application/json", HTTP_AUTHORIZATION=self.bearer(self.ana))
        self.assertEqual((r.status_code, r.json()["error"]), (403, "account_banned"))


class EngagementApiTests(ServiceTestBase):
    """Recenzii, favorite, continuă lectura, raportări, pachete de tokenuri, statistici autor, căutare."""

    def send(self, method, url, body=None):
        return getattr(self.client, method)(url, json.dumps(body) if body is not None else "", content_type="application/json")

    def read_first_chapter(self, user):
        self.assertEqual(self.send("post", f"/api/users/{user.id}/chapters/{self.ch1.id}/open").status_code, 200)

    def test_review_rules_and_rating_average(self):
        url = lambda u: f"/api/users/{u.id}/stories/{self.story.id}/review"
        self.assertEqual(self.send("put", url(self.bob), {"rating": 4}).status_code, 422)                 # n-a citit nimic
        self.read_first_chapter(self.bob)
        self.assertEqual(self.send("put", url(self.bob), {"rating": 9}).status_code, 422)
        self.assertEqual(self.send("put", url(self.ana), {"rating": 5}).status_code, 422)                 # propria poveste
        r = self.send("put", url(self.bob), {"rating": 4, "comment": "Frumoasă"})
        self.assertEqual((r.status_code, r.json()["rating"]), (200, 4))
        self.story.refresh_from_db()
        self.assertEqual(float(self.story.rating_avg), 4.0)
        self.send("put", url(self.bob), {"rating": 2})                                                    # modificare, nu duplicat
        self.assertEqual(len(self.client.get(f"/api/stories/{self.story.id}/reviews").json()), 1)
        self.story.refresh_from_db()
        self.assertEqual(float(self.story.rating_avg), 2.0)
        self.assertTrue(any("recenzie" in n.message for n in self.c.notification_accessor.get_by_user(self.ana.id)))   # autorul e notificat
        self.assertEqual(self.send("delete", url(self.bob)).status_code, 200)
        self.story.refresh_from_db()
        self.assertEqual(float(self.story.rating_avg), 0.0)

    def test_favorites_and_continue_reading(self):
        base = f"/api/users/{self.bob.id}"
        self.assertEqual(self.send("put", f"{base}/favorites/{self.story.id}").json(), {"story_id": self.story.id, "favorite": True})
        fav = self.client.get(f"{base}/favorites").json()
        self.assertEqual((fav["ids"], fav["stories"][0]["title"]), ([self.story.id], "Povestea"))
        self.read_first_chapter(self.bob)
        cont = self.client.get(f"{base}/continue").json()
        self.assertEqual((cont[0]["story"]["title"], cont[0]["chapter"]["number"]), ("Povestea", 1))
        self.c.stories.block(self.story.id, "Motiv blocare")                                              # povestea blocată dispare
        self.assertEqual(self.client.get(f"{base}/favorites").json()["stories"], [])
        self.assertEqual(self.client.get(f"{base}/continue").json(), [])
        self.assertEqual(self.send("delete", f"{base}/favorites/{self.story.id}").status_code, 403)

    def test_report_rules(self):
        url = lambda u: f"/api/users/{u.id}/stories/{self.story.id}/report"
        self.assertEqual(self.send("post", url(self.bob), {"reason": "scurt"}).status_code, 422)
        self.assertEqual(self.send("post", url(self.ana), {"reason": "Raportez propria poveste"}).status_code, 422)
        r = self.send("post", url(self.bob), {"reason": "Conținut jignitor la capitolul 2"})
        self.assertEqual((r.status_code, r.json()["status"]), (201, "open"))
        self.assertEqual(self.send("post", url(self.bob), {"reason": "Conținut jignitor la capitolul 2"}).status_code, 422)   # duplicat
        self.assertEqual(len(self.client.get(f"/api/users/{self.bob.id}/reports").json()), 1)

    def test_token_packs_purchase(self):
        from librarie_modele.models import Payments, TokenPacks
        pack = TokenPacks.objects.create(name="Mic", tokens=10, price_minor=900)
        self.assertEqual(self.client.get("/api/token-packs").json()[0]["tokens"], 10)
        r = self.send("post", f"/api/users/{self.bob.id}/token-packs/{pack.id}/buy", {"card_number": GOOD_CARD})
        self.assertEqual((r.status_code, r.json()["balance"]), (201, 10))
        self.assertEqual(self.balance(self.bob), 10)
        self.assertEqual(Payments.objects.get(user=self.bob).description, "Pachet Mic")
        bad = self.send("post", f"/api/users/{self.bob.id}/token-packs/{pack.id}/buy", {"card_number": "4242 4242 4242 0002"})
        self.assertEqual((bad.status_code, bad.json()["error"]), (402, "payment_failed"))
        self.assertEqual(self.balance(self.bob), 10)                                                       # eșecul nu dă tokenuri
        self.c.users.ban(self.bob.id, "Spam repetat")
        self.assertEqual(self.send("post", f"/api/users/{self.bob.id}/token-packs/{pack.id}/buy", {"card_number": GOOD_CARD}).status_code, 403)

    def test_author_stats_count_readers_and_tokens(self):
        self.c.wallet_accessor.change(self.bob.id, 5, "adjustment", "test")
        self.read_first_chapter(self.bob)                                                                  # gratuit (cost 0)
        self.assertEqual(self.send("post", f"/api/users/{self.bob.id}/chapters/{self.ch2.id}/open").status_code, 200)   # costă 2
        self.send("put", f"/api/users/{self.bob.id}/favorites/{self.story.id}")
        stats = self.client.get(f"/api/users/{self.ana.id}/author-stats").json()
        row = stats["stories"][0]
        self.assertEqual((row["readers"], row["unlocks"], row["tokens_earned"], row["favorites"], row["chapters"]), (1, 2, 2, 1, 2))
        self.assertEqual(stats["totals"]["tokens_earned"], 2)
        self.assertEqual(self.client.get(f"/api/users/{self.bob.id}/author-stats").json()["stories"], [])   # fiecare vede doar ale lui

    def test_catalog_search_filter_sort_and_pagination(self):
        for i in range(7):
            Stories.objects.create(author=self.bob, title=f"Poveste {i}", slug=f"poveste-{i}", status="published", language="en" if i % 2 else "ro",
                                   rating_avg=i)
        first = self.client.get("/api/stories?page_size=3").json()
        self.assertEqual((first["total"], first["pages"], len(first["items"])), (8, 3, 3))
        last = self.client.get("/api/stories?page_size=3&page=99").json()                                  # pagina se limitează la ultima
        self.assertEqual((last["page"], len(last["items"])), (3, 2))
        self.assertTrue(all(i["language"] == "en" for i in self.client.get("/api/stories?language=en").json()["items"]))
        top = self.client.get("/api/stories?sort=rating").json()["items"][0]
        self.assertEqual(top["title"], "Poveste 6")
        self.assertEqual(self.client.get("/api/stories?sort=title&q=poveste").json()["items"][0]["title"], "Poveste 0")


class ModerationTests(ServiceTestBase):

    def setUp(self):
        super().setUp()
        self.report = self.c.engagement.report(self.bob.id, self.story.id, "Conținut jignitor în capitolul 2")

    def resolve(self, action, note="", report_id=None, client=None):
        return (client or self.client).post(f"/api/admin/reports/{report_id or self.report['id']}/resolve",
                                            json.dumps({"action": action, "note": note}), content_type="application/json")

    def test_only_admin_sees_queue(self):
        self.assertEqual(self.anon.get("/api/admin/reports").status_code, 401)
        self.assertEqual(self.anon.get("/api/admin/reports", HTTP_AUTHORIZATION=self.bearer(self.bob)).status_code, 403)
        r = self.client.get("/api/admin/reports?status=open").json()
        self.assertEqual((len(r), r[0]["author"], r[0]["reporter"]), (1, "Ana Pop", "Bob"))

    def test_block_story_resolves_all_open_reports_and_notifies_reporters(self):
        cora = Users.objects.create(username="cora", email="c@x.ro", password_hash="x")
        self.c.engagement.report(cora.id, self.story.id, "Povestea încalcă regulile comunității")
        self.assertEqual(self.resolve("block_story", "").status_code, 422)                               # motivul e obligatoriu
        r = self.resolve("block_story", "Conținut jignitor")
        self.assertEqual((r.status_code, len(r.json())), (200, 2))
        self.story.refresh_from_db()
        self.assertEqual((self.story.is_blocked, self.story.block_reason), (True, "Conținut jignitor"))
        self.assertEqual(self.c.moderation.count_open(), 0)
        self.assertTrue(any("blocată" in n.message for n in self.c.notification_accessor.get_by_user(self.bob.id)))   # cititorul e anunțat
        self.assertEqual(self.resolve("dismiss").status_code, 422)                                       # deja soluționată

    def test_dismiss_and_ban_author(self):
        self.assertEqual(self.resolve("dismiss", "Nu încalcă regulile").json()[0]["status"], "dismissed")
        self.story.refresh_from_db()
        self.assertFalse(self.story.is_blocked)
        second = self.c.engagement.report(self.bob.id, self.story.id, "Autorul postează spam în povești")
        self.assertEqual(self.resolve("ban_author", "Spam repetat", report_id=second["id"]).status_code, 200)
        self.ana.refresh_from_db()
        self.assertEqual((self.ana.status, self.ana.ban_reason), ("suspended", "Spam repetat"))

    def test_admin_page_lists_and_resolves(self):
        page = self.client.get("/admin-panel/raportari/")
        self.assertContains(page, "Conținut jignitor în capitolul 2")
        self.assertContains(page, "Blochează povestea")
        r = self.client.post(f"/admin-panel/raportari/{self.report['id']}/resolve/", {"action": "block_story", "note": "Conținut jignitor"}, follow=True)
        self.assertContains(r, "soluționată")
        self.assertContains(self.client.get("/admin-panel/raportari/?status=resolved"), "Conținut jignitor")
        self.assertContains(self.client.get("/admin-panel/"), "Raportări deschise")



class DeploymentTests(ServiceTestBase):
    """Cele două aplicații (MVC și WebAPI) din același cod: moduri de rutare și CORS."""

    def test_api_mode_exposes_only_api_and_mvc_mode_only_pages(self):
        with self.settings(ROOT_URLCONF="config.urls_api"):
            self.assertEqual(self.anon.get("/api/plans").status_code, 200)
            self.assertEqual(self.anon.get("/subscriptions/").status_code, 404)
            self.assertEqual(self.anon.get("/login/").status_code, 404)
        with self.settings(ROOT_URLCONF="config.urls_mvc"):
            self.assertEqual(self.anon.get("/subscriptions/").status_code, 200)
            self.assertEqual(self.anon.get("/api/plans").status_code, 404)
            self.assertEqual(self.anon.get("/login/").status_code, 200)

    def test_cors_allows_only_configured_origins(self):
        origin = "http://proiect-mvc-demo.com"
        pre = self.anon.options("/api/plans", HTTP_ORIGIN=origin, HTTP_ACCESS_CONTROL_REQUEST_METHOD="POST")
        self.assertEqual(pre.status_code, 204)
        self.assertEqual(pre["Access-Control-Allow-Origin"], origin)
        self.assertIn("Authorization", pre["Access-Control-Allow-Headers"])
        r = self.anon.get("/api/plans", HTTP_ORIGIN=origin)
        self.assertEqual(r["Access-Control-Allow-Origin"], origin)
        self.assertNotIn("Access-Control-Allow-Origin", self.anon.get("/api/plans", HTTP_ORIGIN="http://altsite.example"))
        self.assertNotIn("Access-Control-Allow-Origin", self.anon.get("/subscriptions/", HTTP_ORIGIN=origin))


class PlanDeleteTests(ServiceTestBase):

    def test_delete_is_logical_and_admin_only(self):
        url = f"/api/plans/{self.cheap.id}"
        self.assertEqual(self.anon.delete(url).status_code, 401)
        self.assertEqual(self.anon.delete(url, HTTP_AUTHORIZATION=self.bearer(self.ana)).status_code, 403)
        r = self.anon.delete(url, HTTP_AUTHORIZATION=self.bearer(self.admin))
        self.assertEqual((r.status_code, r.json()["is_active"]), (200, False))
        self.assertTrue(SubscriptionPlans.objects.filter(pk=self.cheap.id).exists())                  # rămâne în baza de date
        self.assertNotIn(self.cheap.id, [p["id"] for p in self.anon.get("/api/plans").json()])         # dar nu mai e în lista activă
        self.assertEqual(self.anon.delete("/api/plans/99999", HTTP_AUTHORIZATION=self.bearer(self.admin)).status_code, 404)
        self.assertEqual(self.anon.get("/api/plans?all=1").status_code, 401)                           # lista completă: doar administrator
        all_plans = self.anon.get("/api/plans?all=1", HTTP_AUTHORIZATION=self.bearer(self.admin)).json()
        self.assertIn(self.cheap.id, [p["id"] for p in all_plans])


class ForumApiTests(ServiceTestBase):

    def post(self, user, url, body):
        return self.anon.post(url, json.dumps(body), content_type="application/json", HTTP_AUTHORIZATION=self.bearer(user))

    def new_thread(self, user=None, **extra):
        user = user or self.ana
        body = {"title": "Ce poveste recomandați?", "category": "recenzii", "body": "Caut ceva cu dragoni."} | extra
        return self.post(user, f"/api/users/{user.id}/forum/threads", body)

    def test_reading_is_public_and_writing_needs_token(self):
        self.assertEqual(self.anon.get("/api/forum/threads").status_code, 200)
        r = self.anon.post(f"/api/users/{self.ana.id}/forum/threads", "{}", content_type="application/json")
        self.assertEqual(r.status_code, 401)
        self.assertEqual(self.post(self.bob, f"/api/users/{self.ana.id}/forum/threads", {}).status_code, 403)

    def test_create_thread_reply_and_list(self):
        r = self.new_thread()
        self.assertEqual(r.status_code, 201)
        tid = r.json()["id"]
        self.assertEqual(len(r.json()["posts"]), 1)
        rr = self.post(self.bob, f"/api/users/{self.bob.id}/forum/threads/{tid}/posts", {"body": "Încearcă „Povestea”."})
        self.assertEqual((rr.status_code, rr.json()["author_id"]), (201, self.bob.id))
        listing = self.anon.get("/api/forum/threads?category=recenzii").json()
        self.assertEqual([(t["id"], t["replies"]) for t in listing["threads"]], [(tid, 2)])
        self.assertEqual(self.anon.get("/api/forum/threads?category=ajutor").json()["threads"], [])
        self.assertEqual(len(self.anon.get(f"/api/forum/threads/{tid}").json()["posts"]), 2)

    def test_validation(self):
        self.assertEqual(self.new_thread(title="ab").status_code, 422)
        self.assertEqual(self.new_thread(category="inexistent").status_code, 422)
        self.assertEqual(self.new_thread(body="   ").status_code, 422)
        self.assertEqual(self.new_thread(story_id=999999).status_code, 422)
        self.assertEqual(self.new_thread(story_id=self.story.id).json()["story"]["slug"], self.story.slug)

    def test_banned_user_cannot_post_and_sees_reason(self):
        tid = self.new_thread().json()["id"]
        self.c.users.ban(self.bob.id, "Limbaj jignitor")
        r = self.post(self.bob, f"/api/users/{self.bob.id}/forum/threads/{tid}/posts", {"body": "salut"})
        self.assertEqual((r.status_code, r.json()["error"], r.json()["reason"]), (403, "account_banned", "Limbaj jignitor"))

    def test_delete_post_is_logical_by_author_or_admin(self):
        tid = self.new_thread().json()["id"]
        pid = self.post(self.bob, f"/api/users/{self.bob.id}/forum/threads/{tid}/posts", {"body": "mesaj"}).json()["id"]
        self.assertEqual(self.anon.delete(f"/api/forum/posts/{pid}", HTTP_AUTHORIZATION=self.bearer(self.ana)).status_code, 403)
        self.assertEqual(self.anon.delete(f"/api/forum/posts/{pid}", HTTP_AUTHORIZATION=self.bearer(self.bob)).status_code, 200)
        self.assertEqual(ForumPosts.objects.get(pk=pid).is_deleted, True)                              # rămâne în baza de date
        self.assertEqual(len(self.anon.get(f"/api/forum/threads/{tid}").json()["posts"]), 1)
        self.assertEqual(self.anon.delete(f"/api/forum/threads/{tid}", HTTP_AUTHORIZATION=self.bearer(self.bob)).status_code, 403)
        self.assertEqual(self.anon.delete(f"/api/forum/threads/{tid}", HTTP_AUTHORIZATION=self.bearer(self.admin)).status_code, 200)
        self.assertEqual(self.anon.get(f"/api/forum/threads/{tid}").status_code, 404)



class DeleteTests(ServiceTestBase):
    """Laborator 9: ștergere fizică (Hard Delete) pentru entități fără istoric, ștergere logică (Soft Delete) pentru cele cu istoric."""

    def call(self, method, url, body=None):
        return getattr(self.client, method)(url, data=json.dumps(body) if body is not None else "", content_type="application/json")

    # ---------- Exercițiul 1: ștergere fizică ----------
    def test_hard_delete_favorite_and_review_remove_the_rows(self):
        self.call("put", f"/api/users/{self.bob.id}/favorites/{self.story.id}")
        self.assertEqual(Favorites.objects.filter(user=self.bob).count(), 1)
        self.call("delete", f"/api/users/{self.bob.id}/favorites/{self.story.id}")
        self.assertEqual(Favorites.objects.filter(user=self.bob).count(), 0)                 # rândul a dispărut din baza de date
        review = Reviews.objects.create(user=self.bob, story=self.story, rating=4)
        self.call("delete", f"/api/users/{self.bob.id}/stories/{self.story.id}/review")
        self.assertFalse(Reviews.objects.filter(pk=review.id).exists())

    def test_chapter_without_history_is_deleted_physically(self):
        url = f"/api/users/{self.ana.id}/stories/{self.story.id}/chapters"
        new = self.call("post", url, {"number": 3, "title": "Nou", "content": "Text", "choices": [{"text": "Mergi", "next": 1}]}).json()
        r = self.call("delete", f"{url}/{new['id']}")
        self.assertEqual((r.status_code, r.json()["mode"]), (200, "hard"))
        self.assertFalse(Chapters.objects.filter(pk=new["id"]).exists())                     # nici capitolul, nici alegerile lui
        self.assertFalse(Choices.objects.filter(chapter_id=new["id"]).exists())

    # ---------- Exercițiul 2: ștergere logică ----------
    def test_chapter_with_unlock_is_soft_deleted_and_history_is_kept(self):
        self.c.wallet_accessor.unlock(self.bob.id, self.ch2.id, 2)                                   # Bob a plătit pentru capitolul 2
        r = self.call("delete", f"/api/users/{self.ana.id}/stories/{self.story.id}/chapters/{self.ch2.id}")
        self.assertEqual((r.status_code, r.json()["mode"]), (200, "soft"))
        self.ch2.refresh_from_db()
        self.assertTrue(self.ch2.is_deleted)                                                   # rândul există, doar marcat
        self.assertEqual(ChapterUnlocks.objects.filter(chapter=self.ch2).count(), 1)           # dovada plății a rămas
        # Get / GetAll omit capitolul
        self.assertEqual([c["number"] for c in self.anon.get(f"/api/stories/{self.story.slug}").json()["chapters"]], [1])
        self.assertEqual(self.anon.post(f"/api/users/{self.bob.id}/chapters/{self.ch2.id}/open", HTTP_AUTHORIZATION=self.bearer(self.bob)).status_code, 404)
        self.assertEqual(self.client.get(f"/api/users/{self.ana.id}/author-stats").json()["stories"][0]["chapters"], 1)
        # numărul eliberat poate fi refolosit
        again = self.call("post", f"/api/users/{self.ana.id}/stories/{self.story.id}/chapters", {"number": 2, "title": "Doi nou", "content": "T"})
        self.assertEqual(again.status_code, 201)

    def test_chapter_with_reading_progress_is_soft_deleted_and_leaves_continue_list(self):
        ReadingProgress.objects.create(user=self.bob, story=self.story, chapter=self.ch1)
        self.assertEqual(len(self.client.get(f"/api/users/{self.bob.id}/continue").json()), 1)
        self.call("delete", f"/api/users/{self.ana.id}/stories/{self.story.id}/chapters/{self.ch1.id}")
        self.assertTrue(Chapters.objects.get(pk=self.ch1.id).is_deleted)
        self.assertEqual(self.client.get(f"/api/users/{self.bob.id}/continue").json(), [])

    def test_story_user_and_plan_are_never_physically_deleted(self):
        self.assertEqual(self.call("delete", f"/api/users/{self.ana.id}/stories/{self.story.id}").status_code, 200)
        self.assertTrue(Stories.all_objects.get(pk=self.story.id).is_deleted)                  # povestea rămâne, marcată
        self.assertEqual(self.anon.get("/api/stories").json()["items"], [])
        self.c.users.delete(self.bob.id)
        self.assertEqual(Users.objects.get(pk=self.bob.id).status, "deleted")
        self.assertNotIn(self.bob.id, [u.id for u in self.c.user_accessor.get_all_users()])
        self.anon.delete(f"/api/plans/{self.cheap.id}", HTTP_AUTHORIZATION=self.bearer(self.admin))
        self.assertFalse(SubscriptionPlans.objects.get(pk=self.cheap.id).is_active)

    def test_payment_evidence_is_protected_by_the_database(self):
        from django.db.models import ProtectedError
        self.c.users.get(self.bob.id)
        Payments.objects.create(user=self.bob, amount_minor=1000, currency="RON", status="succeeded", card_last4="4242")
        with self.assertRaises(ProtectedError):
            Users.objects.filter(pk=self.bob.id).delete()                                      # un utilizator cu plăți nu poate fi șters fizic



class DiModuleTests(TestCase):
    """Laborator 10: modulul de injectare a dependențelor – înregistrare, rezolvare automată și durate de viață."""

    class Repo:
        pass

    def build(self, lifetime):
        class Repo:
            pass

        class Service:
            def __init__(self, repo: Repo):
                self.repo = repo

        class Consumer:
            def __init__(self, service: Service, again: Service):
                self.service, self.again = service, again
        b = ContainerBuilder()
        b.register_type(Repo, lifetime=Lifetime.SINGLETON).register_type(Service, lifetime=lifetime).register_type(Consumer, lifetime=Lifetime.SCOPED)
        return b.build(), Repo, Service, Consumer

    def test_dependencies_are_injected_through_the_constructor(self):
        provider, Repo, Service, Consumer = self.build(Lifetime.SCOPED)
        consumer = provider.create_scope().resolve(Consumer)
        self.assertIsInstance(consumer.service.repo, Repo)

    def test_singleton_is_shared_by_everyone(self):
        provider, _, Service, _ = self.build(Lifetime.SINGLETON)
        a, b = provider.create_scope().resolve(Service), provider.create_scope().resolve(Service)
        self.assertIs(a, b)
        self.assertEqual(provider.created["Service"], 1)

    def test_scoped_is_shared_inside_a_request_only(self):
        provider, _, Service, Consumer = self.build(Lifetime.SCOPED)
        scope = provider.create_scope()
        consumer = scope.resolve(Consumer)
        self.assertIs(consumer.service, consumer.again)                               # aceeași cerere: aceeași instanță
        self.assertIs(scope.resolve(Service), consumer.service)
        self.assertIsNot(provider.create_scope().resolve(Service), consumer.service)  # altă cerere: altă instanță

    def test_transient_is_new_every_time(self):
        provider, _, Service, Consumer = self.build(Lifetime.TRANSIENT)
        scope = provider.create_scope()
        consumer = scope.resolve(Consumer)
        self.assertIsNot(consumer.service, consumer.again)                            # chiar și în aceeași cerere
        self.assertIsNot(scope.resolve(Service), scope.resolve(Service))

    def test_interface_resolves_to_the_registered_implementation(self):
        provider = Container().provider
        scope = provider.create_scope()
        self.assertEqual(type(scope.resolve(IUserService)).__name__, "UserService")
        self.assertEqual(type(scope.resolve(IPaymentGateway)).__name__, "FakePaymentGateway")

    def test_safety_rules(self):
        class Scoped:
            pass

        class Single:
            def __init__(self, dep: Scoped):
                self.dep = dep
        b = ContainerBuilder().register_type(Scoped, lifetime=Lifetime.SCOPED).register_type(Single, lifetime=Lifetime.SINGLETON)
        provider = b.build()
        with self.assertRaisesMessage(DependencyError, "captive dependency"):
            provider.create_scope().resolve(Single)
        with self.assertRaisesMessage(DependencyError, "doar în interiorul unei cereri"):
            provider.resolve(Scoped)
        with self.assertRaisesMessage(DependencyError, "nu este înregistrat"):
            provider.create_scope().resolve(IForumService)
        with self.assertRaises(DependencyError):
            Lifetime.parse("forever")

    def test_circular_dependency_is_detected(self):
        class A:
            def __init__(self, b: "B"):
                pass

        class B:
            def __init__(self, a: A):
                pass
        A.__init__.__annotations__["b"] = B
        provider = ContainerBuilder().register_type(A).register_type(B).build()
        with self.assertRaisesMessage(DependencyError, "circulară"):
            provider.create_scope().resolve(A)

    def test_scoped_instances_are_disposed_at_the_end_of_the_request(self):
        class Resource:
            closed = False

            def dispose(self):
                Resource.closed = True
        provider = ContainerBuilder().register_type(Resource, lifetime=Lifetime.SCOPED).build()
        scope = provider.create_scope()
        scope.resolve(Resource)
        scope.dispose()
        self.assertTrue(Resource.closed)

    def test_fake_gateway_replaces_the_real_one_by_registration(self):
        class Fake:
            def charge(self, *a):
                return "fake"
        self.assertIsInstance(Container(gateway=Fake()).gateway, Fake)


class LifetimeDemoEndpointTests(TestCase):
    """Exercițiul 3: aceeași aplicație, trei durate de viață, comutate doar din configurare (DI_LIFETIME)."""

    def setUp(self):
        reset_provider()
        self.addCleanup(reset_provider)

    def call(self, lifetime):
        with self.settings(DI_LIFETIME=lifetime):
            reset_provider()
            return [Client().get("/api/di/demo").json() for _ in range(2)]

    def test_singleton_same_instance_across_requests(self):
        first, second = self.call("singleton")
        self.assertEqual(first["first_resolve_serial"], second["first_resolve_serial"])
        self.assertTrue(first["same_instance_in_request"] and first["controller_got_same_instance"])
        self.assertEqual(second["forum_service_created_total"], 1)                    # construit o singură dată

    def test_scoped_same_inside_request_new_for_each_request(self):
        first, second = self.call("scoped")
        self.assertTrue(first["same_instance_in_request"] and first["controller_got_same_instance"])
        self.assertNotEqual(first["first_resolve_serial"], second["first_resolve_serial"])
        self.assertEqual(second["forum_service_created_total"], 2)                    # câte una pe cerere

    def test_transient_new_instance_even_inside_one_request(self):
        first, second = self.call("transient")
        self.assertFalse(first["same_instance_in_request"])
        self.assertFalse(first["controller_got_same_instance"])
        self.assertGreater(second["forum_service_created_total"], 4)

    def test_demo_is_disabled_outside_demo_mode(self):
        with self.settings(DEMO_MODE=False):
            self.assertEqual(Client().get("/api/di/demo").status_code, 404)


# ============================ Laborator 11: cache și jurnal ============================
import logging
import tempfile
import time
from pathlib import Path
from unittest import mock

from servicii.cache import PLANS_ACTIVE, STORIES_CATALOG, MemoryCacheService
from servicii.interfaces import ICache
from servicii.log import TRACE, get_logger, logged


class MemoryCacheTests(TestCase):
    """Exercițiul 1 – MemoryCacheService : ICache (Get / Set / IsSet / Remove / RemoveByPattern / Clear)."""

    def setUp(self):
        self.cache = MemoryCacheService()

    def test_set_get_is_set_remove(self):
        self.assertFalse(self.cache.is_set("a"))
        self.assertIsNone(self.cache.get("a"))
        self.cache.set("a", [1, 2])
        self.assertTrue(self.cache.is_set("a"))
        self.assertEqual(self.cache.get("a"), [1, 2])
        self.cache.remove("a")
        self.assertFalse(self.cache.is_set("a"))

    def test_default_lifetime_is_60_minutes_and_items_expire(self):
        self.cache.set("a", 1)
        self.assertAlmostEqual(self.cache.stats()["keys"]["a"], 60, delta=0.2)
        self.cache.set("b", 2, cache_time=0.001)                         # ~60 ms
        time.sleep(0.15)
        self.assertFalse(self.cache.is_set("b"))
        self.assertIsNone(self.cache.get("b"))

    def test_remove_by_pattern_and_clear(self):
        for key in ("plans:active", "plans:all", "stories:catalog"):
            self.cache.set(key, [key])
        self.assertEqual(self.cache.remove_by_pattern("^plans:"), 2)
        self.assertTrue(self.cache.is_set("stories:catalog"))
        self.cache.clear()
        self.assertEqual(self.cache.stats()["count"], 0)

    def test_caller_cannot_corrupt_the_cached_value(self):
        self.cache.set("a", [{"x": 1}])
        got = self.cache.get("a")
        got[0]["x"] = 99
        got.append("altceva")
        self.assertEqual(self.cache.get("a"), [{"x": 1}])

    def test_get_or_set_calls_loader_only_on_miss(self):
        loader = mock.Mock(return_value=[1])
        self.assertEqual(self.cache.get_or_set("k", loader), [1])
        self.assertEqual(self.cache.get_or_set("k", loader), [1])
        loader.assert_called_once()
        self.assertEqual((self.cache.hits, self.cache.misses), (1, 1))


class ServiceCacheTests(ServiceTestBase):
    """Exercițiul 2 și 3 – serviciile citesc din cache sau din baza de date; cache-ul se resetează la add / update / delete; injectare prin DI."""

    def test_cache_is_registered_in_the_container_as_a_singleton_and_injected_into_services(self):
        cache_a = self.c.provider.create_scope().resolve(ICache)
        cache_b = self.c.provider.create_scope().resolve(ICache)
        self.assertIsInstance(cache_a, MemoryCacheService)
        self.assertIs(cache_a, cache_b)                                             # un singur cache pentru tot procesul
        self.assertIs(self.c.subscriptions.cache, self.c.stories.cache)
        self.assertIs(self.c.engagement.cache, cache_a)

    def test_second_read_comes_from_cache_without_database_queries(self):
        self.assertEqual(len(self.c.subscriptions.list_active_plans()), 2)
        self.assertTrue(self.c.cache.is_set(PLANS_ACTIVE))
        with self.assertNumQueries(0):
            self.c.subscriptions.list_active_plans()
        self.c.stories.list_catalog()
        with self.assertNumQueries(0):
            self.c.stories.list_catalog()
            self.c.stories.search_catalog("", "", "rating", 1, 6)

    def test_plan_add_update_delete_reset_the_plan_cache(self):
        self.c.subscriptions.list_active_plans()
        self.c.subscriptions.list_all_plans()
        self.assertTrue(self.c.cache.is_set(PLANS_ACTIVE))
        plan = self.c.subscriptions.create_plan({"name": "Nou", "billing_interval": "year", "currency": "RON", "price_minor": 500,
                                                 "tokens_per_period": 1, "is_active": True})
        self.assertEqual(self.c.cache.stats()["count"], 0)                          # adăugare: cheile planurilor șterse
        self.assertEqual(len(self.c.subscriptions.list_active_plans()), 3)
        self.c.subscriptions.update_plan(plan.id, {"name": "Nou 2", "billing_interval": "year", "currency": "RON", "price_minor": 500,
                                                   "tokens_per_period": 1, "is_active": True})
        self.assertFalse(self.c.cache.is_set(PLANS_ACTIVE))                         # modificare
        self.assertIn("Nou 2", [p["name"] for p in self.c.subscriptions.list_active_plans()])
        self.c.subscriptions.deactivate_plan(plan.id)
        self.assertFalse(self.c.cache.is_set(PLANS_ACTIVE))                         # ștergere
        self.assertEqual(len(self.c.subscriptions.list_active_plans()), 2)
        with self.assertRaises(NotFoundError):
            self.c.subscriptions.update_plan(99999, {})

    def test_story_create_update_delete_block_reset_the_catalog_cache(self):
        self.assertEqual(len(self.c.stories.list_catalog()), 1)
        data = {"author": self.ana, "title": "Alta", "slug": "alta", "language": "ro", "maturity_rating": "all", "status": "published",
                "default_chapter_cost": 1}
        story = self.c.stories.create(data)
        self.assertFalse(self.c.cache.is_set(STORIES_CATALOG))
        self.assertEqual(len(self.c.stories.list_catalog()), 2)
        self.c.stories.update(story.id, {**data, "title": "Alta (nou)"})
        self.assertFalse(self.c.cache.is_set(STORIES_CATALOG))
        self.assertIn("Alta (nou)", [s["title"] for s in self.c.stories.list_catalog()])
        self.c.stories.delete(story.id)
        self.assertEqual(len(self.c.stories.list_catalog()), 1)
        self.c.stories.restore(story.id)
        self.assertEqual(len(self.c.stories.list_catalog()), 2)
        self.c.stories.block(story.id, "motiv de test")
        self.assertEqual(len(self.c.stories.list_catalog()), 1)
        self.c.stories.unblock(story.id)
        self.assertEqual(len(self.c.stories.list_catalog()), 2)

    def test_author_area_changes_reset_the_catalog_cache(self):
        self.c.stories.list_catalog()
        mine = self.c.stories.create_mine(self.bob.id, {"title": "A lui Bob", "slug": "a-lui-bob", "language": "ro", "maturity_rating": "all",
                                                         "status": "published", "default_chapter_cost": 1})
        self.assertEqual(len(self.c.stories.list_catalog()), 2)
        self.c.stories.update_mine(self.bob.id, mine["id"], {"title": "A lui Bob 2", "slug": "a-lui-bob", "language": "ro",
                                                              "maturity_rating": "all", "status": "published", "default_chapter_cost": 1})
        self.assertIn("A lui Bob 2", [s["title"] for s in self.c.stories.list_catalog()])
        self.c.stories.delete_mine(self.bob.id, mine["id"])
        self.assertEqual(len(self.c.stories.list_catalog()), 1)

    def test_review_changes_the_rating_so_the_catalog_cache_is_reset(self):
        self.c.stories.list_catalog()
        ChapterUnlocks.objects.create(user=self.bob, chapter=self.ch1, tokens_spent=0)
        self.c.engagement.review(self.bob.id, self.story.id, 4, "bună")
        self.assertFalse(self.c.cache.is_set(STORIES_CATALOG))
        self.assertEqual(self.c.stories.list_catalog()[0]["rating"], 4.0)
        self.c.engagement.delete_review(self.bob.id, self.story.id)
        self.assertEqual(self.c.stories.list_catalog()[0]["rating"], 0.0)

    def test_api_changes_are_visible_immediately_and_cache_endpoint_is_admin_only(self):
        reset_provider()
        admin = {"HTTP_AUTHORIZATION": self.bearer(self.admin)}
        self.assertEqual(len(self.anon.get("/api/plans").json()), 2)
        body = {"name": "Prin API", "billing_interval": "month", "currency": "RON", "price": "7.00", "tokens_per_period": 2, "is_active": True}
        r = self.anon.post("/api/plans", json.dumps(body), content_type="application/json", **admin)
        self.assertEqual(r.status_code, 201)
        self.assertEqual(len(self.anon.get("/api/plans").json()), 3)                # lista nouă, nu cea veche din cache
        self.assertEqual(self.anon.get("/api/cache").status_code, 401)
        state = self.anon.get("/api/cache", **admin).json()
        self.assertIn(PLANS_ACTIVE, state["keys"])
        self.assertGreaterEqual(state["hits"] + state["misses"], 2)
        self.assertEqual(self.anon.post("/api/cache/clear", **admin).json(), {"cleared": True})
        self.assertEqual(self.anon.get("/api/cache", **admin).json()["count"], 0)


class LoggingTests(ServiceTestBase):
    """Exercițiul 4 – jurnal: un logger pentru fiecare clasă, operațiile principale și erorile din try/except."""

    def test_every_service_has_its_own_class_logger(self):
        self.assertEqual(self.c.stories.logger.name, "storyforge.StoryService")
        self.assertEqual(self.c.subscriptions.logger.name, "storyforge.SubscriptionService")
        self.assertEqual(get_logger("MemoryCacheService").name, "storyforge.MemoryCacheService")
        names = {type(s).__name__ for s in (self.c.users, self.c.auth, self.c.stories, self.c.subscriptions, self.c.reading, self.c.engagement,
                                            self.c.token_packs, self.c.forum, self.c.moderation)}
        self.assertEqual(len(names), 9)

    def test_main_operations_on_entities_are_logged(self):
        with self.assertLogs("storyforge.SubscriptionService", level="INFO") as plans, self.assertLogs("storyforge.StoryService", level="INFO") as stories:
            plan = self.c.subscriptions.create_plan({"name": "Jurnal", "billing_interval": "month", "currency": "RON", "price_minor": 100,
                                                     "tokens_per_period": 1, "is_active": True})
            self.c.subscriptions.deactivate_plan(plan.id)
            self.c.stories.block(self.story.id, "motiv")
        self.assertTrue(any("Plan creat" in line and "Jurnal" in line for line in plans.output))
        self.assertTrue(any("Plan dezactivat" in line for line in plans.output))
        self.assertTrue(any("Poveste blocată" in line and "motiv" in line for line in stories.output))

    def test_business_errors_are_logged_as_warning_and_reraised(self):
        with self.assertLogs("storyforge.StoryService", level="WARNING") as captured:
            with self.assertRaises(NotFoundError):
                self.c.stories.get(99999)
        self.assertEqual(captured.records[0].levelname, "WARNING")
        self.assertIn("get:", captured.output[0])

    def test_unexpected_errors_are_logged_as_error_with_stack_trace_and_reraised(self):
        with mock.patch.object(self.c.stories.stories, "get_by_id", side_effect=RuntimeError("baza a căzut")):
            with self.assertLogs("storyforge.StoryService", level="ERROR") as captured:
                with self.assertRaises(RuntimeError):
                    self.c.stories.get(self.story.id)
        self.assertEqual(captured.records[0].levelname, "ERROR")
        self.assertIsNotNone(captured.records[0].exc_info)

    def test_trace_level_records_entry_and_exit(self):
        with self.assertLogs("storyforge.StoryService", level=TRACE) as captured:
            self.c.stories.list_catalog()
        self.assertEqual([r.levelname for r in captured.records[:1]], ["TRACE"])
        self.assertTrue(any("ieșire" in line for line in captured.output))

    def test_cache_hits_and_misses_are_logged_at_debug(self):
        with self.assertLogs("storyforge.MemoryCacheService", level="DEBUG") as captured:
            self.c.subscriptions.list_active_plans()
            self.c.subscriptions.list_active_plans()
        text = "\n".join(captured.output)
        self.assertIn("MISS plans:active", text)
        self.assertIn("SET plans:active", text)
        self.assertIn("HIT plans:active", text)

    def test_logged_decorator_skips_private_and_static_methods(self):
        @logged
        class Demo:
            def _private(self):
                return "p"

            @staticmethod
            def util():
                return "u"

            def public(self):
                return "v"
        self.assertEqual((Demo()._private(), Demo.util(), Demo().public()), ("p", "u", "v"))
        self.assertTrue(hasattr(Demo.public, "__wrapped__"))
        self.assertFalse(hasattr(Demo._private, "__wrapped__"))


class LogFileConfigTests(TestCase):
    """Configurația din settings.py = NLog.config: fișier cu arhivare zilnică, nivel minim Trace."""

    def test_file_targets_rotate_daily_and_keep_the_archive(self):
        from django.conf import settings
        file_cfg = settings.LOGGING["handlers"]["file"]
        self.assertEqual((file_cfg["class"], file_cfg["when"]), ("logging.handlers.TimedRotatingFileHandler", "midnight"))
        self.assertGreaterEqual(file_cfg["backupCount"], 7)
        self.assertEqual(settings.LOGGING["handlers"]["errors"]["level"], "WARNING")
        self.assertEqual(settings.LOGGING["loggers"]["storyforge"]["level"], "TRACE")
        self.assertEqual(logging.getLevelName(TRACE), "TRACE")

    def test_messages_reach_the_log_file_and_old_files_are_archived_with_the_date(self):
        from logging.handlers import TimedRotatingFileHandler
        with tempfile.TemporaryDirectory() as tmp:
            handler = TimedRotatingFileHandler(Path(tmp) / "t.log", when="midnight", backupCount=3, encoding="utf-8")
            handler.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))
            log = get_logger("TestClass")
            log.addHandler(handler)
            old_level = log.level
            log.setLevel(TRACE)
            try:
                log.log(TRACE, "mesaj trace")
                log.error("mesaj eroare")
                handler.doRollover()                                                # simulează trecerea la ziua următoare
                log.info("mesaj nou")
            finally:
                log.removeHandler(handler)
                log.setLevel(old_level)
                handler.close()
            files = sorted(p.name for p in Path(tmp).iterdir())
            self.assertEqual(len(files), 2)                                         # t.log + arhiva cu data în nume
            self.assertIn("mesaj nou", (Path(tmp) / "t.log").read_text(encoding="utf-8"))
            archive = next(p for p in Path(tmp).iterdir() if p.name != "t.log").read_text(encoding="utf-8")
            self.assertIn("TRACE storyforge.TestClass: mesaj trace", archive)
            self.assertIn("ERROR storyforge.TestClass: mesaj eroare", archive)


# ============================ Laborator 12: code review al controllerelor (referința [1]) ============================
import ast
import inspect

from servicii import interfaces as _interfaces
from web_mvc.admin_area.chapters import AdminChaptersController
from web_mvc.admin_area.overview import AdminOverviewController
from web_mvc.admin_area.stories import AdminStoriesController
from web_mvc.admin_area.users import AdminUsersController
from web_mvc.api.account import AccountApiController
from web_mvc.api.admin import AdminApiController
from web_mvc.api.auth import AuthApiController
from web_mvc.api.author import AuthorApiController
from web_mvc.api.demo import DemoApiController
from web_mvc.api.forum import ForumApiController
from web_mvc.api.reader import ReaderApiController
from web_mvc.api.shop import ShopApiController

REVIEWED_CONTROLLERS = (AuthApiController, ShopApiController, AccountApiController, ReaderApiController, AuthorApiController,
                        ForumApiController, AdminApiController, DemoApiController,
                        AdminOverviewController, AdminUsersController, AdminStoriesController, AdminChaptersController)
CONTROLLER_FILES = sorted(p for p in (Path(__file__).parent / "api").glob("*.py") if p.name not in ("__init__.py", "base.py")) + \
    sorted(p for p in (Path(__file__).parent / "admin_area").glob("*.py") if p.name not in ("__init__.py", "common.py"))


class ControllerReviewRulesTests(TestCase):
    """Regulile din „10 things to avoid in controllers”, verificate automat pe codul controllerelor."""

    def test_1_2_no_data_access_or_business_logic_in_controllers(self):          # accesori / ORM în controller
        for path in CONTROLLER_FILES:
            source = path.read_text(encoding="utf-8")
            self.assertNotIn("nivel_acces_date", source, path.name)
            self.assertNotIn("librarie_modele", source, path.name)
            self.assertNotIn(".objects.", source, path.name)

    def test_4_no_try_except_in_controller_actions(self):                         # erorile se tratează în middleware-ul global
        for path in CONTROLLER_FILES:
            tree = ast.parse(path.read_text(encoding="utf-8"))
            self.assertEqual([n for n in ast.walk(tree) if isinstance(n, ast.Try)], [], path.name)

    def test_9_each_controller_has_a_single_responsibility(self):                 # nu mai există un controller „de tot”
        for controller in REVIEWED_CONTROLLERS:
            actions = [n for n, f in vars(controller).items() if inspect.isfunction(f) and not n.startswith("_")]
            self.assertLessEqual(len(actions), 12, f"{controller.__name__}: {len(actions)} acțiuni")

    def test_10_controllers_depend_on_interfaces_only_through_the_constructor(self):
        for controller in REVIEWED_CONTROLLERS:
            hints = {k: v for k, v in inspect.signature(controller.__init__).parameters.items() if k != "self"}
            self.assertTrue(hints, controller.__name__)
            for name, param in hints.items():
                self.assertTrue(inspect.isclass(param.annotation) and param.annotation.__module__ == _interfaces.__name__,
                                f"{controller.__name__}.{name}: {param.annotation}")                       # doar interfețe, nu clase concrete

    def test_8_state_changes_never_use_get(self):                                 # verbele HTTP: GET doar pentru citire
        for url in ("/api/users/1/cancel", "/api/users/1/notifications/read", "/api/cache/clear", "/api/users/1/upgrade/1"):
            self.assertEqual(Client().get(url).status_code, 405, url)
        for url in ("/admin-panel/utilizatori/1/ban/", "/admin-panel/utilizatori/1/delete/", "/admin-panel/povesti/1/delete/"):
            session_client = Client()
            session = session_client.session
            session["uid"] = 1
            session.save()
            self.assertIn(session_client.get(url).status_code, (302, 403, 405), url)


class GlobalErrorHandlingTests(ServiceTestBase):
    """Punctul 4: tratarea globală a erorilor; jurnalul scrie o excepție neprevăzută o singură dată."""

    def test_business_errors_become_json_without_try_except_in_the_controller(self):
        r = self.anon.get("/api/plans/99999")
        self.assertEqual((r.status_code, r.json()["error"]), (404, "not_found"))
        r = self.anon.post("/api/login", json.dumps({"username": "ana", "password": "gresit"}), content_type="application/json")
        self.assertEqual(r.status_code, 401)

    def test_validation_errors_are_422_with_fields(self):
        r = self.anon.post("/api/plans", json.dumps({"name": ""}), content_type="application/json", HTTP_AUTHORIZATION=self.bearer(self.admin))
        body = r.json()
        self.assertEqual((r.status_code, body["error"]), (422, "validation_error"))
        self.assertIn("name", body["fields"])

    def test_unexpected_exception_is_500_json_and_logged_exactly_once(self):
        reset_provider()
        with mock.patch("nivel_acces_date.subscription_plan_accessor.SubscriptionPlanAccessor.get_active", side_effect=RuntimeError("baza a căzut")):
            with self.assertLogs("storyforge", level="ERROR") as captured:
                r = Client(raise_request_exception=False).get("/api/plans")
        self.assertEqual((r.status_code, r.json()["error"]), (500, "server_error"))
        self.assertEqual(len(captured.records), 1)                                   # serviciul a scris-o, middleware-ul nu o dublează
        self.assertIn("SubscriptionService", captured.records[0].name)

    def test_unexpected_exception_not_logged_by_a_service_is_logged_by_the_middleware(self):
        from web_mvc.errors import ErrorHandlingMiddleware
        request = mock.Mock(path="/api/ceva", method="GET")
        with self.assertLogs("storyforge.errors", level="ERROR") as captured:
            response = ErrorHandlingMiddleware(lambda r: None).process_exception(request, RuntimeError("direct"))
        self.assertEqual(response.status_code, 500)
        self.assertEqual(len(captured.records), 1)

    def test_not_found_on_a_mvc_page_is_a_404_page(self):
        self.assertEqual(Client().get("/subscriptions/details/99999/").status_code, 404)


class ActionFilterTests(ServiceTestBase):
    """Punctele 5 și 6: autentificarea și autorizarea sunt filtre de acțiune (`@authenticated`, `@admin_only`, `@own_data`)."""

    def test_own_data_filter(self):
        url = f"/api/users/{self.ana.id}/favorites"
        self.assertEqual(self.anon.get(url).status_code, 401)
        self.assertEqual(self.anon.get(url, HTTP_AUTHORIZATION=self.bearer(self.bob)).status_code, 403)
        self.assertEqual(self.anon.get(url, HTTP_AUTHORIZATION=self.bearer(self.ana)).status_code, 200)

    def test_own_data_filter_lets_the_admin_read_selected_resources(self):
        url = f"/api/users/{self.ana.id}/payments"
        self.assertEqual(self.anon.get(url, HTTP_AUTHORIZATION=self.bearer(self.admin)).status_code, 200)
        self.assertEqual(self.anon.get(f"/api/users/{self.ana.id}/favorites", HTTP_AUTHORIZATION=self.bearer(self.admin)).status_code, 403)

    def test_admin_only_filter(self):
        self.assertEqual(self.anon.get("/api/users").status_code, 401)
        self.assertEqual(self.anon.get("/api/users", HTTP_AUTHORIZATION=self.bearer(self.ana)).status_code, 403)
        users = self.anon.get("/api/users", HTTP_AUTHORIZATION=self.bearer(self.admin)).json()
        self.assertEqual(set(users[0]), {"id", "name", "status"})                      # DTO din servicii, nu dicționar făcut în controller


class ServiceQueryTests(ServiceTestBase):
    """Punctele 1–3: citirile pentru panou și API au trecut din controllere în servicii."""

    def test_user_queries_are_in_the_service_and_unknown_users_are_404(self):
        self.assertEqual(self.c.users.payments_of(self.ana.id), [])
        self.assertEqual(self.c.users.notifications_of(self.ana.id)["unread"], 0)
        self.assertEqual(self.c.users.mark_notifications_read(self.ana.id), {"marked": 0})
        self.assertEqual(set(self.c.users.recent_activity(self.ana.id)), {"payments", "transactions"})
        for call in (self.c.users.payments_of, self.c.users.transactions_of, self.c.users.notifications_of):
            with self.assertRaises(NotFoundError):
                call(99999)

    def test_dashboard_numbers_are_computed_in_the_admin_service(self):
        stats = dict(self.c.admin.dashboard()["stats"])
        self.assertEqual(stats["Utilizatori"], len(self.c.users.list_users()))
        self.assertEqual(stats["Povești publicate"], 1)
        self.assertEqual(self.c.admin.list_payments("failed"), [])
        self.assertIsInstance(self.c.admin.recent_audit(5), list)

    def test_review_rules_live_in_the_service(self):
        for rating, comment in ((0, ""), (6, ""), ("x", ""), (None, ""), (3, "a" * 1001)):
            with self.assertRaises(BusinessValidationError):
                self.c.engagement.review(self.bob.id, self.story.id, rating, comment)

    def test_admin_pages_work_through_the_split_controllers(self):
        client = Client()
        session = client.session
        session["uid"] = self.admin.id
        session.save()
        for url in ("/admin-panel/", "/admin-panel/utilizatori/", f"/admin-panel/utilizatori/{self.ana.id}/", "/admin-panel/povesti/",
                    f"/admin-panel/povesti/{self.story.id}/", "/admin-panel/plati/", "/admin-panel/audit/", "/admin-panel/raportari/"):
            self.assertEqual(client.get(url).status_code, 200, url)
        self.assertEqual(client.get("/admin-panel/utilizatori/99999/").status_code, 404)
        self.assertEqual(client.get("/admin-panel/povesti/99999/").status_code, 404)
