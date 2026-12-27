import asyncio
from decimal import Decimal
from io import StringIO
from unittest.mock import patch

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase, TransactionTestCase

from .live import order_group
from .models import DailyMetrics, Listing, OutboxDelivery, OutboxEvent
from .outbox import CONSUMERS, daily_metrics, emit, relay_once
from .payments import signed_success, start_payment
from .services import change_order, reserve_listing


class OutboxTransactionGuardTests(TransactionTestCase):
    def test_emit_requires_transaction(self):
        with self.assertRaises(RuntimeError):
            emit("order.cancelled", aggregate_type="order", aggregate_id=1, payload={}, dedupe_key="guard")


class OutboxRelayTests(TestCase):
    def make_paid_order(self):
        users = get_user_model()
        self.seller = users.objects.create_user("relay-seller")
        self.buyer = users.objects.create_user("relay-buyer")
        listing = Listing.objects.create(
            seller=self.seller,
            title="消息商品",
            price="128.00",
            category="books",
            condition="good",
        )
        order, _ = reserve_listing(listing_id=listing.pk, buyer=self.buyer, version=1)
        signed_success(start_payment(order, self.buyer)[0])
        return order

    def test_rollback_does_not_keep_cancellation_event(self):
        order = self.make_paid_order()
        with patch("market.services.OrderEvent.objects.create", side_effect=RuntimeError("rollback")):
            with self.assertRaises(RuntimeError):
                change_order(order_id=order.pk, actor=self.buyer, action="cancel")
        self.assertFalse(OutboxEvent.objects.filter(topic="order.cancelled").exists())
        self.assertFalse(OutboxEvent.objects.filter(topic="payment.refunded").exists())
        order.refresh_from_db()
        self.assertEqual(order.state, "reserved")

    def test_duplicate_event_keeps_original_payload(self):
        order = self.make_paid_order()
        event = OutboxEvent.objects.get()
        again = emit(
            event.topic,
            aggregate_type="order",
            aggregate_id=order.pk,
            payload={},
            dedupe_key=event.dedupe_key,
        )
        self.assertEqual(again.pk, event.pk)
        self.assertEqual(again.payload, event.payload)
        self.assertEqual(OutboxEvent.objects.count(), 1)

    def test_relay_delivers_websocket_and_metrics_once(self):
        order = self.make_paid_order()
        layer = get_channel_layer()
        channel = async_to_sync(layer.new_channel)()
        async_to_sync(layer.group_add)(order_group(order.pk), channel)
        self.assertEqual(relay_once(), 1)

        async def receive():
            return await asyncio.wait_for(layer.receive(channel), timeout=2)

        self.assertEqual(async_to_sync(receive)(), {"type": "order.changed", "order": order.pk})
        row = DailyMetrics.objects.get()
        self.assertEqual((row.paid_count, row.paid_total), (1, Decimal("128.00")))
        self.assertIsNotNone(OutboxEvent.objects.get().published_at)
        self.assertEqual(OutboxDelivery.objects.count(), 2)
        self.assertEqual(relay_once(), 0)
        self.assertEqual(DailyMetrics.objects.get().paid_count, 1)
        self.assertEqual(OutboxDelivery.objects.count(), 2)

    def test_failed_metrics_run_rolls_back_and_retries_without_resending(self):
        self.make_paid_order()

        def fail_after_db_write(event):
            daily_metrics(event)
            raise RuntimeError("metrics transient")

        with patch.dict(CONSUMERS, {"daily_metrics": fail_after_db_write}):
            self.assertEqual(relay_once(), 0)
        event = OutboxEvent.objects.get()
        self.assertEqual(event.attempts, 1)
        self.assertIn("metrics transient", event.last_error)
        self.assertIsNone(event.published_at)
        self.assertFalse(DailyMetrics.objects.exists())
        self.assertEqual(list(event.deliveries.values_list("consumer", flat=True)), ["ws_notify"])
        self.assertEqual(relay_once(), 1)
        self.assertEqual(DailyMetrics.objects.get().paid_count, 1)
        self.assertEqual(OutboxDelivery.objects.count(), 2)

    def test_fifth_failure_becomes_dead_letter_and_is_not_retried(self):
        self.make_paid_order()

        def fail(event):
            raise RuntimeError("not available")

        with patch.dict(CONSUMERS, {"ws_notify": fail}):
            for _ in range(7):
                self.assertEqual(relay_once(), 0)
        event = OutboxEvent.objects.get()
        self.assertEqual(event.attempts, 5)
        self.assertIsNotNone(event.dead_at)
        self.assertFalse(event.deliveries.exists())
        self.assertFalse(DailyMetrics.objects.exists())

    def test_process_command_publishes_backlog_and_reports_stats(self):
        order = self.make_paid_order()
        change_order(order_id=order.pk, actor=self.seller, action="complete")
        stdout = StringIO()
        call_command("process_outbox", stdout=stdout)
        self.assertIn("Published: 2; retryable failures: 0; dead letters: 0", stdout.getvalue())
        self.assertFalse(OutboxEvent.objects.filter(published_at__isnull=True).exists())
        row = DailyMetrics.objects.get()
        self.assertEqual((row.released_count, row.fee_total), (1, Decimal("6.40")))
