"""Persist order events alongside business writes."""

from decimal import Decimal

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.conf import settings
from django.db import connection, transaction
from django.db.models import F
from django.utils import timezone

from .live import order_group
from .models import DailyMetrics, OutboxDelivery, OutboxEvent
from .observability import OUTBOX_BACKLOG, OUTBOX_DEAD, OUTBOX_PUBLISHED, OUTBOX_TOPICS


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


def ws_notify(event):
    order_id = event.payload["order_id"]
    layer = get_channel_layer()
    if layer is None:
        raise RuntimeError("Channels layer is unavailable")
    async_to_sync(layer.group_send)(order_group(order_id), {"type": "order.changed", "order": order_id})


def daily_metrics(event):
    apply_metrics(event.topic, event.payload, event.created_at)


CONSUMERS = {"ws_notify": ws_notify, "daily_metrics": daily_metrics}


def pending_events():
    return OutboxEvent.objects.filter(published_at__isnull=True, dead_at__isnull=True)


@transaction.atomic
def relay_event(event_id):
    queryset = pending_events()
    if connection.features.has_select_for_update_skip_locked:
        queryset = queryset.select_for_update(skip_locked=True)
    else:
        queryset = queryset.select_for_update()
    event = queryset.filter(pk=event_id).first()
    if event is None:
        return False
    for name, handler in CONSUMERS.items():
        if event.deliveries.filter(consumer=name).exists():
            continue
        try:
            with transaction.atomic():
                handler(event)
                OutboxDelivery.objects.create(event=event, consumer=name)
        except Exception as exc:
            event.attempts += 1
            error = str(exc)
            for secret in (
                settings.SECRET_KEY,
                settings.MOCKPAY_WEBHOOK_SECRET,
                settings.DATABASES["default"].get("PASSWORD"),
            ):
                if secret:
                    error = error.replace(secret, "[redacted]")
            event.last_error = f"{name}: {error}"[:500]
            if event.attempts >= 5:
                event.dead_at = timezone.now()
            event.save(update_fields=["attempts", "last_error", "dead_at"])
            return False
    event.published_at = timezone.now()
    event.last_error = ""
    event.save(update_fields=["published_at", "last_error"])
    if event.topic in OUTBOX_TOPICS:
        transaction.on_commit(OUTBOX_PUBLISHED.labels(event.topic).inc)
    return True


def relay_once(batch_size=100):
    ids = list(pending_events().order_by("pk").values_list("pk", flat=True)[:batch_size])
    count = sum(relay_event(pk) for pk in ids)
    OUTBOX_BACKLOG.set(pending_events().count())
    OUTBOX_DEAD.set(OutboxEvent.objects.filter(dead_at__isnull=False).count())
    return count
