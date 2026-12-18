"""Piese comune ale controllerelor de administrare."""
from functools import wraps

from django.contrib import messages
from django.shortcuts import redirect
from django.utils.decorators import method_decorator
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from servicii.exceptions import NotFoundError, ServiceError

get_only = method_decorator(require_GET)
post_only = method_decorator(require_POST)
get_or_post = method_decorator(require_http_methods(["GET", "POST"]))
TEMPLATES = "web_mvc/admin/"


def service_errors(fallback):
    """Filtru de acțiune pentru POST: erorile de business devin mesaj de eroare + redirecționare la `fallback(**kwargs)`.
    „Nu există” (NotFoundError) nu se tratează aici: ajunge la middleware-ul global și devine pagina 404."""
    def decorator(action):
        @wraps(action)
        def wrapper(self, request, *args, **kwargs):
            try:
                return action(self, request, *args, **kwargs)
            except NotFoundError:
                raise
            except ServiceError as exc:
                messages.error(request, exc.message)
                return redirect(fallback(**kwargs))
        return wrapper
    return decorator


def user_page(user_id, **_):
    return f"/admin-panel/utilizatori/{user_id}/"


def reports_page(**_):
    return "/admin-panel/raportari/"


def story_page(story_id=None, **_):
    return f"/admin-panel/povesti/{story_id}/" if story_id else "/admin-panel/povesti/"
