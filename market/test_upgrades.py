from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from .models import Listing, Order
from .services import reserve_listing
from .tasks import expire_reservations
from .throttles import MarketplaceThrottle


class UpgradedApiTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model()
        cls.seller = users.objects.create_user("seller")
        cls.buyer = users.objects.create_user("buyer")
        cls.stranger = users.objects.create_user("stranger")
        cls.listing = Listing.objects.create(
            seller=cls.seller,
            title="二手键盘",
            description="面交",
            category="electronics",
            condition="good",
            price=150,
        )

    def setUp(self):
        cache.clear()

    def test_cache_hit_and_invalidation_after_reserve(self):
        self.assertEqual(self.client.get("/api/v1/listings/")["X-Shiji-Cache"], "miss")
        cached = self.client.get("/api/v1/listings/")
        self.assertEqual(cached["X-Shiji-Cache"], "hit")
        self.assertEqual(cached.json()["count"], 1)
        self.client.force_login(self.buyer)
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                f"/api/v1/listings/{self.listing.pk}/reserve/",
                {"version": 1},
                content_type="application/json",
            )
        self.assertEqual(response.status_code, 201)
        updated = self.client.get("/api/v1/listings/")
        self.assertEqual(updated["X-Shiji-Cache"], "miss")
        self.assertEqual(updated.json()["count"], 0)

    def test_drf_order_private_and_csrf(self):
        order, _ = reserve_listing(listing_id=self.listing.pk, buyer=self.buyer, version=1)
        self.client.force_login(self.stranger)
        url = f"/api/v1/orders/{order.pk}/"
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.post(url + "notes/", {"content": "Hi"}).status_code, 404)
        strict = Client(enforce_csrf_checks=True)
        strict.force_login(self.buyer)
        self.assertEqual(strict.post(url + "notes/", {"content": "Hi"}).status_code, 403)
        self.client.force_login(self.buyer)
        self.assertEqual(self.client.post(url + "notes/", {"content": "明天校门口见"}).status_code, 201)
        self.client.force_login(self.seller)
        self.assertEqual(self.client.get(url).json()["notes"][0]["content"], "明天校门口见")

    @override_settings(ORDER_TTL_HOURS=24)
    def test_expiry_task_only_changes_stale_order_and_is_idempotent(self):
        order, _ = reserve_listing(listing_id=self.listing.pk, buyer=self.buyer, version=1)
        self.assertEqual(expire_reservations(), 0)
        Order.objects.filter(pk=order.pk).update(created_at=timezone.now() - timedelta(hours=25))
        self.assertEqual(expire_reservations(), 1)
        self.assertEqual(expire_reservations(), 0)
        order.refresh_from_db()
        self.listing.refresh_from_db()
        self.assertEqual(order.state, "cancelled")
        self.assertIsNone(order.active_listing_id)
        self.assertEqual(self.listing.state, "on_sale")
        self.assertTrue(order.events.last().automated)

    def test_schema_is_served(self):
        result = self.client.get("/api/v1/schema/", HTTP_ACCEPT="application/vnd.oai.openapi+json")
        self.assertEqual(result.status_code, 200)
        self.assertIn("/api/v1/listings/", result.json()["paths"])

    def test_catalog_benchmark_keys_and_limit_are_demo_scoped(self):
        url = "/api/v1/listings/"
        first = {"HTTP_X_SHIJI_BENCH_RUN": "a" * 32}
        second = {"HTTP_X_SHIJI_BENCH_RUN": "b" * 32}
        with patch.dict(MarketplaceThrottle.THROTTLE_RATES, {"user": "1/min"}):
            self.assertEqual(self.client.get(url).status_code, 200)
            with self.settings(MARKET_BENCHMARK=True):
                self.assertEqual(self.client.get(url, **first)["X-Shiji-Cache"], "miss")
                self.assertEqual(self.client.get(url, **first)["X-Shiji-Cache"], "hit")
                self.assertEqual(self.client.get(url, **second)["X-Shiji-Cache"], "miss")
                self.assertEqual(self.client.get(url, HTTP_X_SHIJI_BENCH_RUN="invalid").status_code, 429)
            self.assertEqual(self.client.get(url, **first).status_code, 429)
