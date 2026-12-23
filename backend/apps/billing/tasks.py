from celery import shared_task

from . import services


@shared_task(acks_late=True)
def issue_invoice(invoice_id: int) -> None:
    services.issue_invoice(invoice_id)
