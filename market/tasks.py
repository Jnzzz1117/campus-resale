import logging
from datetime import timedelta

from celery import shared_task
from django.conf import settings
from django.utils import timezone

from .models import Order, Payment
from .observability import observe_reconciliation
from .outbox import relay_once
from .reconcile import collect_findings
from .services import expire_order

logger = logging.getLogger(__name__)


@shared_task
def expire_reservations():
    cutoff = timezone.now() - timedelta(hours=settings.ORDER_TTL_HOURS)
    ids = list(
        Order.objects.filter(state=Order.State.RESERVED, created_at__lte=cutoff)
        .exclude(payment__state=Payment.State.HELD)
        .order_by("created_at", "pk")
        .values_list("pk", flat=True)[:100]
    )
    return sum(expire_order(order_id, cutoff) for order_id in ids)


@shared_task
def relay_outbox():
    return relay_once()


@shared_task
def reconcile_ledger_task():
    result = collect_findings()
    observe_reconciliation(result["ok"])
    if not result["ok"]:
        failures = [name for name, item in result["checks"].items() if not item["passed"]]
        logger.error("Ledger reconciliation failed: %s", ", ".join(failures))
    return result
