"""Punctul de intrare WSGI (folosit de Waitress / un server de producție). Modul aplicației: variabila de mediu APP_MODE (all | mvc | api)."""
import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
application = get_wsgi_application()
