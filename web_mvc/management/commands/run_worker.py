"""Worker-ul (Laborator 13, Ex. 2): aplicație separată care procesează comenzile din coada RabbitMQ.

    python manage.py run_worker                    # pornește un Worker (rulează în alt terminal decât aplicația web)
    python manage.py run_worker --name w2          # al doilea Worker: cele două își împart mesajele (competing consumers)
    python manage.py run_worker --delay 2          # simulează 2 s de procesare pe mesaj
"""
import signal
import threading

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from servicii.messaging.factory import build_broker, build_command_handlers
from servicii.messaging.topology import COMMAND_QUEUE


class Command(BaseCommand):
    help = "Procesează comenzile din coada RabbitMQ (comenzi.chitante)."

    def add_arguments(self, parser):
        parser.add_argument("--name", default="worker-1")
        parser.add_argument("--delay", type=float, default=None, help="secunde de procesare simulată pe mesaj")

    def handle(self, *args, **options):
        if settings.BROKER != "rabbitmq":
            raise CommandError("Worker-ul separat are sens doar cu BROKER=rabbitmq (în modul inline, aplicația are un Worker intern).")
        if options["delay"] is not None:
            settings.WORKER_DELAY_SECONDS = options["delay"]
        broker = build_broker(settings)
        handler = build_command_handlers(settings)[COMMAND_QUEUE]
        stop = threading.Event()
        signal.signal(signal.SIGINT, lambda *_: stop.set())
        self.stdout.write(f"{options['name']} pornit pe coada {COMMAND_QUEUE}. Ctrl+C pentru oprire.")
        broker.consume_commands(COMMAND_QUEUE, handler, stop=stop, worker=options["name"])
        self.stdout.write("Worker oprit.")
