"""Tratarea globală a erorilor (echivalentul IExceptionHandler din .NET) și excepția CSRF pentru API.

Controllerele nu mai au `try/except`: un `ServiceError` (404, 422, 403, 402...) devine răspuns JSON pe /api/ și pagina 404 pe paginile MVC;
orice altă excepție este scrisă în jurnal o singură dată (dacă nu a scris-o deja serviciul) și devine 500 JSON.
"""
import logging

from django.http import JsonResponse
from django.views.defaults import page_not_found

from servicii.exceptions import NotFoundError, ServiceError

logger = logging.getLogger("storyforge.errors")


def is_api(request):
    return request.path.startswith("/api/")


class ErrorHandlingMiddleware:

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if is_api(request):
            request._dont_enforce_csrf_checks = True               # API fără sesiune: autentificarea este tokenul, nu cookie-ul
        return self.get_response(request)

    def process_exception(self, request, exc):
        if isinstance(exc, ServiceError):
            if is_api(request):
                return JsonResponse(exc.to_dict(), status=exc.status)
            if isinstance(exc, NotFoundError):
                return page_not_found(request, exc)
            return None                                           # alte erori de business pe pagini MVC: le tratează acțiunea (mesaj + redirect)
        if is_api(request):
            if not getattr(exc, "already_logged", False):
                logger.exception("Eroare neașteptată: %s %s", request.method, request.path)
            return JsonResponse({"error": "server_error", "message": "Eroare internă a serverului."}, status=500)
        return None
