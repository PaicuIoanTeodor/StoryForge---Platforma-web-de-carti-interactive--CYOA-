"""Variabile disponibile în toate șabloanele: utilizatorul autentificat, tokenul lui de acces și conturile pentru comutatorul demo."""
from django.conf import settings

from servicii.interfaces import IAuthService
from web_mvc.middleware import session_user


def auth_context(request):
    user = session_user(request) if hasattr(request, "session") else None
    c = request.di_scope.resolve(IAuthService)
    return {"current_user": user,
            "access_token": c.issue_token(user) if user else "",     # citit de JavaScript și trimis ca Authorization: Bearer
            "api_base": settings.API_BASE_URL,                  # gol = același site; altfel adresa gazdei WebAPI
            "demo_mode": settings.DEMO_MODE,
            "demo_accounts": (lambda: c.demo_accounts() if settings.DEMO_MODE else [])}   # funcție: se apelează doar dacă șablonul o folosește
