"""Worker-ul (Ex. 2): aplicația separată care procesează comenzile din coadă, fără să întârzie răspunsul web.

    python manage.py run_worker                      (pornește Worker-ul; se pot porni două, pentru competing consumers)

Procesarea „trimite” e-mailul de chitanță: scrie un fișier în EMAIL_OUTBOX_DIR (în locul unui server SMTP). Fișierul are numele
dependent de plată, deci o livrare repetată (at-least-once) rescrie același fișier, nu produce un duplicat.
"""
import logging
import time
from pathlib import Path

from servicii.messaging import commands

logger = logging.getLogger("storyforge.worker")


class SendReceiptHandler:

    def __init__(self, outbox_dir, delay=0.0):
        self.outbox_dir, self.delay = Path(outbox_dir), float(delay)

    def __call__(self, payload):
        command = commands.from_message(payload)              # mesaj invalid -> excepție -> nack -> DLQ
        if not isinstance(command, commands.SendPurchaseReceipt):
            raise ValueError(f"Handler greșit pentru {type(command).__name__}")
        if "@" not in (command.email or ""):
            raise ValueError(f"Adresă de e-mail invalidă: {command.email!r}")
        if self.delay:
            time.sleep(self.delay)                             # simulează trimiterea e-mailului
        self.outbox_dir.mkdir(parents=True, exist_ok=True)
        amount = f"{command.amount_minor / 100:.2f} {command.currency}"
        (self.outbox_dir / f"chitanta-{command.payment_id}.txt").write_text(
            f"Către: {command.email}\nSubiect: Chitanță StoryForge #{command.payment_id}\n\n"
            f"Mulțumim pentru achiziție: {command.title}\nSumă: {amount}\n", encoding="utf-8")
        logger.info("Chitanța pentru plata %s a fost trimisă către %s", command.payment_id, command.email)
