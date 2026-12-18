"""Setările proiectului StoryForge (MVC). Conexiunea la PostgreSQL se poate suprascrie cu variabile de mediu."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
def _env_list(name, default=""):
    return [x.strip() for x in os.environ.get(name, default).split(",") if x.strip()]


# --- configurare pe mediu (producție: variabile de mediu; dezvoltare: valorile implicite) ---
DEBUG = os.environ.get("DEBUG", "1") == "1"
SECRET_KEY = os.environ.get("SECRET_KEY", "dev-only-key-schimba-ma-in-productie")
if not DEBUG and SECRET_KEY.startswith("dev-only"):
    raise RuntimeError("În producție (DEBUG=0) setează variabila de mediu SECRET_KEY.")
ALLOWED_HOSTS = _env_list("ALLOWED_HOSTS", "127.0.0.1,localhost,proiect-mvc-demo.com,proiect-api-demo.com")
CSRF_TRUSTED_ORIGINS = _env_list("CSRF_TRUSTED_ORIGINS", "http://proiect-mvc-demo.com,http://proiect-api-demo.com")
# APP_MODE: all = MVC + API împreună (implicit); mvc = doar paginile; api = doar API-ul (două aplicații din același cod)
APP_MODE = os.environ.get("APP_MODE", "all")
ROOT_URLCONF = {"all": "config.urls", "mvc": "config.urls_mvc", "api": "config.urls_api"}[APP_MODE]
# DI_LIFETIME: durata de viață a serviciilor din nivelul de business (singleton | scoped | transient) – vezi servicii/container_configurer.py
DI_LIFETIME = os.environ.get("DI_LIFETIME", "scoped").lower()
# Laborator 13 – mesagerie: BROKER = inline (implicit: Worker intern, fără RabbitMQ) | memory (fără Worker) | rabbitmq (broker real + Worker separat)
import sys as _sys
BROKER = os.environ.get("BROKER", "inline").lower()
RABBITMQ_URL = os.environ.get("RABBITMQ_URL", "amqp://guest:guest@localhost:5672/%2F")
EMAIL_OUTBOX_DIR = os.environ.get("EMAIL_OUTBOX_DIR") or (
    __import__("tempfile").mkdtemp(prefix="storyforge-outbox-") if "test" in _sys.argv else BASE_DIR / "outbox")
WORKER_DELAY_SECONDS = float(os.environ.get("WORKER_DELAY_SECONDS", "0"))
API_BASE_URL = os.environ.get("API_BASE_URL", "").rstrip("/")     # gol = același site; ex.: http://proiect-api-demo.com
CORS_ALLOWED_ORIGINS = _env_list("CORS_ALLOWED_ORIGINS", "http://proiect-mvc-demo.com,http://127.0.0.1:8001,http://localhost:8001")
TOKEN_SECONDS = 8 * 3600                                          # valabilitatea tokenului de acces
DEMO_MODE = os.environ.get("DEMO_MODE", "1") == "1"               # comutatorul „autentifică-te ca…” (fără parolă) pentru demonstrație

INSTALLED_APPS = [
    "django.contrib.staticfiles",
    "django.contrib.messages",
    "librarie_modele",      # modelele (entitățile) – Code First
    "nivel_acces_date",     # accesorii (nivelul de acces la date)
    "web_mvc",              # controllere, ViewModel-uri, view-uri
]
MIDDLEWARE = [
    "web_mvc.cors.CorsMiddleware",
    "web_mvc.di_middleware.DependencyScopeMiddleware",
    "web_mvc.errors.ErrorHandlingMiddleware",         # erorile de business -> JSON / 404; erorile neașteptate se scriu o singură dată în jurnal
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "web_mvc.middleware.AdminAreaMiddleware",       # /admin-panel/ este accesibil doar administratorului autentificat
]
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [], "APP_DIRS": True,
    "OPTIONS": {"context_processors": ["django.template.context_processors.request",
                                       "django.contrib.messages.context_processors.messages",
                                       "web_mvc.context.auth_context"]},
}]
DATABASES = {"default": {
    "ENGINE": "django.db.backends.postgresql",
    "NAME": os.environ.get("PGDATABASE", "storyforge_mvc"),
    "USER": os.environ.get("PGUSER", "postgres"),
    "PASSWORD": os.environ.get("PGPASSWORD", ""),
    "HOST": os.environ.get("PGHOST", "localhost"),
    "PORT": os.environ.get("PGPORT", "5432"),
}}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
LANGUAGE_CODE = "ro"
TIME_ZONE = "Europe/Bucharest"
USE_TZ = True
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"                # python manage.py collectstatic
try:                                                   # WhiteNoise (opțional): Waitress servește singur fișierele statice
    import whitenoise  # noqa: F401
    MIDDLEWARE.insert(2, "whitenoise.middleware.WhiteNoiseMiddleware")
except ImportError:
    pass
# mesajele „flash” (Created / Saved) se păstrează în cache, deci nu e nevoie de tabele de sesiune
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
SESSION_ENGINE = "django.contrib.sessions.backends.cache"
MESSAGE_STORAGE = "django.contrib.messages.storage.session.SessionStorage"

# Jurnale (logs): consolă + fișierul logs/storyforge.log
(BASE_DIR / "logs").mkdir(exist_ok=True)
# --- Jurnal (Laborator 11) – echivalentul fișierului NLog.config ---
# TRACE (5) nu există în logging; îl adăugăm ca în NLog (nivelul minim „Trace”).
import logging as _logging
_logging.addLevelName(5, "TRACE")
LOG_DIR = Path(os.environ.get("LOG_DIR", BASE_DIR / "logs"))
LOG_MIN_LEVEL = os.environ.get("LOG_LEVEL", "TRACE")           # Trace < Debug < Info < Warning < Error < Critical
LOG_ARCHIVE_DAYS = int(os.environ.get("LOG_ARCHIVE_DAYS", "30"))
LOG_DIR.mkdir(parents=True, exist_ok=True)
LOGGING = {
    "version": 1, "disable_existing_loggers": False,
    "formatters": {"std": {"format": "%(asctime)s %(levelname)-7s %(name)s: %(message)s"}},
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "std", "level": "INFO"},
        # fișierul curent: logs/storyforge.log; la miezul nopții devine storyforge.log.2026-12-07 (arhivare zilnică)
        "file": {"class": "logging.handlers.TimedRotatingFileHandler", "formatter": "std", "level": "NOTSET",
                 "filename": LOG_DIR / "storyforge.log", "when": "midnight", "backupCount": LOG_ARCHIVE_DAYS, "encoding": "utf-8"},
        # al doilea „target”: doar avertismentele și erorile
        "errors": {"class": "logging.handlers.TimedRotatingFileHandler", "formatter": "std", "level": "WARNING",
                   "filename": LOG_DIR / "storyforge-erori.log", "when": "midnight", "backupCount": LOG_ARCHIVE_DAYS, "encoding": "utf-8"},
    },
    # regula „*” din NLog: toți loggerii storyforge.<Clasa> scriu în fișiere de la nivelul minim
    "loggers": {"storyforge": {"handlers": ["console", "file", "errors"], "level": LOG_MIN_LEVEL, "propagate": False}},
}
