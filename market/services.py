from django.db import transaction
from django.db.models import F
from django.utils import timezone

from .demo import DEMO_USERS
from .live import invalidate_catalog, notify_order
from .models import Listing, Order, OrderEvent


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
def change_order(*, order_id, actor, action):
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
    return _close_order(order, actor, order_state, listing_state), True


def _close_order(order, actor, order_state, listing_state, *, automated=False):
    updated = Listing.objects.filter(
        pk=order.listing_id,
        state=Listing.State.RESERVED,
    ).update(state=listing_state, version=F("version") + 1)
    if not updated:
        raise OrderConflict("商品状态已经变化，请重新打开订单。")
    order.state = order_state
    order.closed_at = timezone.now()
    order.save(update_fields=["state", "closed_at"])
    OrderEvent.objects.create(order=order, actor=actor, state=order_state, automated=automated)
    invalidate_catalog()
    notify_order(order.pk)
    return order


@transaction.atomic
def expire_order(order_id, cutoff):
    try:
        order, listing = _lock_order_and_listing(order_id)
    except Order.DoesNotExist:
        return False
    if order.state != Order.State.RESERVED or order.created_at > cutoff:
        return False
    _close_order(order, listing.seller, Order.State.CANCELLED, Listing.State.ON_SALE, automated=True)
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
