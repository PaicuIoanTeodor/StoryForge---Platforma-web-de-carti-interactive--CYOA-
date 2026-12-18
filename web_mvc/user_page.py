"""Paginile browserului pe gazda MVC: aplicația de utilizator (Vue, apelează API-ul), autentificarea cu sesiune și pagina de administrare a planurilor prin API.
Nu conțin logică de business; autentificarea folosește AuthService, ca și API-ul."""
from django.conf import settings
from django.contrib import messages
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme, urlencode
from django.views.decorators.http import require_GET, require_POST, require_http_methods

from servicii.interfaces import IAuthService
from servicii.exceptions import ServiceError
from web_mvc.middleware import session_user


def _safe_next(request, value):
    return value if value and url_has_allowed_host_and_scheme(value, allowed_hosts={request.get_host()}) else ""


def _start(request, user, token_next):
    """Sesiunea din browser (doar id-ul utilizatorului); API-ul primește tokenul în antetul Authorization, nu sesiunea."""
    request.session.cycle_key()
    request.session["uid"] = user.id
    return redirect(token_next or ("/admin-panel/" if user.role == "admin" else "/"))


@require_GET
def user_page(request):
    """Aplicația Vue (meniu + pagini): un singur document HTML, paginile se schimbă în browser."""
    if session_user(request) is None:
        return redirect("/login/?" + urlencode({"next": request.get_full_path()}))
    return render(request, "web_mvc/user/spa.html", {"area": "client", "nav": "user"})


@require_GET
def legacy_my_stories(request):
    return redirect("/#/povestile-mele")


@require_GET
def plans_api_page(request):
    """Administratorul gestionează planurile prin operațiile CRUD ale API-ului (Laborator 7), din interfața Vue."""
    return render(request, "web_mvc/admin/plans_api.html", {"area": "admin", "nav": "plans_api"})


@require_http_methods(["GET", "POST"])
def login_page(request):
    nxt = _safe_next(request, request.POST.get("next") or request.GET.get("next"))
    if request.method == "POST":
        try:
            user, _ = request.di_scope.resolve(IAuthService).login(request.POST.get("username", ""), request.POST.get("password", ""))
            return _start(request, user, nxt)
        except ServiceError as exc:
            messages.error(request, exc.message)
    return render(request, "web_mvc/login.html", {"area": "login", "next": nxt})


@require_POST
def demo_login(request):
    """Comutatorul de demonstrație: autentificare fără parolă (doar cu DEMO_MODE)."""
    if not settings.DEMO_MODE:
        return redirect("/login/")
    try:
        user, _ = request.di_scope.resolve(IAuthService).login_as(int(request.POST.get("user_id", 0)))
    except (ServiceError, ValueError):
        return redirect("/login/")
    nxt = _safe_next(request, request.POST.get("next"))
    if user.role != "admin" and nxt.startswith("/admin-panel/"):
        nxt = ""
    if user.role == "admin" and not nxt.startswith("/admin-panel/"):
        nxt = "/admin-panel/"
    return _start(request, user, nxt)


@require_POST
def logout_page(request):
    request.session.flush()
    return redirect("/login/")
