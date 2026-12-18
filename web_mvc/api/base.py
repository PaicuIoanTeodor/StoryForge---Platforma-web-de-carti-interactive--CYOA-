"""Piese comune ale controllerelor API: citirea corpului JSON, restricțiile de metodă HTTP și „filtrele de acțiune” pentru autentificare
(`@authenticated`, `@admin_only`, `@own_data`): verificarea nu se mai repetă în corpul fiecărei acțiuni."""
import json
from functools import wraps

from django.utils.decorators import method_decorator
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from servicii.exceptions import BusinessValidationError, FormValidationError, ForbiddenError, UnauthorizedError
from servicii.interfaces import IAuthService

get_only = method_decorator(require_GET)
post_only = method_decorator(require_POST)
put_only = method_decorator(require_http_methods(["PUT"]))
get_or_post = method_decorator(require_http_methods(["GET", "POST"]))
get_or_put_or_delete = method_decorator(require_http_methods(["GET", "PUT", "DELETE"]))
put_or_delete = method_decorator(require_http_methods(["PUT", "DELETE"]))
get_or_delete = method_decorator(require_http_methods(["GET", "DELETE"]))
delete_only = method_decorator(require_http_methods(["DELETE"]))


def body_json(request):
    try:
        data = json.loads(request.body or b"{}")
    except ValueError:
        raise BusinessValidationError("Corpul cererii trebuie să fie JSON valid.")
    if not isinstance(data, dict):
        raise BusinessValidationError("Corpul cererii trebuie să fie un obiect JSON.")
    return data


def with_defaults(payload, **defaults):
    return {**defaults, **payload}


def validated(form_class, payload, **kwargs):
    """Validează corpul cererii cu ViewModel-ul (aceleași reguli ca în paginile MVC); la erori: 422 cu erorile pe câmpuri."""
    form = form_class(payload, **kwargs)
    if not form.is_valid():
        raise FormValidationError(form)
    return form


class ApiController:
    """Baza controllerelor API: autentificare cu token (antet `Authorization: Bearer <token>`)."""
    auth: IAuthService

    @staticmethod
    def _bearer(request):
        header = request.headers.get("Authorization", "")
        return header[7:].strip() if header.lower().startswith("bearer ") else None

    def current(self, request, required=True):
        """Utilizatorul din tokenul de acces; fără token: 401 (sau None dacă endpoint-ul este public)."""
        token = self._bearer(request)
        if not token:
            if required:
                raise UnauthorizedError("Lipsește tokenul de acces (antet Authorization: Bearer <token>).")
            return None
        return self.auth.authenticate(token)

    def require_admin(self, request):
        user = self.current(request)
        if user.role != "admin":
            raise ForbiddenError("Acțiune permisă doar administratorului.")
        return user


def authenticated(view):
    """Filtru de acțiune: cere token valid; utilizatorul este pus în `request.api_user`."""
    @wraps(view)
    def wrapper(self, request, *args, **kwargs):
        request.api_user = self.current(request)
        return view(self, request, *args, **kwargs)
    return wrapper


def admin_only(view):
    """Filtru de acțiune: doar administratorul (403 pentru ceilalți)."""
    @wraps(view)
    def wrapper(self, request, *args, **kwargs):
        request.api_user = self.require_admin(request)
        return view(self, request, *args, **kwargs)
    return wrapper


def own_data(allow_admin=False):
    """Filtru de acțiune: `/api/users/<user_id>/...` este permis doar utilizatorului cu acel id (și administratorului, dacă `allow_admin`)."""
    def decorator(view):
        @wraps(view)
        def wrapper(self, request, *args, **kwargs):
            user = self.current(request)
            if user.id != kwargs["user_id"] and not (allow_admin and user.role == "admin"):
                raise ForbiddenError("Nu ai acces la datele altui utilizator.")
            request.api_user = user
            return view(self, request, *args, **kwargs)
        return wrapper
    return decorator
