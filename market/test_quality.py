import json
from unittest.mock import patch

from asgiref.sync import async_to_sync
from channels.db import database_sync_to_async
from channels.testing import WebsocketCommunicator
from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import Client, SimpleTestCase, TestCase, TransactionTestCase, override_settings
from redis.exceptions import RedisError

from campus_market.asgi import application

from .models import Listing
from .sell_model import ModelUnavailable, analyze_item, model_ready
from .services import add_order_note, reserve_listing


@override_settings(ALLOWED_HOSTS=["testserver"])
class OrderSocketTests(TransactionTestCase):
    def setUp(self):
        users = get_user_model()
        seller = users.objects.create_user("socket-seller")
        self.buyer = users.objects.create_user("socket-buyer")
        self.stranger = users.objects.create_user("socket-stranger")
        listing = Listing.objects.create(
            seller=seller,
            title="教材",
            category="books",
            condition="good",
            price=20,
        )
        self.order, _ = reserve_listing(listing_id=listing.pk, buyer=self.buyer, version=1)

    def socket(self, user=None, origin=b"http://testserver"):
        headers = [(b"origin", origin)]
        if user is not None:
            client = Client()
            client.force_login(user)
            cookie = client.cookies[settings.SESSION_COOKIE_NAME].OutputString()
            headers.append((b"cookie", cookie.encode("ascii")))
        return WebsocketCommunicator(application, f"/ws/orders/{self.order.pk}/", headers=headers)

    def test_participant_receives_committed_note_event(self):
        peer = self.socket(self.buyer)

        async def exchange():
            self.assertTrue((await peer.connect())[0])
            try:
                self.assertEqual(await peer.receive_json_from(), {"type": "ready", "order": self.order.pk})
                await peer.send_json_to({"type": "ping"})
                self.assertEqual(await peer.receive_json_from(), {"type": "pong"})
                await database_sync_to_async(add_order_note)(
                    order_id=self.order.pk,
                    actor=self.buyer,
                    content="图书馆门口见",
                )
                self.assertEqual(
                    await peer.receive_json_from(),
                    {
                        "type": "order_changed",
                        "order": self.order.pk,
                    },
                )
            finally:
                await peer.disconnect()

        async_to_sync(exchange)()

    def test_socket_rejects_anonymous_stranger_and_other_origins(self):
        async def assert_denied(peer):
            connected, _ = await peer.connect()
            self.assertFalse(connected)
            await peer.wait()

        for peer in (
            self.socket(),
            self.socket(self.stranger),
            self.socket(self.buyer, b"http://other.test"),
        ):
            async_to_sync(assert_denied)(peer)


class ModelTransportTests(SimpleTestCase):
    fields = {
        "title": " 机械键盘 ",
        "category": "electronics",
        "condition": "",
        "description": "",
        "next_step": "ask",
    }

    def response(self, fields, finish_reason="stop"):
        return {"choices": [{"finish_reason": finish_reason, "message": {"content": json.dumps(fields)}}]}

    def test_vision_request_uses_schema_and_strips_extracted_title(self):
        with patch("market.sell_model._read_json", return_value=self.response(self.fields)) as read:
            self.assertEqual(analyze_item("", b"fixture")["title"], "机械键盘")
        request, timeout = read.call_args.args
        self.assertEqual(timeout, settings.SELL_MODEL_TIMEOUT)
        data = json.loads(request.data)
        self.assertEqual(data["response_format"]["type"], "json_schema")
        self.assertTrue(data["messages"][-1]["content"][1]["image_url"]["url"].startswith("data:image/jpeg;"))

    def test_partial_unknown_and_oversized_model_fields_are_rejected(self):
        replies = (
            self.response(self.fields, finish_reason="length"),
            self.response({**self.fields, "unexpected": "extra"}),
            self.response({**self.fields, "category": "other"}),
            self.response({**self.fields, "title": "物" * 66}),
        )
        for reply in replies:
            with self.subTest(reply=reply), patch("market.sell_model._read_json", return_value=reply):
                with self.assertRaises(ModelUnavailable):
                    analyze_item("商品")

    def test_model_health_distinguishes_success_and_transport_failure(self):
        with patch("market.sell_model._read_json", return_value={"status": "ok"}):
            self.assertTrue(model_ready())
        with patch("market.sell_model._read_json", side_effect=TimeoutError):
            self.assertFalse(model_ready())


class PublicAndDraftApiTests(TestCase):
    def test_health_exposes_cache_degradation_without_reporting_redis_ready(self):
        with patch("market.api.cache.set", side_effect=RedisError):
            response = self.client.get("/api/v1/health/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["cache"], "local-or-unavailable")

    def test_draft_refresh_publish_and_replay_use_owner_scope(self):
        users = get_user_model()
        owner = users.objects.create_user("api-draft-owner")
        outsider = users.objects.create_user("api-draft-outsider")
        self.client.force_login(owner)
        with patch("market.sell_agent.analyze_item", side_effect=ModelUnavailable):
            result = self.client.post("/api/v1/seller/drafts/", {"description": "机械键盘，成色良好。"})
        self.assertEqual(result.status_code, 201)
        self.assertEqual(result.json()["engine"], "fallback")
        url = f"/api/v1/seller/drafts/{result.json()['id']}/"
        data = {
            "title": "机械键盘",
            "description": "自用键盘。",
            "category": "electronics",
            "condition": "good",
            "price": "100.00",
        }
        refresh = self.client.post(url, {**data, "action": "refresh"})
        self.assertEqual(refresh.status_code, 200)
        self.assertEqual(refresh.json()["fields"]["title"], "机械键盘")
        self.assertIsNone(refresh.json()["listing"])
        self.client.force_login(outsider)
        self.assertEqual(self.client.post(url, {**data, "action": "publish"}).status_code, 404)
        self.client.force_login(owner)
        first = self.client.post(url, {**data, "action": "publish"})
        self.assertEqual(first.status_code, 200)
        replay = self.client.post(url, {**data, "action": "publish"})
        self.assertEqual(replay.json()["listing"], first.json()["listing"])
        self.assertEqual(owner.listings.count(), 1)
