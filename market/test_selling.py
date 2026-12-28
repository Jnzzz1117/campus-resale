import json
import tempfile
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile, TemporaryUploadedFile
from django.core.management import call_command
from django.db import DatabaseError
from django.test import Client, TestCase, override_settings

from .models import Listing, SellingDraft
from .sell_model import ModelUnavailable


@override_settings(DEMO_MODE=True)
class SellingAgentTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo", stdout=StringIO())
        cls.user = get_user_model().objects.create_user("review-owner")
        cls.other = get_user_model().objects.create_user("other-user")

    def setUp(self):
        self.client.force_login(self.user)
        self.draft_data = {
            "title": "头戴式蓝牙耳机",
            "category": "electronics",
            "condition": "good",
            "description": "自习时用过一学期。",
            "next_step": "compare",
        }
        self.confirmed = {key: value for key, value in self.draft_data.items() if key != "next_step"}
        self.confirmed.update(price="131.50", action="publish")

    def generate(self, **payload):
        with patch("market.sell_agent.analyze_item", return_value=self.draft_data):
            response = self.client.post("/sell/", payload)
        self.assertEqual(response.status_code, 302)
        return response.url, self.user.selling_drafts.get()

    def test_example_uses_image_and_retrieval_then_confirms_once(self):
        before = Listing.objects.count()
        url, draft = self.generate(mode="example")
        self.assertTrue(draft.image)
        self.assertEqual(draft.engine, "model")
        self.assertEqual(draft.analysis["suggestion"], "128.00")
        self.assertEqual(len(draft.analysis["samples"]), 5)
        self.assertEqual(Listing.objects.count(), before)
        page = self.client.get(url)
        self.assertContains(page, "确认并公开发布")
        self.assertContains(page, "模拟成交")
        self.assertContains(page, "128.00")
        self.assertContains(page, "Qwen3.5-0.8B")
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as folder, self.settings(MEDIA_ROOT=folder):
            initial = self.client.post(url, data={**self.confirmed, "title": "头戴式蓝牙耳机 · 自用"})
            second = self.client.post(url, data=self.confirmed)
        self.assertEqual(initial.url, second.url)
        draft.refresh_from_db()
        listing = draft.listing
        self.assertEqual(Listing.objects.count(), before + 1)
        self.assertEqual(str(listing.price), "131.50")
        self.assertEqual(listing.title, "头戴式蓝牙耳机 · 自用")
        self.assertEqual(listing.seller, self.user)
        self.assertTrue(listing.is_demo)
        self.assertTrue(listing.photo.name)
        self.assertEqual(bytes(draft.image), b"")

    def test_draft_and_image_are_private(self):
        url, draft = self.generate(mode="example")
        image_url = f"/sell/{draft.pk}/photo/"
        photo = self.client.get(image_url)
        self.assertEqual(photo.status_code, 200)
        self.assertIn("private", photo["Cache-Control"])
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.get(image_url).status_code, 404)
        self.assertEqual(self.client.post(url, self.confirmed).status_code, 404)

    def test_fallback_is_labeled_when_model_fails(self):
        with patch("market.sell_agent.analyze_item", side_effect=ModelUnavailable):
            response = self.client.post(
                "/sell/", {"description": "出一副头戴式蓝牙耳机，成色良好。", "demo": "on"}
            )
        draft = SellingDraft.objects.get(owner=self.user)
        self.assertEqual(draft.engine, "fallback")
        self.assertEqual(draft.analysis["suggestion"], "128.00")
        self.assertContains(self.client.get(response.url), "降级模式")

    def test_model_can_request_follow_up_and_user_can_retry_pricing(self):
        # Even a well-formed model reply cannot assert the item's physical condition.
        url, draft = self.generate(description="出一副头戴式蓝牙耳机。", demo="on")
        self.assertIn("成色", draft.analysis["missing"])
        self.assertEqual(draft.analysis["samples"], [])
        data = {**self.confirmed, "action": "refresh", "price": ""}
        response = self.client.post(url, data)
        self.assertRedirects(response, url)
        draft.refresh_from_db()
        self.assertEqual(draft.analysis["suggestion"], "128.00")
        self.assertFalse(draft.listing_id)

    def test_filters_disallowed_description_and_requires_confirmation_for_duplicates(self):
        url, draft = self.generate(description="耳机，如图。")
        Listing.objects.create(
            seller=self.user,
            title=self.confirmed["title"],
            price=122,
            category="electronics",
            condition="good",
            description="旧耳机",
        )
        bad = self.client.post(
            url, {**self.confirmed, "description": "出售考试答案", "allow_duplicate": "on"}
        )
        self.assertContains(bad, "限制的交易内容")
        duplicate = self.client.post(url, self.confirmed)
        self.assertContains(duplicate, "同名在售或预订商品")
        draft.refresh_from_db()
        self.assertIsNone(draft.listing_id)

    def test_server_rejects_invalid_image_and_requires_auth_and_csrf(self):
        page = self.client.post("/sell/", {"photo": SimpleUploadedFile("bad.jpg", b"broken")})
        self.assertTrue(page.context["form"]["photo"].errors)
        public = Client()
        self.assertEqual(public.get("/sell/").status_code, 302)
        checked = Client(enforce_csrf_checks=True)
        checked.force_login(self.user)
        self.assertEqual(checked.post("/sell/", {"mode": "example"}).status_code, 403)

    @override_settings(DEMO_MODE=False)
    def test_ordinary_mode_cannot_request_demo_example(self):
        self.assertEqual(self.client.post("/sell/", {"mode": "example"}).status_code, 404)

    def test_draft_creation_is_limited_per_account_and_get_stays_available(self):
        url = "/api/v1/seller/drafts/"
        payload = {"description": "出一副头戴式蓝牙耳机，成色良好。"}
        for user in (self.user, self.other):
            key = f"throttle_seller_draft_create_{user.pk}"
            cache.delete(key)
            self.addCleanup(cache.delete, key)
        with patch("market.sell_agent.analyze_item", side_effect=lambda *_: self.draft_data.copy()) as model:
            for _ in range(10):
                self.assertEqual(self.client.post(url, payload).status_code, 201)
            limited = self.client.post(url, payload)
            self.assertEqual(limited.status_code, 429)
            self.assertGreater(int(limited["Retry-After"]), 0)
            self.assertEqual(model.call_count, 10)
            with patch("market.api.model_ready", return_value=True):
                self.assertEqual(self.client.get(url).status_code, 200)
            self.client.force_login(self.other)
            self.assertEqual(self.client.post(url, payload).status_code, 201)
        self.assertEqual(self.user.selling_drafts.count(), 10)

    def test_upload_temp_file_uses_system_temporary_directory(self):
        with TemporaryUploadedFile("upload.jpg", "image/jpeg", 0, None) as upload:
            temporary_path = Path(upload.temporary_file_path()).resolve()
            self.assertEqual(temporary_path.parent, Path(tempfile.gettempdir()).resolve())
            self.assertTrue(temporary_path.exists())
        self.assertFalse(temporary_path.exists())

    def test_edited_model_description_does_not_hide_restricted_source(self):
        _, draft = self.generate(description="耳机成色良好，同时出售考试答案。", demo="on")
        self.assertTrue(draft.analysis["review_needed"])
        self.assertEqual(draft.analysis["samples"], [])
        self.assertIsNone(draft.listing_id)


def tool_call(name, arguments="{}"):
    return {
        "choices": [
            {
                "finish_reason": "tool_calls",
                "message": {
                    "tool_calls": [
                        {
                            "id": f"call-{name}",
                            "type": "function",
                            "function": {"name": name, "arguments": arguments},
                        },
                    ]
                },
            }
        ]
    }


@override_settings(SELL_TOOL_CALLING=True)
class SellingToolDialogueTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo", stdout=StringIO())
        cls.user = get_user_model().objects.create_user("tool-dialogue-seller")

    def generate(self, responses):
        self.client.force_login(self.user)
        fields = {
            "title": "头戴式蓝牙耳机",
            "category": "electronics",
            "condition": "good",
            "description": "自习时使用。",
            "next_step": "compare",
        }
        with (
            patch("market.sell_agent.analyze_item", return_value=fields),
            patch("market.sell_model._read_json", side_effect=responses) as transport,
        ):
            response = self.client.post(
                "/sell/",
                {
                    "description": "头戴式蓝牙耳机，成色良好。",
                    "demo": "on",
                },
            )
        self.assertEqual(response.status_code, 302)
        draft = self.user.selling_drafts.get()
        self.assertIsNone(draft.listing_id)
        self.assertFalse(self.user.listings.exists())
        return draft, transport

    @override_settings(DEMO_MODE=True)
    def test_multiple_tool_rounds_feed_read_only_results_back_to_model(self):
        names = [
            "check_policy",
            "search_similar_sales",
            "check_duplicate",
            "get_market_stats",
            "list_active_competition",
        ]
        draft, transport = self.generate([tool_call(name) for name in names])
        self.assertEqual(draft.engine, "model")
        self.assertEqual(draft.analysis["tool_calls"], names)
        self.assertEqual(draft.analysis["suggestion"], "128.00")
        self.assertEqual(transport.call_count, 5)
        self.assertIn("market_stats", draft.analysis)
        self.assertIn("competition", draft.analysis)
        follow_up = json.loads(transport.call_args_list[2].args[0].data)["messages"]
        self.assertEqual(follow_up[-1]["role"], "tool")
        self.assertEqual(follow_up[-1]["tool_call_id"], "call-search_similar_sales")
        self.assertEqual(json.loads(follow_up[-1]["content"])["result"]["matched"], 5)
        requests = [json.loads(call.args[0].data) for call in transport.call_args_list]
        for request in requests[:3]:
            self.assertEqual({tool["function"]["name"] for tool in request["tools"]}, set(names[:3]))
        for request in requests[3:]:
            self.assertEqual({tool["function"]["name"] for tool in request["tools"]}, set(names[3:]))
        self.assertEqual([item["role"] for item in requests[3]["messages"]], ["system", "user"])
        self.assertEqual(requests[4]["messages"][-1]["tool_call_id"], "call-get_market_stats")
        self.assertIn("count", json.loads(requests[4]["messages"][-1]["content"])["result"])

    @override_settings(DEMO_MODE=True)
    def test_optional_timeout_preserves_all_core_results(self):
        core = ["check_policy", "search_similar_sales", "check_duplicate"]
        responses = [*(tool_call(name) for name in core), tool_call("get_market_stats"), TimeoutError()]
        draft, transport = self.generate(responses)
        self.assertEqual(transport.call_count, 5)
        self.assertEqual(draft.engine, "model")
        self.assertEqual(draft.analysis["tool_calls"], core)
        self.assertEqual(draft.analysis["suggestion"], "128.00")
        self.assertNotIn("market_stats", draft.analysis)
        self.assertNotIn("competition", draft.analysis)

    @override_settings(DEMO_MODE=True)
    def test_optional_invalid_call_ends_dialogue_without_executing_it(self):
        core = ["check_policy", "search_similar_sales", "check_duplicate"]
        responses = [
            *(tool_call(name) for name in core),
            tool_call("get_market_stats"),
            tool_call("list_active_competition", '{"owner":5}'),
        ]
        with patch("market.sell_agent.list_active_competition") as competition:
            draft, transport = self.generate(responses)
        competition.assert_not_called()
        self.assertEqual(transport.call_count, 5)
        self.assertEqual(draft.engine, "model")
        self.assertEqual(draft.analysis["tool_calls"], [*core, "get_market_stats"])
        self.assertIn("market_stats", draft.analysis)
        self.assertNotIn("competition", draft.analysis)

    def test_optional_model_stop_is_a_normal_completion(self):
        core = ["check_policy", "search_similar_sales", "check_duplicate"]
        stop = {"choices": [{"finish_reason": "stop", "message": {"content": "DONE"}}]}
        draft, transport = self.generate([*(tool_call(name) for name in core), stop])
        self.assertEqual(transport.call_count, 4)
        self.assertEqual(draft.engine, "model")
        self.assertEqual(draft.analysis["tool_calls"], core)

    def test_timeout_falls_back_to_text_fields(self):
        draft, _ = self.generate([TimeoutError()])
        self.assertEqual(draft.engine, "fallback")
        self.assertEqual(draft.fields["condition"], "good")

    def test_unknown_tool_falls_back_without_running_it(self):
        draft, _ = self.generate([tool_call("publish_listing")])
        self.assertEqual(draft.engine, "fallback")

    def test_unexpected_tool_arguments_fall_back(self):
        draft, _ = self.generate([tool_call("check_duplicate", '{"owner": 42}')])
        self.assertEqual(draft.engine, "fallback")

    def test_tool_failure_does_not_retry_failed_query(self):
        with patch("market.sell_agent.estimate_price", side_effect=DatabaseError()) as pricing:
            draft, _ = self.generate([tool_call("check_policy"), tool_call("search_similar_sales")])
        self.assertEqual(draft.engine, "fallback")
        self.assertEqual(draft.analysis["samples"], [])
        pricing.assert_called_once()
