"""Signed mock payment integration. No external funds are accepted or moved."""

import hashlib
import hmac
import json
import re
from decimal import Decimal
from uuid import uuid4

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from .ledger import post_payment, post_refund
from .models import Order, Payment, WebhookEvent
from .observability import PAYMENT
from .outbox import record_order_event
from .services import OrderConflict, _lock_order_and_listing

EVENT_ID = re.compile(r"evt_[a-f0-9]{1,60}")
MONEY_TEXT = re.compile(r"[0-9]{1,6}(?:\.[0-9]{1,2})?")
REF = re.compile(r"[A-Za-z0-9_-]{1,64}")


class WebhookRejected(ValueError):
    """The signature or the event format is invalid."""

    status_code = 400


@transaction.atomic
def start_payment(order, buyer):
    order, _ = _lock_order_and_listing(order.pk)
    if order.buyer_id != buyer.pk:
        raise PermissionError
    if order.state != Order.State.RESERVED:
        raise OrderConflict("这笔订单已关闭，请重新下单。")
    payment = Payment.objects.select_for_update().filter(order=order).first()
    if payment is not None:
        if payment.state == Payment.State.PENDING:
            return payment, False
        raise OrderConflict("这笔支付已处理，请核对订单。")
    return Payment.objects.create(
        order=order,
        amount=order.agreed_price,
        provider_ref=f"mp_{uuid4().hex}",
    ), True


def sign_mockpay(body):
    return "sha256=" + hmac.new(settings.MOCKPAY_WEBHOOK_SECRET.encode(), body, hashlib.sha256).hexdigest()


def verified_fields(body, signature):
    if (
        not isinstance(signature, str)
        or not signature.isascii()
        or not hmac.compare_digest(
            sign_mockpay(body),
            signature,
        )
    ):
        raise WebhookRejected("签名无效。")
    try:
        data = json.loads(body.decode("utf-8"))
        if not isinstance(data, dict) or data["type"] != "payment.succeeded":
            raise ValueError
        event_id, reference, amount = data["event_id"], data["payment_ref"], data["amount"]
        if not all(isinstance(field, str) for field in (event_id, reference, amount)):
            raise ValueError
        if not (EVENT_ID.fullmatch(event_id) and REF.fullmatch(reference) and MONEY_TEXT.fullmatch(amount)):
            raise ValueError
        value = Decimal(amount)
        if value <= 0:
            raise ValueError
        return event_id, reference, value
    except (KeyError, ValueError) as exc:
        raise WebhookRejected("回调事件字段或金额无效。") from exc


@transaction.atomic
def process_mockpay_event(raw_body, signature, *, historical_at=None):
    try:
        event_id, reference, amount = verified_fields(raw_body, signature)
    except WebhookRejected:
        PAYMENT.labels("rejected").inc()
        raise
    event, _ = WebhookEvent.objects.get_or_create(event_id=event_id)
    if event.processed_at is not None:
        transaction.on_commit(PAYMENT.labels("duplicate").inc)
        return 200, "duplicate"
    match = Payment.objects.filter(provider_ref=reference).values_list("pk", "order_id").first()
    now = historical_at or timezone.now()
    if match is None:
        status, outcome = 404, "ignored"
    else:
        payment_id, order_id = match
        order, _ = _lock_order_and_listing(order_id)
        payment = Payment.objects.select_for_update().get(pk=payment_id)
        if payment.amount != amount:
            status, outcome = 400, "ignored"
        else:
            status, outcome = 200, settle_success(order, payment, now, historical_at is not None)
    event.outcome = outcome
    event.processed_at = now
    event.save(update_fields=["outcome", "processed_at"])
    transaction.on_commit(PAYMENT.labels(outcome if status == 200 else "rejected").inc)
    return status, outcome


def settle_success(order, payment, at, historical):
    fields = {"order_id": order.pk, "payment_id": payment.pk, "amount": f"{payment.amount:.2f}"}
    if order.state == Order.State.RESERVED and payment.state == Payment.State.PENDING:
        post_payment(order, payment.amount, occurred_at=at)
        payment.state = Payment.State.HELD
        record_order_event("payment.held", order.pk, fields, at=at, historical=historical)
    elif order.state == Order.State.CANCELLED and payment.state in (
        Payment.State.PENDING,
        Payment.State.FAILED,
    ):
        post_payment(order, payment.amount, occurred_at=at)
        post_refund(order, payment.amount, occurred_at=at)
        payment.state = Payment.State.REFUNDED
        payment.closed_at = at
        record_order_event(
            "payment.refunded", order.pk, {**fields, "reason": "late_payment"}, at=at, historical=historical
        )
    else:
        return "ignored"
    payment.paid_at = at
    payment.save(update_fields=["state", "paid_at", "closed_at"])
    return payment.state


def signed_success(payment, *, historical_at=None):
    body = json.dumps(
        {
            "event_id": f"evt_{uuid4().hex}",
            "type": "payment.succeeded",
            "payment_ref": payment.provider_ref,
            "amount": f"{payment.amount:.2f}",
        }
    ).encode()
    return process_mockpay_event(body, sign_mockpay(body), historical_at=historical_at)


@transaction.atomic
def simulate_success(order, actor):
    if not settings.DEMO_MODE:
        raise PermissionError
    payment, _ = start_payment(order, actor)
    _, outcome = signed_success(payment)
    if outcome != "held":
        raise OrderConflict("支付状态已变化，请刷新订单。")
    return Order.objects.get(pk=order.pk)
