"""Punctul de acces la containerul de dependențe.

Aplicația web folosește DependencyScopeMiddleware (un scope pentru fiecare cerere HTTP) și controllere cu injectare prin constructor,
deci nu apelează get_container(). Clasa Container rămâne pentru teste și scripturi: construiește un container (ca în
configure_container) și expune serviciile ca atribute:
    Container(gateway=MyFakeGateway())            procesator de plăți înlocuit
    Container(lifetime="transient")               alte durate de viață
    Container(broker=InMemoryBroker(), distributed=True)   evenimente prin broker (Laborator 13)
"""
from servicii.container_configurer import configure_container
from servicii.messaging.subscriber import start_messaging
from servicii.service_bundle import ServiceBundle


class Container:

    def __init__(self, gateway=None, lifetime=None, broker=None, distributed=None):
        self.provider = configure_container(gateway=gateway, lifetime=lifetime, broker=broker, distributed=distributed)
        self.scope = self.provider.create_scope()
        self.__dict__.update(vars(self.scope.resolve(ServiceBundle)))


_provider = None


def get_provider(controllers=()):
    """Containerul aplicației web (singleton), construit o singură dată cu controllerele înregistrate."""
    global _provider
    if _provider is None:
        _provider = configure_container(controllers=controllers)
        start_messaging(_provider)                 # abonarea instanței la exchange-ul de evenimente (doar când BROKER != inline)
    return _provider


def reset_provider():
    """Reconstruiește containerul (folosit în teste când se schimbă DI_LIFETIME)."""
    global _provider
    _provider = None
