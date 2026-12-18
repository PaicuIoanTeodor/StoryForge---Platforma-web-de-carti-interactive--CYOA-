"""Logare pentru nivelul Services (Laborator 11) – echivalentul NLog: un logger pentru fiecare clasă (LogManager.GetCurrentClassLogger()).

Nivelurile sunt cele din NLog: Trace < Debug < Info < Warn < Error < Fatal. Python nu are „Trace”, deci îl adăugăm (valoarea 5).
Ținta (fișier cu arhivare zilnică) este configurată în config/settings.py, secțiunea LOGGING (echivalentul NLog.config).
"""
import functools
import inspect
import logging

TRACE = 5
logging.addLevelName(TRACE, "TRACE")


def get_logger(class_name):
    """Loggerul unei clase: numele apare în fiecare linie din fișier (ex. `storyforge.StoryService`)."""
    return logging.getLogger(f"storyforge.{class_name}")


def logged(cls):
    """Decorator de clasă: fiecare metodă publică primește try/except cu jurnalizare.
    - intrarea și ieșirea din metodă: nivel TRACE;
    - erorile de business (ServiceError: 404, 422, 403...): nivel WARNING, apoi se relansează;
    - orice altă excepție: nivel ERROR cu stack trace, o singură dată (se marchează `already_logged`), apoi se relansează;
      middleware-ul de erori nu o mai scrie a doua oară (vezi web_mvc/errors.py)."""
    from servicii.exceptions import ServiceError
    logger = get_logger(cls.__name__)
    cls.logger = logger

    def wrap(name, method):
        @functools.wraps(method)
        def wrapper(self, *args, **kwargs):
            logger.log(TRACE, "%s: intrare", name)
            try:
                result = method(self, *args, **kwargs)
            except ServiceError as exc:
                logger.warning("%s: %s (%s)", name, exc.message, exc.code)
                raise
            except Exception as exc:
                if not getattr(exc, "already_logged", False):         # o eroare se scrie în jurnal o singură dată, la locul unde apare
                    logger.exception("%s: eroare neașteptată", name)
                    exc.already_logged = True
                raise
            logger.log(TRACE, "%s: ieșire", name)
            return result
        return wrapper

    for name, method in list(vars(cls).items()):
        if name.startswith("_") or not inspect.isfunction(method):
            continue                           # doar metodele publice (nu constructorul, nu @staticmethod)
        setattr(cls, name, wrap(name, method))
    return cls
