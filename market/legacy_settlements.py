"""Backfill settlements without changing old orders or emitting live notifications."""

from uuid import uuid4

from django.db import transaction

from .ledger import fee_for, post_payment, post_release
from .models import Order, Payment
from .outbox import apply_metrics
from .services import _lock_order_and_listing


@transaction.atomic
def backfill_order(order_id):
    order, listing = _lock_order_and_listing(order_id)
    if order.state != Order.State.COMPLETED or Payment.objects.filter(order=order).exists():
        return False
    closed = order.closed_at
    amount = order.agreed_price
    Payment.objects.create(
        order=order,
        amount=amount,
        provider_ref=f"mp_{uuid4().hex}",
        state=Payment.State.RELEASED,
        paid_at=closed,
        closed_at=closed,
        created_at=closed,
    )
    _, paid = post_payment(order, amount, occurred_at=closed)
    _, released = post_release(order, amount, listing.seller_id, occurred_at=closed)
    payload = {"amount": f"{amount:.2f}", "fee": f"{fee_for(amount):.2f}"}
    if paid:
        apply_metrics("payment.held", payload, closed)
    if released:
        apply_metrics("payment.released", payload, closed)
    return True
