import json
import re
from decimal import Decimal
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.utils import timezone
from prometheus_client import REGISTRY

from .models import Listing, OutboxEvent
from .observability import JsonLogFormatter
from .outbox import emit, relay_once
from .payments import WebhookRejected, process_mockpay_event, sign_mockpay, start_payment
from .services import reserve_listing
from .tasks import reconcile_ledger_task


def sample(name, **labels):
    return REGISTRY.get_sample_value(f"shiji_{name}", labels) or 0


class RequestTelemetryTests(TestCase):
    def test_valid_request_id_is_propagated(self):
        for supplied in (uuid4().hex, str(uuid4())):
            with self.subTest(supplied=supplied):
                result = self.client.get("/api/v1/health/", HTTP_X_REQUEST_ID=supplied)
                self.assertEqual(result["X-Request-ID"], supplied)

    def test_invalid_request_id_is_replaced(self):
        result = self.client.get("/api/v1/health/", HTTP_X_REQUEST_ID="bad-id")
        self.assertRegex(result["X-Request-ID"], "^[0-9a-f]{32}$")

    def test_resolver_name_and_duration_are_bounded(self):
        labels = {"method": "GET", "view": "api-listing-detail", "status": "404"}
        before = sample("http_requests_total", **labels)
        count = sample("http_request_duration_seconds_count", method="GET", view="api-listing-detail")
        for route in ("/api/v1/listings/999921/", "/metrics/"):
            self.client.get(route)
        self.assertEqual(sample("http_requests_total", **labels), before + 1)
        self.assertEqual(
            sample("http_request_duration_seconds_count", method="GET", view="api-listing-detail"), count + 1
        )

    def test_unknown_route_and_nonstandard_method_have_bounded_labels(self):
        labels = {"method": "OTHER", "view": "unmatched", "status": "404"}
        before = sample("http_requests_total", **labels)
        self.assertEqual(self.client.generic("BREW", "/this-route-is-not-mapped/").status_code, 404)
        self.assertEqual(sample("http_requests_total", **labels), before + 1)

    def test_exposition_skips_own_requests(self):
        self.client.get("/api/v1/health/")
        first = self.client.get("/metrics/")
        second = self.client.get("/metrics/")
        self.assertTrue(first["Content-Type"].startswith("text/plain; version=0.0.4"))
        extractor = rb"shiji_http_requests_total\{[^}]+\}\s+[\d.e+-]+"
        self.assertEqual(re.findall(extractor, first.content), re.findall(extractor, second.content))
        self.assertIn(b"shiji_http_requests_total", first.content)

    @override_settings(MARKET_METRICS=False)
    def test_disabled_exposition_returns_404(self):
        self.assertEqual(self.client.get("/metrics/").status_code, 404)

    @override_settings(MARKET_METRICS_TOKEN="example-test-token")
    def test_metrics_bearer_get_only(self):
        self.assertEqual(self.client.get("/metrics/").status_code, 403)
        self.assertEqual(
            self.client.get("/metrics/", HTTP_AUTHORIZATION="Bearer wrong").status_code,
            403,
        )
        self.assertEqual(
            self.client.get("/metrics/", HTTP_AUTHORIZATION="Bearer example-test-token").status_code,
            200,
        )
        self.assertEqual(
            self.client.post("/metrics/", HTTP_AUTHORIZATION="Bearer example-test-token").status_code, 405
        )

    def test_access_log_is_json_with_request_id(self):
        key = uuid4().hex
        with self.assertLogs("market.access", level="INFO") as report:
            self.client.get("/api/v1/health/", HTTP_X_REQUEST_ID=key)
        event = json.loads(JsonLogFormatter().format(report.records[0]))
        self.assertEqual((event["request_id"], event["path"], event["status"]), (key, "/api/v1/health/", 200))
        self.assertIsInstance(event["duration_ms"], float)


class BusinessTelemetryTests(TestCase):
    def setUp(self):
        cache.clear()

    def test_catalog_metrics_match_reported_hit_and_miss(self):
        before = {value: sample("catalog_cache_total", result=value) for value in ("hit", "miss")}
        for value in ("miss", "hit"):
            response = self.client.get("/api/v1/listings/")
            self.assertEqual(response["X-Shiji-Cache"], value)
            self.assertEqual(sample("catalog_cache_total", result=value), before[value] + 1)

    def test_committed_payment_and_journal_are_counted_once(self):
        users = get_user_model()
        seller, buyer = (users.objects.create_user(name) for name in ("metrics-seller", "metrics-buyer"))
        item = Listing.objects.create(
            seller=seller,
            title="指标演示",
            price=Decimal("10.00"),
            category="books",
            condition="good",
        )
        order = reserve_listing(listing_id=item.pk, buyer=buyer, version=1)[0]
        payment = start_payment(order, buyer)[0]
        data = json.dumps(
            {
                "event_id": "evt_a1",
                "type": "payment.succeeded",
                "payment_ref": payment.provider_ref,
                "amount": "10.00",
            }
        ).encode()
        baseline = sample("ledger_journals_total", kind="payment")
        paid = sample("payment_events_total", outcome="held")
        duplicate = sample("payment_events_total", outcome="duplicate")
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(process_mockpay_event(data, sign_mockpay(data)), (200, "held"))
            self.assertEqual(process_mockpay_event(data, sign_mockpay(data)), (200, "duplicate"))
        self.assertEqual(sample("ledger_journals_total", kind="payment"), baseline + 1)
        self.assertEqual(sample("payment_events_total", outcome="held"), paid + 1)
        self.assertEqual(sample("payment_events_total", outcome="duplicate"), duplicate + 1)

    def test_rejected_webhook_is_counted_without_writes(self):
        starting = sample("payment_events_total", outcome="rejected")
        with self.assertRaises(WebhookRejected):
            process_mockpay_event(b"{}", "wrong")
        self.assertEqual(sample("payment_events_total", outcome="rejected"), starting + 1)

    def test_outbox_counters_and_gauges_after_relay(self):
        emit(
            "order.cancelled",
            aggregate_type="order",
            aggregate_id=1,
            payload={"order_id": 1},
            dedupe_key="metrics:cancelled",
        )
        OutboxEvent.objects.create(
            topic="order.cancelled",
            aggregate_type="order",
            aggregate_id=2,
            payload={"order_id": 2},
            dedupe_key="metrics:dead",
            dead_at=timezone.now(),
        )
        before = sample("outbox_published_total", topic="order.cancelled")
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(relay_once(), 1)
        self.assertEqual(sample("outbox_published_total", topic="order.cancelled"), before + 1)
        self.assertEqual(sample("outbox_backlog"), 0)
        self.assertEqual(sample("outbox_dead_letters"), 1)

    def test_reconciliation_records_success_and_timestamp(self):
        self.assertTrue(reconcile_ledger_task()["ok"])
        self.assertEqual(sample("reconcile_ok"), 1)
        self.assertGreater(sample("reconcile_last_run_timestamp_seconds"), 0)
