"""Numele cozilor și ale exchange-urilor, într-un singur loc: aplicația web și Worker-ul trebuie să declare exact aceeași topologie."""

COMMAND_QUEUE = "comenzi.chitante"                    # coada comenzii SendPurchaseReceipt (Ex. 2)
DEAD_LETTER_EXCHANGE = "dlx.comenzi"                  # exchange-ul „dead letter”: aici ajung mesajele respinse
EVENTS_EXCHANGE = "evenimente.catalog"                # exchange fanout pentru evenimentele de invalidare a cache-ului (Ex. 3)


def dead_letter_queue(queue):
    """Coada DLQ a unei cozi de comenzi: comenzi.chitante -> comenzi.chitante.dlq."""
    return queue + ".dlq"


def queue_arguments(queue):
    """Argumentele cozii principale: un mesaj respins (nack fără requeue) este redirecționat către DLQ."""
    return {"x-dead-letter-exchange": DEAD_LETTER_EXCHANGE, "x-dead-letter-routing-key": queue}
