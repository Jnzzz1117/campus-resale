import json
from copy import deepcopy
from time import sleep
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import Client, TransactionTestCase, override_settings
from redis.exceptions import RedisError

from .models import Listing, SellingDraft
from .sell_model import ModelUnavailable
from .test_selling import tool_call

STREAM = "/api/v1/seller/drafts/stream/"
SYNC = "/api/v1/seller/drafts/"
BODY = {"description": "头戴式蓝牙耳机，成色良好，图书馆交接。"}
FIELDS = {
    "title": "头戴式蓝牙耳机",
    "category": "electronics",
    "condition": "good",
    "description": BODY["description"],
    "next_step": "compare",
}


def analyze(*args):
    return deepcopy(FIELDS)


def tools(context, permitted, run):
    used = ["check_policy", "search_similar_sales", "check_duplicate"]
    for name in used:
        if name in permitted:
            run(name)
    return used


def optional_tools(context, permitted, run):
    used = ["get_market_stats", "list_active_competition"]
    for name in used:
        if name in permitted:
            run(name)
    return used


def read_events(response):
    chunks = b"".join(response.streaming_content).decode()
    return [
        (event.removeprefix("event: "), json.loads(data.removeprefix("data: ")))
        for event, data in (item.splitlines() for item in chunks.split("\n\n") if item.startswith("event: "))
    ]


@override_settings(SELL_TOOL_CALLING=True, SELL_PRICING_MODE="tfidf")
class DraftStreamTests(TransactionTestCase):
    def setUp(self):
        self.owner = get_user_model().objects.create_user(username="stream-seller")
        self.client.force_login(self.owner)
        cache.clear()
        self.addCleanup(cache.clear)

    def test_success_stream_reports_actual_tool_order_and_persisted_draft(self):
        with (
            patch("market.sell_agent.analyze_item", side_effect=analyze),
            patch("market.sell_agent.choose_marketplace_tools", side_effect=tools),
            patch("market.sell_agent.choose_optional_tools", side_effect=optional_tools),
        ):
            response = self.client.post(
                STREAM, BODY, content_type="application/json", HTTP_ACCEPT="text/event-stream"
            )
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response["Content-Type"], "text/event-stream; charset=utf-8")
            self.assertIn("no-cache", response["Cache-Control"])
            self.assertEqual(response["X-Accel-Buffering"], "no")
            events = read_events(response)
        self.assertEqual(
            [name for name, _ in events], ["stage", "tool", "tool", "tool", "tool", "tool", "draft", "done"]
        )
        self.assertEqual(events[0][1]["engine"], "model")
        self.assertEqual(
            [data["name"] for name, data in events if name == "tool"],
            [
                "check_policy",
                "search_similar_sales",
                "check_duplicate",
                "get_market_stats",
                "list_active_competition",
            ],
        )
        self.assertTrue(all(data["ok"] for name, data in events if name == "tool"))
        draft = self.owner.selling_drafts.get()
        self.assertEqual(events[-2][1]["id"], draft.pk)
        self.assertTrue(events[-1][1]["ok"])
        self.assertFalse(Listing.objects.exists())

    def test_optional_tool_timeout_keeps_core_stream_and_model_draft(self):
        core = ["check_policy", "search_similar_sales", "check_duplicate"]
        with (
            patch("market.sell_agent.analyze_item", side_effect=analyze),
            patch(
                "market.sell_model._read_json",
                side_effect=[*(tool_call(name) for name in core), TimeoutError()],
            ),
        ):
            events = read_events(self.client.post(STREAM, BODY, content_type="application/json"))
        self.assertEqual([name for name, _ in events], ["stage", "tool", "tool", "tool", "draft", "done"])
        self.assertEqual([data["name"] for name, data in events if name == "tool"], core)
        self.assertEqual(events[-2][1]["engine"], "model")
        self.assertTrue(events[-1][1]["ok"])
        draft = self.owner.selling_drafts.get()
        self.assertEqual(draft.analysis["tool_calls"], core)
        self.assertNotIn("competition", draft.analysis)

    def test_unavailable_model_produces_rule_draft_and_no_fabricated_tools(self):
        with patch("market.sell_agent.analyze_item", side_effect=ModelUnavailable):
            events = read_events(self.client.post(STREAM, BODY, content_type="application/json"))
        self.assertEqual([name for name, _ in events], ["stage", "draft", "done"])
        self.assertEqual(events[0][1]["engine"], "fallback")
        self.assertEqual(events[1][1]["engine"], "fallback")
        self.assertTrue(events[2][1]["ok"])

    def test_stream_and_sync_use_the_same_draft_analysis(self):
        with (
            patch("market.sell_agent.analyze_item", side_effect=analyze),
            patch("market.sell_agent.choose_marketplace_tools", side_effect=tools),
            patch("market.sell_agent.choose_optional_tools", side_effect=optional_tools),
        ):
            content = self.client.post(SYNC, BODY, content_type="application/json").json()
            events = read_events(self.client.post(STREAM, BODY, content_type="application/json"))
        draft = SellingDraft.objects.get(pk=events[-2][1]["id"])
        content["analysis"]["events"][0].pop("ms")
        draft.analysis["events"][0].pop("ms")
        self.assertEqual(draft.engine, content["engine"])
        self.assertEqual(draft.fields, content["fields"])
        self.assertEqual(draft.analysis, content["analysis"])

    def test_invalid_or_guest_request_is_plain_json(self):
        unauthorized = Client().post(
            STREAM, BODY, content_type="application/json", HTTP_ACCEPT="text/event-stream"
        )
        self.assertIn(unauthorized.status_code, (401, 403))
        self.assertFalse(unauthorized.streaming)
        self.assertEqual(unauthorized["Content-Type"], "application/json")
        bad_form = self.client.post(STREAM, {}, content_type="application/json")
        self.assertEqual(bad_form.status_code, 400)
        self.assertFalse(bad_form.streaming)

    def test_csrf_and_method_are_checked_before_starting_stream(self):
        checked = Client(enforce_csrf_checks=True)
        checked.force_login(self.owner)
        self.assertEqual(checked.post(STREAM, BODY, content_type="application/json").status_code, 403)
        self.assertEqual(self.client.get(STREAM).status_code, 405)

    @override_settings(DEMO_MODE=False)
    def test_non_demo_example_is_a_404_json_response(self):
        response = self.client.post(STREAM, {"mode": "example"}, content_type="application/json")
        self.assertEqual(response.status_code, 404)
        self.assertFalse(response.streaming)

    def test_stream_and_sync_share_user_throttle(self):
        for _ in range(10):
            self.assertEqual(self.client.post(STREAM, {}, content_type="application/json").status_code, 400)
        response = self.client.post(SYNC, BODY, content_type="application/json")
        self.assertEqual(response.status_code, 429)
        self.assertFalse(response.streaming)
        self.assertIn("detail", response.json())

    def test_redis_failure_is_503_json(self):
        with patch("market.throttles.DraftCreateThrottle.cache.get", side_effect=RedisError):
            response = self.client.post(
                STREAM, BODY, content_type="application/json", HTTP_ACCEPT="text/event-stream"
            )
        self.assertEqual(response.status_code, 503)
        self.assertFalse(response.streaming)

    def test_error_after_start_is_followed_by_done_and_heartbeat_is_sent(self):
        def fail(*args, **kwargs):
            sleep(0.04)
            raise RuntimeError("input details are omitted from logs")

        with (
            patch("market.sell_stream.HEARTBEAT_SECONDS", 0.01),
            patch("market.sell_stream.start_draft", side_effect=fail),
        ):
            response = self.client.post(
                STREAM, BODY, content_type="application/json", HTTP_ACCEPT="text/event-stream"
            )
            iterator = iter(response.streaming_content)
            self.assertEqual(next(iterator), b": ping\n\n")
            remaining = b"".join(iterator).decode()
        self.assertIn("event: error\n", remaining)
        self.assertIn('event: done\ndata: {"ok":false', remaining)
        self.assertFalse(SellingDraft.objects.exists())
