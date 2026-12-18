"""Cache în memorie pentru nivelul Services (Laborator 11).

Echivalent cu MemoryCacheService : ICache din laborator (System.Runtime.Caching.MemoryCache):
    Get / Set(key, obj, cacheTime) / IsSet / Remove / RemoveByPattern / Clear
Valorile se păstrează ca modele DTO (liste și dicționare), nu ca entități ORM; la citire și la scriere se face o copie,
deci un apelant care modifică lista primită nu strică ce este în cache.
"""
import copy
import re
import threading
import time

from servicii.interfaces import ICache
from servicii.log import get_logger

DEFAULT_CACHE_MINUTES = 60                     # durata implicită din laborator

# chei: prefix = entitatea, ca să se poată șterge toate cheile unei entități cu remove_by_pattern("^plans:")
PLANS_ACTIVE = "plans:active"
PLANS_ALL = "plans:all"
STORIES_CATALOG = "stories:catalog"
logger = get_logger("MemoryCacheService")


class MemoryCacheService(ICache):

    def __init__(self):
        self._items = {}                       # cheie -> (momentul expirării, valoare)
        self._lock = threading.RLock()
        self.hits = self.misses = 0            # contoare pentru teste și pentru jurnal

    # ---- operațiile din laborator ----
    def get(self, key, default=None):
        """Valoarea din cache (copie) sau `default` dacă lipsește ori a expirat."""
        with self._lock:
            entry = self._items.get(key)
            if entry is not None and entry[0] <= time.monotonic():
                del self._items[key]           # expirat: se elimină la prima citire
                entry = None
            if entry is None:
                self.misses += 1
                logger.debug("MISS %s", key)
                return default
            self.hits += 1
            logger.debug("HIT %s", key)
            return copy.deepcopy(entry[1])

    def set(self, key, value, cache_time=None):
        """Pune valoarea în cache pentru `cache_time` minute (implicit 60). `None` nu se păstrează."""
        if value is None:
            return
        minutes = DEFAULT_CACHE_MINUTES if cache_time is None else cache_time
        with self._lock:
            self._items[key] = (time.monotonic() + minutes * 60, copy.deepcopy(value))
        logger.debug("SET %s (%s min)", key, minutes)

    def is_set(self, key):
        with self._lock:
            entry = self._items.get(key)
            return entry is not None and entry[0] > time.monotonic()

    def remove(self, key):
        with self._lock:
            removed = self._items.pop(key, None) is not None
        if removed:
            logger.debug("REMOVE %s", key)

    def remove_by_pattern(self, pattern):
        """Șterge toate cheile care se potrivesc cu expresia regulată (ex. '^stories:'). Întoarce câte chei s-au șters."""
        rx = re.compile(pattern, re.IGNORECASE)
        with self._lock:
            keys = [k for k in self._items if rx.search(k)]
            for k in keys:
                del self._items[k]
        if keys:
            logger.debug("REMOVE_BY_PATTERN %s -> %s chei", pattern, len(keys))
        return len(keys)

    def clear(self):
        with self._lock:
            self._items.clear()
        logger.debug("CLEAR")

    # ---- ajutor pentru tiparul „din cache sau din baza de date” (etapa 2 din laborator) ----
    def get_or_set(self, key, load, cache_time=None):
        value = self.get(key)
        if value is None:
            value = load()                     # citire din baza de date
            self.set(key, value, cache_time)
        return value

    def stats(self):
        """Starea cache-ului (pentru endpoint-ul de administrare și pentru teste)."""
        with self._lock:
            now = time.monotonic()
            keys = {k: round((exp - now) / 60, 1) for k, (exp, _) in sorted(self._items.items()) if exp > now}
        return {"keys": keys, "count": len(keys), "hits": self.hits, "misses": self.misses}
