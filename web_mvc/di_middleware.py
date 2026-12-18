"""Un scope de injectare pentru fiecare cerere HTTP (Autofac: „instance per request”).
Controllerele și serviciile SCOPED sunt create la prima rezolvare din cerere și eliberate la sfârșitul ei."""
from importlib import import_module

from django.conf import settings

from servicii.container import get_provider
from web_mvc.di_routing import registered_controllers


class DependencyScopeMiddleware:

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        import_module(settings.ROOT_URLCONF)                    # rutele își înregistrează controllerele (Routes) la import
        request.di_scope = get_provider(registered_controllers()).create_scope()
        try:
            return self.get_response(request)
        finally:
            request.di_scope.dispose()
