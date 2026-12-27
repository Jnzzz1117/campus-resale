from django.db import transaction
from django.db.models import F
from django.utils import timezone

from .demo import DEMO_USERS
from .ledger import fee_for, post_refund, post_release
from .live import invalidate_catalog, notify_order
from .models import Listing, Order, OrderEvent, Payment
from .outbox import record_order_event


class OrderConflict(Exception):
    pass


def create_market_listing(form, user):
    listing = form.save(commit=False)
    listing.seller = user
    listing.is_demo = user.username in DEMO_USERS.values()
    listing.save()
    invalidate_catalog()
    return listing


@transaction.atomic
def reserve_listing(*, listing_id, buyer, version):
    listing = Listing.objects.select_for_update().get(pk=listing_id)
    if listing.seller_id == buyer.pk:
        raise OrderConflict("你不能预订自己发布的商品。")
    existing = listing.orders.filter(state=Order.State.RESERVED, buyer=buyer).first()
    if existing:
        return existing, False
    updated = Listing.objects.filter(pk=listing_id, state=Listing.State.ON_SALE, version=version).update(
        state=Listing.State.RESERVED,
        version=F("version") + 1,
    )
    if not updated:
        raise OrderConflict("商品信息或状态已变化，请核对最新信息。")
    order = Order.objects.create(listing=listing, buyer=buyer, agreed_price=listing.price)
    OrderEvent.objects.create(order=order, actor=buyer, state=Order.State.RESERVED)
    invalidate_catalog()
    return order, True


def _lock_order_and_listing(order_id):
    listing_id = Order.objects.values_list("listing_id", flat=True).get(pk=order_id)
    listing = Listing.objects.select_for_update().get(pk=listing_id)
    return Order.objects.select_for_update().get(pk=order_id), listing


@transaction.atomic
def change_order(*, order_id, actor, action, historical_at=None):
    order, listing = _lock_order_and_listing(order_id)
    is_seller = listing.seller_id == actor.pk
    if not (is_seller or order.buyer_id == actor.pk):
        raise PermissionError
    if action == "complete":
        if not is_seller:
            raise PermissionError
        order_state, listing_state = Order.State.COMPLETED, Listing.State.SOLD
    elif action == "cancel":
        order_state, listing_state = Order.State.CANCELLED, Listing.State.ON_SALE
    else:
        raise ValueError("Unknown order action")

    if order.state == order_state:
        return order, False
    if order.state != Order.State.RESERVED:
        raise OrderConflict("订单已结束，无法更改状态。")
    payment = Payment.objects.select_for_update().filter(order=order).first()
    if action == "complete" and (payment is None or payment.state != Payment.State.HELD):
        raise OrderConflict("买家尚未完成支付，暂时不能确认交接。")
    return _close_order(
        order,
        actor,
        order_state,
        listing_state,
        payment=payment,
        historical_at=historical_at,
    ), True


def _close_order(
    order,
    actor,
    order_state,
    listing_state,
    *,
    payment,
    automated=False,
    historical_at=None,
):
    updated = Listing.objects.filter(
        pk=order.listing_id,
        state=Listing.State.RESERVED,
    ).update(state=listing_state, version=F("version") + 1)
    if not updated:
        raise OrderConflict("商品状态已经变化，请重新打开订单。")
    order.state = order_state
    order.closed_at = historical_at or timezone.now()
    order.save(update_fields=["state", "closed_at"])
    OrderEvent.objects.create(order=order, actor=actor, state=order_state, automated=automated)
    close_payment(order, payment, historical=historical_at is not None, automated=automated)
    invalidate_catalog()
    return order


def close_payment(order, payment, *, historical, automated):
    at = order.closed_at
    refunded = False
    if payment is not None:
        fields = {"order_id": order.pk, "payment_id": payment.pk, "amount": f"{payment.amount:.2f}"}
        if order.state == Order.State.COMPLETED:
            seller_id = order.listing.seller_id
            fee = fee_for(payment.amount)
            post_release(order, payment.amount, seller_id, occurred_at=at)
            payment.state = Payment.State.RELEASED
            record_order_event(
                "payment.released",
                order.pk,
                {
                    **fields,
                    "fee": f"{fee:.2f}",
                    "seller_net": f"{payment.amount - fee:.2f}",
                    "seller_id": seller_id,
                },
                at=at,
                historical=historical,
            )
        elif payment.state == Payment.State.HELD:
            post_refund(order, payment.amount, occurred_at=at)
            payment.state = Payment.State.REFUNDED
            refunded = True
            record_order_event(
                "payment.refunded",
                order.pk,
                {**fields, "reason": "cancellation"},
                at=at,
                historical=historical,
            )
        elif payment.state == Payment.State.PENDING:
            payment.state = Payment.State.FAILED
        payment.closed_at = at
        payment.save(update_fields=["state", "closed_at"])
    if order.state == Order.State.CANCELLED:
        record_order_event(
            "order.cancelled",
            order.pk,
            {"order_id": order.pk, "refunded": refunded, "automated": automated},
            at=at,
            historical=historical,
        )


@transaction.atomic
def expire_order(order_id, cutoff):
    try:
        order, listing = _lock_order_and_listing(order_id)
    except Order.DoesNotExist:
        return False
    if order.state != Order.State.RESERVED or order.created_at > cutoff:
        return False
    payment = Payment.objects.select_for_update().filter(order=order).first()
    if payment is not None and payment.state == Payment.State.HELD:
        return False
    _close_order(
        order,
        listing.seller,
        Order.State.CANCELLED,
        Listing.State.ON_SALE,
        payment=payment,
        automated=True,
    )
    return True


@transaction.atomic
def add_order_note(*, order_id, actor, content):
    order = Order.objects.select_for_update().get(pk=order_id)
    if order.buyer_id != actor.pk and order.listing.seller_id != actor.pk:
        raise PermissionError
    if order.state != Order.State.RESERVED:
        raise OrderConflict("订单已结束，留言已关闭。")
    if not 1 <= len(content.strip()) <= 300:
        raise ValueError("留言长度为 1 至 300 字。")
    note = order.notes.create(author=actor, content=content.strip())
    notify_order(order.pk)
    return note


def set_listing_visibility(*, listing_id, seller, version, show):
    old = Listing.State.OFFLINE if show else Listing.State.ON_SALE
    new = Listing.State.ON_SALE if show else Listing.State.OFFLINE
    changed = Listing.objects.filter(pk=listing_id, seller=seller, state=old, version=version).update(
        state=new,
        version=F("version") + 1,
    )
    if changed:
        invalidate_catalog()
    return changed
