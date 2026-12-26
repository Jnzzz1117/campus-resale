"""Shared order visibility, catalog cache invalidation and live events."""
import logging
from uuid import uuid4

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.core.cache import cache
from django.db import transaction
from django.db.models import Q
from redis.exceptions import RedisError

from .models import Order

logger = logging.getLogger(__name__)
CATALOG_GENERATION = "catalog:generation"


def participating_orders(user):
    return Order.objects.filter(Q(buyer=user) | Q(listing__seller=user))


def invalidate_catalog():
    def bump():
        try:
            cache.set(CATALOG_GENERATION, uuid4().hex, timeout=None)
        except (RedisError, OSError) as exc:
            logger.warning("catalog cache invalidation unavailable: %s", type(exc).__name__)
    transaction.on_commit(bump)


def order_group(order_id):
    return f"orders.{order_id}"


def notify_order(order_id):
    def notify():
        try:
            layer = get_channel_layer()
            if layer:
                async_to_sync(layer.group_send)(
                    order_group(order_id), {"type": "order.changed", "order": order_id},
                )
        except (RedisError, OSError) as exc:
            logger.warning("live order event unavailable: %s", type(exc).__name__)
    transaction.on_commit(notify)
