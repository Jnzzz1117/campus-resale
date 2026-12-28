import json
from contextlib import contextmanager
from decimal import Decimal
from io import BytesIO, StringIO
from threading import Event
from unittest.mock import Mock, patch
from urllib.error import URLError

from django.core.cache import cache
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase, override_settings
from prometheus_client import REGISTRY
from redis.exceptions import RedisError

from market.embeddings import COOLDOWN_KEY, DIMENSION, EmbeddingUnavailable, embed_texts
from market.pricing import estimate_price

QUERY = {"title": "头戴式蓝牙耳机", "category": "electronics", "condition": "good", "demo": True}
FIRST = [1.0, *([0.0] * (DIMENSION - 1))]
SECOND = [0.0, 1.0, *([0.0] * (DIMENSION - 2))]


def sample(name, **labels):
    return REGISTRY.get_sample_value(f"shiji_{name}", labels) or 0


@contextmanager
def response(rows):
    data = {"data": [{"index": index, "embedding": value} for index, value in enumerate(rows)]}
    opener = Mock()
    opener.open.return_value = BytesIO(json.dumps(data).encode())
    with patch("market.embeddings.build_opener", return_value=opener):
        yield opener


class EmbeddingTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)

    def test_cold_and_warm_cache_count_each_text_but_one_model_request(self):
        before_hit = sample("embedding_cache_total", result="hit")
        before_miss = sample("embedding_cache_total", result="miss")
        before_request = sample("embedding_requests_total", outcome="ok")
        with response([FIRST, SECOND]) as opener:
            self.assertEqual(embed_texts(["冷门查询甲", "冷门查询乙", "冷门查询甲"]), [FIRST, SECOND, FIRST])
            self.assertEqual(embed_texts(["冷门查询乙", "冷门查询甲"]), [SECOND, FIRST])
        opener.open.assert_called_once()
        self.assertEqual(sample("embedding_cache_total", result="hit") - before_hit, 2)
        self.assertEqual(sample("embedding_cache_total", result="miss") - before_miss, 3)
        self.assertEqual(sample("embedding_requests_total", outcome="ok") - before_request, 1)

    def test_no_backend_call_for_empty_input(self):
        with patch("market.embeddings.build_opener") as opener:
            self.assertEqual(embed_texts([]), [])
        opener.assert_not_called()

    def test_requests_are_batched_at_most_64(self):
        def vectors(batch):
            return [FIRST for _ in batch]

        with patch("market.embeddings.request_batch", side_effect=vectors) as request:
            self.assertEqual(len(embed_texts([f"标题{i}" for i in range(137)])), 137)
        self.assertEqual([len(call.args[0]) for call in request.call_args_list], [64, 64, 9])

    def test_invalid_count_dimension_nan_and_zero_are_rejected(self):
        for rows in ([], [[1.0]], [[float("nan"), *FIRST[1:]]], [[0.0] * DIMENSION]):
            cache.delete(COOLDOWN_KEY)
            with self.subTest(rows=len(rows)), response(rows), self.assertRaises(EmbeddingUnavailable):
                embed_texts(["异常结果"])

    def test_redis_failure_still_uses_model(self):
        before = sample("embedding_cache_total", result="unavailable")
        with patch("market.embeddings.cache.get_many", side_effect=RedisError), response([FIRST]):
            self.assertEqual(embed_texts(["缓存故障"]), [FIRST])
        self.assertEqual(sample("embedding_cache_total", result="unavailable") - before, 1)

    def test_private_service_connection_failure_is_counted(self):
        before = sample("embedding_requests_total", outcome="error")
        opener = Mock()
        opener.open.side_effect = URLError("unavailable")
        with (
            patch("market.embeddings.build_opener", return_value=opener),
            self.assertRaises(EmbeddingUnavailable),
        ):
            embed_texts(["网络故障"])
        self.assertEqual(sample("embedding_requests_total", outcome="error") - before, 1)

    def test_cooldown_skips_http_until_marker_expires(self):
        now = 1_000
        with patch("django.core.cache.backends.locmem.time.time", side_effect=lambda: now):
            with patch("market.embeddings.request_batch", side_effect=EmbeddingUnavailable) as request:
                for _ in range(2):
                    with self.assertRaises(EmbeddingUnavailable):
                        embed_texts(["故障向量"])
                request.assert_called_once_with(["故障向量"])
            now += 31
            with response([FIRST]) as opener:
                self.assertEqual(embed_texts(["故障向量"]), [FIRST])
            opener.open.assert_called_once()

    def test_cached_vectors_are_served_during_cooldown(self):
        with response([FIRST]):
            self.assertEqual(embed_texts(["向量已缓存"]), [FIRST])
        cache.set(COOLDOWN_KEY, True, 30)
        with patch("market.embeddings.build_opener") as opener:
            self.assertEqual(embed_texts(["向量已缓存"]), [FIRST])
        opener.assert_not_called()
        self.assertTrue(cache.get(COOLDOWN_KEY))

    def test_success_clears_cooldown_written_midrequest(self):
        def request(_):
            cache.set(COOLDOWN_KEY, True, 30)
            return [FIRST]

        with patch("market.embeddings.request_batch", side_effect=request):
            self.assertEqual(embed_texts(["服务恢复"]), [FIRST])
        self.assertIsNone(cache.get(COOLDOWN_KEY))

    @override_settings(SELL_EMBED_TIMEOUT=0.05)
    def test_request_budget_includes_stalled_lookup(self):
        release = Event()
        started = Event()

        def stalled(*args, **kwargs):
            started.set()
            release.wait(2)
            raise URLError("stalled")

        try:
            with patch("market.embeddings.read_vectors", side_effect=stalled):
                with self.assertRaisesRegex(EmbeddingUnavailable, "TimeoutError"):
                    embed_texts(["服务名解析阻塞"])
            self.assertTrue(started.is_set())
            self.assertTrue(cache.get(COOLDOWN_KEY))
        finally:
            release.set()


class PricingRecallTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo", stdout=StringIO())

    def test_semantic_recall_finds_products_without_lexical_match(self):
        def vectors(texts):
            return [FIRST, *(FIRST if "耳机" in name else SECOND for name in texts[1:])]

        with patch("market.pricing.embed_texts", side_effect=vectors):
            query = {**QUERY, "title": "包耳无线耳麦"}
            lexical = estimate_price(**query, mode="tfidf")
            hybrid = estimate_price(**query, mode="hybrid")
        self.assertIsNone(lexical["suggestion"])
        self.assertEqual(hybrid["suggestion"], Decimal("128.00"))
        self.assertEqual(len(hybrid["samples"]), 5)
        self.assertTrue(all("耳机" in sample["title"] for sample in hybrid["samples"]))

    @override_settings(SELL_PRICING_MODE="hybrid")
    def test_hybrid_recovers_after_the_outage_marker_is_cleared(self):
        cache.clear()
        self.addCleanup(cache.clear)
        with patch("market.embeddings.request_batch", side_effect=EmbeddingUnavailable) as request:
            first = estimate_price(**QUERY)
            second = estimate_price(**QUERY)
        self.assertEqual(first, second)
        self.assertEqual(first["mode"], "tfidf-fallback")
        request.assert_called_once()
        self.assertTrue(cache.get(COOLDOWN_KEY))
        cache.delete(COOLDOWN_KEY)

        def vectors(texts):
            return [FIRST if "耳机" in name else SECOND for name in texts]

        with patch("market.embeddings.request_batch", side_effect=vectors):
            self.assertEqual(estimate_price(**QUERY)["mode"], "hybrid")
        self.assertIsNone(cache.get(COOLDOWN_KEY))

    def test_lexical_weight_changes_hybrid_order(self):
        def vectors(texts):
            return [FIRST, *(SECOND if "耳机" in name else FIRST for name in texts[1:])]

        with patch("market.pricing.embed_texts", side_effect=vectors):
            semantic = estimate_price(**QUERY, mode="hybrid", lexical_weight=0)
            lexical = estimate_price(**QUERY, mode="hybrid", lexical_weight=1)
        self.assertIn("相机", semantic["samples"][0]["title"])
        self.assertIn("耳机", lexical["samples"][0]["title"])

    def test_semantic_threshold_and_minimum_quote_count(self):
        def vectors(texts):
            return [FIRST, FIRST, FIRST, *([SECOND] * (len(texts) - 3))]

        with patch("market.pricing.embed_texts", side_effect=vectors):
            result = estimate_price(**QUERY, mode="embedding")
        self.assertEqual(len(result["samples"]), 2)
        self.assertIsNone(result["suggestion"])

    def test_backend_exception_and_timeout_preserve_legacy_result(self):
        expected = estimate_price(**QUERY, mode="tfidf")
        before = sample("pricing_recalls_total", mode="tfidf-fallback")
        for error in (EmbeddingUnavailable, TimeoutError):
            with patch("market.pricing.embed_texts", side_effect=error):
                result = estimate_price(**QUERY, mode="hybrid")
            self.assertEqual(result, {**expected, "mode": "tfidf-fallback"})
        self.assertEqual(sample("pricing_recalls_total", mode="tfidf-fallback") - before, 2)

    @override_settings(SELL_PRICING_MODE="hybrid")
    def test_invalid_http_vectors_use_tfidf_fallback(self):
        cache.clear()
        self.addCleanup(cache.clear)
        with response([FIRST]):
            result = estimate_price(**QUERY)
        self.assertEqual(result["mode"], "tfidf-fallback")
        self.assertEqual(result["suggestion"], Decimal("128.00"))

    @override_settings(SELL_PRICING_MODE="tfidf")
    def test_existing_api_keys_and_exact_demo_quote(self):
        request = {key: value for key, value in QUERY.items() if key != "demo"}
        result = self.client.get("/api/v1/pricing/", {**request, "sample": "demo"})
        self.assertEqual(result.status_code, 200)
        data = result.json()
        self.assertTrue(
            {"samples", "suggestion", "candidates", "low", "high", "days", "minimum", "demo"} <= data.keys()
        )
        self.assertEqual(data["mode"], "tfidf")
        self.assertEqual(data["suggestion"], "128.00")
        self.assertEqual(
            sorted(item["price"] for item in data["samples"]),
            ["109.00", "128.00", "145.00", "159.00", "95.00"],
        )
