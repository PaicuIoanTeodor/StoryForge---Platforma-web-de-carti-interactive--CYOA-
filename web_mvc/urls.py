from django.urls import path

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
from web_mvc.controllers import SubscriptionPlansController
from web_mvc.di_routing import Routes
from web_mvc.story_controllers import StoriesController
from web_mvc.user_page import demo_login, legacy_my_stories, login_page, logout_page, plans_api_page, user_page

# Controllerele nu se instanțiază aici: containerul le creează la fiecare cerere, cu dependențele injectate (Laborator 10)
plans = Routes(SubscriptionPlansController)
stories = Routes(StoriesController)
admin_overview, admin_users = Routes(AdminOverviewController), Routes(AdminUsersController)
admin_stories, admin_chapters = Routes(AdminStoriesController), Routes(AdminChaptersController)
auth_api, shop, account, reader, author = (Routes(c) for c in (AuthApiController, ShopApiController, AccountApiController, ReaderApiController,
                                                                AuthorApiController))
forum, admin_api, demo = Routes(ForumApiController), Routes(AdminApiController), Routes(DemoApiController)

page_patterns = [
    # Laboratorul 5 – planuri de abonament (MVC)
    path("subscriptions/", plans.index, name="subscriptions_index"),
    path("subscriptions/details/<int:plan_id>/", plans.details, name="subscriptions_details"),
    path("subscriptions/create/", plans.create, name="subscriptions_create"),
    path("subscriptions/edit/<int:plan_id>/", plans.edit, name="subscriptions_edit"),
    # Laboratorul 6 – povești cu cheie străină (MVC)
    path("stories/", stories.index, name="stories_index"),
    path("stories/create/", stories.create, name="stories_create"),

    # Aplicația de utilizator (Vue; apelează API-ul) și autentificarea în browser (sesiune pe gazda MVC)
    path("", user_page, name="user_page"),
    path("povestile-mele/", legacy_my_stories, name="my_stories_page"),
    path("login/", login_page, name="login"),
    path("login/demo/", demo_login, name="login_demo"),
    path("logout/", logout_page, name="logout"),
]

api_patterns = [
    # autentificare
    path("api/login", auth_api.login), path("api/me", auth_api.me),
    # planuri, abonamente, pachete de tokenuri
    path("api/plans", shop.plans), path("api/plans/<int:plan_id>", shop.plan),
    path("api/token-packs", shop.token_packs_list),
    path("api/users/<int:user_id>/upgrade/<int:plan_id>", shop.upgrade),
    path("api/users/<int:user_id>/downgrade/<int:plan_id>", shop.downgrade),
    path("api/users/<int:user_id>/cancel", shop.cancel),
    path("api/users/<int:user_id>/token-packs/<int:pack_id>/buy", shop.buy_pack),
    # cont: utilizatori, profil, plăți, tranzacții, notificări
    path("api/users", account.users_list), path("api/users/<int:user_id>", account.user),
    path("api/users/<int:user_id>/payments", account.payments),
    path("api/users/<int:user_id>/transactions", account.transactions),
    path("api/users/<int:user_id>/notifications", account.notifications),
    path("api/users/<int:user_id>/notifications/read", account.notifications_read),
    # cititor: catalog, citire, recenzii, favorite, raportări
    path("api/stories", reader.stories_list), path("api/stories/<slug:slug>", reader.story),
    path("api/stories/<int:story_id>/reviews", reader.story_reviews),
    path("api/users/<int:user_id>/chapters/<int:chapter_id>/open", reader.open_chapter),
    path("api/users/<int:user_id>/stories/<int:story_id>/review", reader.my_review),
    path("api/users/<int:user_id>/stories/<int:story_id>/report", reader.report_story),
    path("api/users/<int:user_id>/favorites", reader.favorites), path("api/users/<int:user_id>/favorites/<int:story_id>", reader.favorite),
    path("api/users/<int:user_id>/continue", reader.continue_reading), path("api/users/<int:user_id>/reports", reader.my_reports),
    # autor: poveștile și capitolele proprii
    path("api/users/<int:user_id>/stories", author.my_stories),
    path("api/users/<int:user_id>/stories/<int:story_id>", author.my_story),
    path("api/users/<int:user_id>/stories/<int:story_id>/chapters", author.my_chapters),
    path("api/users/<int:user_id>/stories/<int:story_id>/chapters/<int:chapter_id>", author.my_chapter),
    path("api/users/<int:user_id>/author-stats", author.author_stats),
    # forum
    path("api/forum/threads", forum.threads), path("api/forum/threads/<int:thread_id>", forum.thread),
    path("api/forum/posts/<int:post_id>", forum.post),
    path("api/users/<int:user_id>/forum/threads", forum.create_thread),
    path("api/users/<int:user_id>/forum/threads/<int:thread_id>/posts", forum.reply),
    # administrator: moderare și cache
    path("api/admin/reports", admin_api.reports), path("api/admin/reports/<int:report_id>/resolve", admin_api.resolve_report),
    path("api/cache", admin_api.cache_state), path("api/cache/clear", admin_api.cache_clear),
    path("api/messaging", admin_api.messaging_state),
    # demonstrație (DEMO_MODE)
    path("api/di/demo", demo.di_demo),
]

admin_patterns = [
    # Zona de administrare (MVC)
    path("admin-panel/planuri-api/", plans_api_page, name="admin_plans_api"),
    path("admin-panel/", admin_overview.dashboard, name="admin_dashboard"),
    path("admin-panel/raportari/", admin_overview.reports_list, name="admin_reports"),
    path("admin-panel/raportari/<int:report_id>/resolve/", admin_overview.report_resolve, name="admin_report_resolve"),
    path("admin-panel/utilizatori/", admin_users.users_list, name="admin_users"),
    path("admin-panel/utilizatori/create/", admin_users.user_create, name="admin_user_create"),
    path("admin-panel/utilizatori/<int:user_id>/", admin_users.user_details, name="admin_user"),
    path("admin-panel/utilizatori/<int:user_id>/edit/", admin_users.user_edit, name="admin_user_edit"),
    path("admin-panel/utilizatori/<int:user_id>/delete/", admin_users.user_delete, name="admin_user_delete"),
    path("admin-panel/utilizatori/<int:user_id>/restore/", admin_users.user_restore, name="admin_user_restore"),
    path("admin-panel/utilizatori/<int:user_id>/ban/", admin_users.ban, name="admin_user_ban"),
    path("admin-panel/utilizatori/<int:user_id>/unban/", admin_users.unban, name="admin_user_unban"),
    path("admin-panel/povesti/", admin_stories.stories_list, name="admin_stories"),
    path("admin-panel/povesti/create/", admin_stories.story_create, name="admin_story_create"),
    path("admin-panel/povesti/<int:story_id>/", admin_stories.story_details, name="admin_story"),
    path("admin-panel/povesti/<int:story_id>/edit/", admin_stories.story_edit, name="admin_story_edit"),
    path("admin-panel/povesti/<int:story_id>/delete/", admin_stories.story_delete, name="admin_story_delete"),
    path("admin-panel/povesti/<int:story_id>/restore/", admin_stories.story_restore, name="admin_story_restore"),
    path("admin-panel/povesti/<int:story_id>/block/", admin_stories.story_block, name="admin_story_block"),
    path("admin-panel/povesti/<int:story_id>/unblock/", admin_stories.story_unblock, name="admin_story_unblock"),
    path("admin-panel/povesti/<int:story_id>/capitole/create/", admin_chapters.chapter_create, name="admin_chapter_create"),
    path("admin-panel/povesti/<int:story_id>/capitole/<int:chapter_id>/edit/", admin_chapters.chapter_edit, name="admin_chapter_edit"),
    path("admin-panel/povesti/<int:story_id>/capitole/<int:chapter_id>/delete/", admin_chapters.chapter_delete, name="admin_chapter_delete"),
    path("admin-panel/plati/", admin_overview.payments_list, name="admin_payments"),
    path("admin-panel/audit/", admin_overview.audit_list, name="admin_audit"),
]


urlpatterns = page_patterns + api_patterns + admin_patterns          # modul „all”: o singură aplicație cu tot
