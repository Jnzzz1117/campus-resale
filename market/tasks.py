from datetime import timedelta

from celery import shared_task
from django.conf import settings
from django.utils import timezone

from .models import Order, Payment
from .outbox import relay_once
from .services import expire_order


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
