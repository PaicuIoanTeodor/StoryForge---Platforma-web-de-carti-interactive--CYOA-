"""CORS minimal pentru API: aplicația Vue (pe gazda MVC) apelează API-ul de pe altă gazdă, deci browserul cere permisiune (antete CORS).
Originile permise se dau în CORS_ALLOWED_ORIGINS (listă separată prin virgulă); preflight-ul (OPTIONS) primește 204."""
from django.conf import settings
from django.http import HttpResponse


class CorsMiddleware:

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        origin = request.headers.get("Origin")
        allowed = origin and request.path.startswith("/api/") and origin in settings.CORS_ALLOWED_ORIGINS
        if allowed and request.method == "OPTIONS":
            response = HttpResponse(status=204)
        else:
            response = self.get_response(request)
        if allowed:
            response["Access-Control-Allow-Origin"] = origin
            response["Access-Control-Allow-Methods"] = "GET, POST, PUT, DELETE, OPTIONS"
            response["Access-Control-Allow-Headers"] = "Authorization, Content-Type"
            response["Access-Control-Max-Age"] = "600"
            response["Vary"] = "Origin"
        return response
