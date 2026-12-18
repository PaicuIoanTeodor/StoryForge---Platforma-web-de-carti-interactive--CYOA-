"""CommandSender (Ex. 2): serializează comanda și o pune în coada ei prin broker; apelat din serviciu DUPĂ ce datele au fost salvate."""
from servicii.interfaces import ICommandSender, IMessageBroker
from servicii.log import get_logger
from servicii.messaging import commands

logger = get_logger("CommandSender")


class CommandSender(ICommandSender):

    def __init__(self, broker: IMessageBroker):
        self.broker = broker

    def send(self, queue, command):
        """Întoarce MessageId-ul. Plata este deja salvată, deci o coadă indisponibilă nu trebuie să strice răspunsul către client:
        eroarea se loghează (varianta robustă este Transactional Outbox) și întoarcem None."""
        try:
            message_id = self.broker.send_command(queue, commands.to_message(command))
        except Exception:
            logger.exception("Comanda %s nu a putut fi trimisă în coada %s", type(command).__name__, queue)
            return None
        logger.info("Comandă trimisă: %s -> %s (MessageId=%s)", type(command).__name__, queue, message_id)
        return message_id
