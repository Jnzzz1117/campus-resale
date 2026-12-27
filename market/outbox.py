"""Persist order events alongside business writes."""

from decimal import Decimal

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from .models import DailyMetrics, OutboxEvent


def emit(topic, *, aggregate_type, aggregate_id, payload, dedupe_key, at=None):
    if not transaction.get_connection().in_atomic_block:
        raise RuntimeError("Outbox events must be emitted in a transaction")
    return OutboxEvent.objects.get_or_create(
        dedupe_key=dedupe_key,
        defaults={
            "topic": topic,
            "aggregate_type": aggregate_type,
            "aggregate_id": aggregate_id,
            "payload": payload,
            "created_at": at or timezone.now(),
        },
    )[0]


def apply_metrics(topic, payload, at):
    values = {}
    if topic == "payment.held":
        values = {"paid_count": 1, "paid_total": Decimal(payload["amount"])}
    elif topic == "payment.released":
        values = {
            "released_count": 1,
            "released_gmv": Decimal(payload["amount"]),
            "fee_total": Decimal(payload["fee"]),
        }
    elif topic == "payment.refunded":
        amount = Decimal(payload["amount"])
        values = {"refund_count": 1, "refund_total": amount}
        if payload["reason"] == "late_payment":
            values.update(paid_count=1, paid_total=amount)
    if values:
        row, _ = DailyMetrics.objects.get_or_create(date=timezone.localdate(at))
        DailyMetrics.objects.filter(pk=row.pk).update(
            **{name: F(name) + value for name, value in values.items()},
            updated_at=timezone.now(),
        )


def record_order_event(topic, order_id, payload, *, at, historical=False):
    if historical:
        apply_metrics(topic, payload, at)
    else:
        emit(
            topic,
            aggregate_type="order",
            aggregate_id=order_id,
            payload=payload,
            dedupe_key=f"{topic}:{order_id}",
            at=at,
        )
