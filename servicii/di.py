"""Modulul de injectare a dependențelor (Laborator 10, echivalentul Autofac din laborator).

    builder = ContainerBuilder()
    builder.register_type(UserService, as_=IUserService, lifetime=Lifetime.SCOPED)     # ~ builder.RegisterType<UserService>().As<IUserService>()
    provider = builder.build()                                                          # ~ builder.Build()
    scope = provider.create_scope()                                                     # ~ o cerere HTTP (dependency scope)
    users = scope.resolve(IUserService)

Dependențele se găsesc automat după adnotările de tip din constructor (`def __init__(self, users: IUserService, ...)`).

Durata de viață (Lifetime):
    SINGLETON  o singură instanță pentru toată aplicația (creată la prima cerere de rezolvare)
    SCOPED     o instanță pentru fiecare cerere HTTP (scope); în interiorul aceleiași cereri toți consumatorii primesc aceeași instanță
    TRANSIENT  o instanță nouă la fiecare rezolvare, chiar și de două ori în aceeași cerere

Reguli de siguranță: un singleton nu poate depinde de un serviciu SCOPED („captive dependency”), un serviciu SCOPED nu se poate
rezolva în afara unei cereri, iar dependențele circulare sunt detectate.
"""
import inspect
import itertools
import threading
import typing
from collections import Counter
from enum import Enum


class Lifetime(Enum):
    SINGLETON = "singleton"
    SCOPED = "scoped"
    TRANSIENT = "transient"

    @classmethod
    def parse(cls, value):
        try:
            return cls(str(value).strip().lower())
        except ValueError:
            raise DependencyError(f"Durată de viață necunoscută: {value!r} (alege singleton, scoped sau transient).") from None


class DependencyError(Exception):
    """Configurare greșită a containerului (tip neînregistrat, dependență circulară, captive dependency)."""


class _Registration:
    def __init__(self, key, implementation, factory, lifetime):
        self.key, self.implementation, self.factory, self.lifetime = key, implementation, factory, lifetime

    @property
    def name(self):
        impl = self.implementation
        return impl.__name__ if impl else getattr(self.factory, "__name__", "factory")


class ContainerBuilder:

    def __init__(self):
        self._registrations = {}

    def register_type(self, implementation, as_=None, lifetime=Lifetime.SCOPED):
        """Clasa se construiește automat; `as_` este interfața (sau clasa) după care o cer consumatorii."""
        self._registrations[as_ or implementation] = _Registration(as_ or implementation, implementation, None, lifetime)
        return self

    def register_factory(self, key, factory, lifetime=Lifetime.SINGLETON):
        """Pentru obiecte care nu se construiesc doar din constructor; factory(scope) întoarce instanța."""
        self._registrations[key] = _Registration(key, None, factory, lifetime)
        return self

    def register_instance(self, key, instance):
        return self.register_factory(key, lambda scope: instance, Lifetime.SINGLETON)

    def build(self):
        return ServiceProvider(dict(self._registrations))


class ServiceProvider:
    """Containerul construit; ține singleton-urile și statistica instanțelor create (folosită de demonstrația duratelor de viață)."""

    def __init__(self, registrations):
        self._registrations = registrations
        self._singletons = {}
        self._lock = threading.RLock()
        self._serial = itertools.count(1)
        self.created = Counter()                 # de câte ori a fost construită fiecare clasă de la pornire

    def create_scope(self):
        return Scope(self)

    def resolve(self, key):
        """Rezolvare în afara unei cereri: permisă doar pentru SINGLETON și TRANSIENT."""
        return Scope(self, root=True).resolve(key)

    def lifetime_of(self, key):
        return self._registrations[key].lifetime

    def is_registered(self, key):
        return key in self._registrations


class Scope:
    """O cerere HTTP: păstrează instanțele SCOPED și le eliberează la sfârșit (dispose / close)."""

    def __init__(self, provider, root=False):
        self.provider, self.root, self._cache = provider, root, {}

    def resolve(self, key):
        return self._resolve(key, (), None)

    def _resolve(self, key, chain, requester):
        reg = self.provider._registrations.get(key)
        if reg is None:
            raise DependencyError(f"Tipul {getattr(key, '__name__', key)} nu este înregistrat în container.")
        if key in chain:
            path = " -> ".join(getattr(k, "__name__", str(k)) for k in (*chain, key))
            raise DependencyError(f"Dependență circulară: {path}")
        if reg.lifetime is Lifetime.SCOPED:
            if requester is Lifetime.SINGLETON:
                raise DependencyError(f"{reg.name} (scoped) nu poate fi injectat într-un singleton („captive dependency”).")
            if self.root:
                raise DependencyError(f"{reg.name} este scoped: se rezolvă doar în interiorul unei cereri (scope).")
            if key not in self._cache:
                self._cache[key] = self._create(reg, chain)
            return self._cache[key]
        if reg.lifetime is Lifetime.SINGLETON:
            with self.provider._lock:
                if key not in self.provider._singletons:
                    self.provider._singletons[key] = self._create(reg, chain, root_scope=True)
                return self.provider._singletons[key]
        return self._create(reg, chain)                                        # TRANSIENT

    def _create(self, reg, chain, root_scope=False):
        scope = Scope(self.provider, root=True) if root_scope else self
        if reg.factory:
            instance = reg.factory(scope)
        else:
            kwargs = {name: scope._resolve(hint, (*chain, reg.key), reg.lifetime) for name, hint in self._parameters(reg.implementation).items()}
            instance = reg.implementation(**kwargs)
        self.provider.created[reg.name] += 1
        try:
            instance._di_serial = next(self.provider._serial)                   # număr de ordine, doar pentru demonstrație
        except AttributeError:
            pass
        return instance

    @staticmethod
    def _parameters(cls):
        init = cls.__init__
        if init is object.__init__:
            return {}
        hints = typing.get_type_hints(init)
        params = {}
        for name, p in inspect.signature(init).parameters.items():
            if name == "self" or p.kind in (p.VAR_POSITIONAL, p.VAR_KEYWORD):
                continue
            if name not in hints:
                raise DependencyError(f"{cls.__name__}.__init__: parametrul {name!r} nu are adnotare de tip, deci nu poate fi injectat.")
            params[name] = hints[name]
        return params

    def dispose(self):
        for instance in reversed(list(self._cache.values())):
            for method in ("dispose", "close"):
                if callable(getattr(instance, method, None)):
                    getattr(instance, method)()
                    break
        self._cache.clear()
