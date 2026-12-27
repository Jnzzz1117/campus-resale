import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal
from io import BytesIO, StringIO
from threading import Barrier
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import IntegrityError, connections, transaction
from django.test import Client, TestCase, TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from .models import Listing, Order, OrderEvent, OrderNote
from .payments import signed_success, start_payment
from .pricing import estimate_price
from .services import OrderConflict, change_order, reserve_listing

User = get_user_model()


def make_item(owner, **kwargs):
    fields = dict(
        title="头戴式蓝牙耳机",
        price=128,
        category="electronics",
        condition="good",
        description="图书馆门口试用。",
    )
    return Listing.objects.create(seller=owner, **{**fields, **kwargs})


class MarketTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.seller = User.objects.create_user("卖家")
        cls.buyer = User.objects.create_user("买家")
        cls.other = User.objects.create_user("路人")
        cls.item = make_item(cls.seller)
        cls.reserve_url = reverse("reserve", args=[cls.item.pk])

    def reserve(self):
        return reserve_listing(listing_id=self.item.pk, buyer=self.buyer, version=1)[0]

    def test_catalog_search_sort_and_paging(self):
        for n in range(10):
            make_item(self.seller, title=f"数学课本 {n}", price=10 + n, category="books")
        make_item(self.seller, title="数学课本", category="books", state="offline")
        r = self.client.get("/", {"category": "books", "q": "数学", "sort": "low"})
        self.assertEqual(r.context["page"].paginator.count, 10)
        self.assertEqual(r.context["page"].object_list[0].price, Decimal("10"))
        self.assertContains(r, "下一页")
        self.assertNotContains(r, "头戴式")
        self.assertContains(self.client.get("/?q=不存在"), "没有符合条件")

    def test_signup_logout_and_login(self):
        password = "River-trail-391!"
        data = {"username": "campus01", "password1": password, "password2": password}
        r = self.client.post(reverse("signup"), data, follow=True)
        self.assertContains(r, "campus01")
        self.client.post(reverse("logout"))
        self.assertRedirects(self.client.get("/mine/"), "/accounts/login/?next=/mine/")
        r = self.client.post(reverse("login"), {"username": "campus01", "password": password})
        self.assertRedirects(r, "/")

    def test_post_and_csrf_required_for_reserving(self):
        self.assertEqual(self.client.post(self.reserve_url).status_code, 302)
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.buyer)
        self.assertEqual(client.get(self.reserve_url).status_code, 405)
        self.assertEqual(client.post(self.reserve_url, {"version": 1}).status_code, 403)
        self.assertFalse(Order.objects.exists())

    def test_cannot_buy_your_own_item(self):
        self.client.force_login(self.seller)
        r = self.client.post(self.reserve_url, {"version": 1}, follow=True)
        self.assertContains(r, "不能预订自己")
        self.assertFalse(Order.objects.exists())

    def test_repeated_reservation_returns_same_order(self):
        first = self.reserve()
        self.assertEqual(first.pk, self.reserve().pk)
        self.assertEqual(OrderEvent.objects.count(), 1)
        self.assertEqual(first.agreed_price, Decimal("128.00"))
        with self.assertRaises(OrderConflict):
            reserve_listing(listing_id=self.item.pk, buyer=self.other, version=1)

    def test_database_rejects_second_active_order(self):
        self.reserve()
        with self.assertRaises(IntegrityError), transaction.atomic():
            Order.objects.create(listing=self.item, buyer=self.other, agreed_price=98)

    def test_event_failure_rolls_back_entire_reservation(self):
        with patch.object(OrderEvent.objects, "create", side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                self.reserve()
        self.item.refresh_from_db()
        self.assertEqual(self.item.state, "on_sale")
        self.assertFalse(Order.objects.exists())

    def test_cancellation_releases_item_but_rejects_stale_submission(self):
        order = self.reserve()
        change_order(order_id=order.pk, actor=self.buyer, action="cancel")
        self.item.refresh_from_db()
        self.assertEqual(self.item.state, "on_sale")
        with self.assertRaises(OrderConflict):
            self.reserve()
        new_order, _ = reserve_listing(listing_id=self.item.pk, buyer=self.other, version=self.item.version)
        change_order(order_id=order.pk, actor=self.seller, action="cancel")
        self.item.refresh_from_db()
        self.assertEqual(self.item.state, "reserved")
        self.assertEqual(new_order.events.count(), 1)

    def test_private_order_and_chat(self):
        order = self.reserve()
        note_url = reverse("add_note", args=[order.pk])
        self.client.force_login(self.buyer)
        self.client.post(note_url, {"content": "17 点图书馆见"})
        self.client.force_login(self.seller)
        self.assertContains(self.client.get(order.get_absolute_url()), "图书馆见")
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(order.get_absolute_url()).status_code, 404)
        self.assertEqual(self.client.post(note_url, {"content": "窥探"}).status_code, 404)
        self.assertEqual(self.client.post(f"/orders/{order.pk}/cancel/").status_code, 404)
        self.assertNotContains(self.client.get("/orders/"), self.item.title)
        self.assertEqual(OrderNote.objects.count(), 1)

    def test_only_seller_can_complete_and_no_reopening(self):
        order = self.reserve()
        self.client.force_login(self.buyer)
        complete = reverse("order_transition", args=[order.pk, "complete"])
        self.assertEqual(self.client.post(complete).status_code, 403)
        self.client.force_login(self.seller)
        signed_success(start_payment(order, self.buyer)[0])
        self.client.post(complete)
        self.client.post(complete)
        self.assertEqual(order.events.count(), 2)
        self.client.post(reverse("add_note", args=[order.pk]), {"content": "已结束"})
        self.assertFalse(order.notes.exists())
        with self.assertRaises(OrderConflict):
            change_order(order_id=order.pk, actor=self.buyer, action="cancel")
        self.item.refresh_from_db()
        self.assertEqual(self.item.state, "sold")
        self.assertNotContains(self.client.get("/"), self.item.title)

    def test_seller_visibility_version_and_ownership(self):
        visibility = reverse("visibility", args=[self.item.pk])
        data = {"version": 1, "action": "hide"}
        self.client.force_login(self.other)
        self.assertEqual(self.client.post(visibility, data).status_code, 404)
        self.client.force_login(self.seller)
        self.client.post(visibility, data)
        self.assertContains(self.client.get("/mine/"), "重新上架")
        self.assertEqual(Client().get(self.item.get_absolute_url()).status_code, 404)
        self.client.post(visibility, {"version": 2, "action": "show"})
        self.assertContains(self.client.get("/"), self.item.title)
        with self.assertRaises(OrderConflict):
            self.reserve()

    def test_invalid_prices_and_images_are_rejected(self):
        self.client.force_login(self.seller)
        data = {
            "title": "旧书",
            "category": "books",
            "condition": "good",
            "price": "0",
            "description": "附习题册",
        }
        r = self.client.post("/listings/new/", data)
        self.assertIn("price", r.context["form"].errors)
        data.update(price="22", photo=SimpleUploadedFile("fake.jpg", b"not an image"))
        r = self.client.post("/listings/new/", data)
        self.assertIn("photo", r.context["form"].errors)
        self.assertEqual(Listing.objects.count(), 1)

    def test_publish_photo_is_resized_renamed_and_owned_by_current_user(self):
        self.client.force_login(self.seller)
        buf = BytesIO()
        Image.new("RGB", (1500, 300), "teal").save(buf, format="PNG")
        with tempfile.TemporaryDirectory(dir=settings.BASE_DIR) as folder:
            with self.settings(MEDIA_ROOT=folder):
                response = self.client.post(
                    "/listings/new/",
                    {
                        "title": "书本",
                        "category": "books",
                        "condition": "good",
                        "price": 32,
                        "description": "好书",
                        "seller": self.other.pk,
                        "state": "sold",
                        "photo": SimpleUploadedFile("private-name.png", buf.getvalue()),
                    },
                )
                listing = Listing.objects.get(title="书本")
                self.assertRedirects(response, listing.get_absolute_url())
                self.assertEqual(listing.seller, self.seller)
                self.assertEqual(listing.state, "on_sale")
                self.assertNotIn("private-name", listing.photo.name)
                with Image.open(listing.photo.path) as photo:
                    self.assertEqual(photo.format, "JPEG")
                    self.assertEqual(photo.width, 1440)


class PricingAndDemoTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo", stdout=StringIO())

    def test_seed_idempotency(self):
        call_command("seed_demo", stdout=StringIO())
        self.assertEqual(Listing.objects.filter(state="on_sale").count(), 9)
        self.assertEqual(Order.objects.count(), 45)

    def test_demo_buyer_does_not_contribute_to_ordinary_prices(self):
        seller = User.objects.create_user("普通卖家")
        listing = make_item(seller)
        buyer = User.objects.get(username="拾集买家")
        order, _ = reserve_listing(listing_id=listing.pk, buyer=buyer, version=1)
        signed_success(start_payment(order, buyer)[0])
        change_order(order_id=order.pk, actor=seller, action="complete")
        result = estimate_price(
            title=listing.title, category=listing.category, condition=listing.condition, demo=False
        )
        self.assertEqual(result["candidates"], 0)

    def test_all_nine_seeded_product_names_retrieve_their_own_sales(self):
        for listing in Listing.objects.filter(state="on_sale"):
            with self.subTest(title=listing.title):
                result = estimate_price(
                    title=listing.title, category=listing.category, condition=listing.condition, demo=True
                )
                self.assertEqual(len(result["samples"]), 5)
                self.assertTrue(all(listing.title in s["title"] for s in result["samples"]))

    def test_irrelevant_query_has_no_suggested_price(self):
        result = estimate_price(title="录音笔", category="electronics", condition="good", demo=True)
        self.assertEqual(result["samples"], [])
        self.assertIsNone(result["suggestion"])

    def test_similar_products_only_and_demo_separation(self):
        query = dict(title="头戴式蓝牙耳机", category="electronics", condition="good")
        result = estimate_price(**query, demo=True)
        self.assertEqual(result["suggestion"], Decimal("128.00"))
        self.assertEqual(len(result["samples"]), 5)
        self.assertTrue(all("耳机" in s["title"] for s in result["samples"]))
        self.assertIsNone(estimate_price(**query, demo=False)["suggestion"])
        r = self.client.get("/price-guide/", {**query, "sample": "demo"})
        self.assertContains(r, "模拟数据")
        self.assertContains(r, "128.00")
        self.assertNotContains(r, "数码相机")
        self.assertNotContains(r, "拾集买家")

    def test_insufficient_or_stale_sales_give_no_price(self):
        query = dict(title="头戴式蓝牙耳机", category="electronics", condition="good", demo=True)
        Order.objects.filter(listing__title__contains="耳机", agreed_price__gte=128).update(
            closed_at=timezone.now() - timedelta(days=91)
        )
        result = estimate_price(**query)
        self.assertEqual(len(result["samples"]), 2)
        self.assertIsNone(result["suggestion"])

    @override_settings(DEMO_MODE=False)
    def test_demo_login_disabled_by_default(self):
        self.assertEqual(self.client.post("/demo/buyer/").status_code, 404)

    @override_settings(DEMO_MODE=True)
    def test_demo_switch_roles_same_order(self):
        item = Listing.objects.get(demo_key="display-0")
        self.assertRedirects(self.client.post("/demo/buyer/", {"next": "//elsewhere.com"}), "/")
        r = self.client.post(reverse("reserve", args=[item.pk]), {"version": item.version}, follow=True)
        self.assertContains(r, "切换到卖家视角")
        order = item.orders.get()
        r = self.client.post("/demo/seller/", {"next": order.get_absolute_url()}, follow=True)
        self.assertContains(r, "确认已交接")
        self.assertContains(self.client.get("/orders/?role=sell"), "待交接")
        self.assertContains(self.client.get("/mine/"), "我的发布")


class ConcurrentReservations(TransactionTestCase):
    def test_cancel_and_complete_cannot_both_succeed(self):
        seller = User.objects.create_user("owner")
        buyer = User.objects.create_user("buyer")
        item = make_item(seller)
        order, _ = reserve_listing(listing_id=item.pk, buyer=buyer, version=1)
        signed_success(start_payment(order, buyer)[0])
        barrier = Barrier(2)

        def close(action):
            actor = buyer if action == "cancel" else seller
            try:
                barrier.wait(timeout=10)
                change_order(order_id=order.pk, actor=actor, action=action)
                return True
            except OrderConflict:
                return False
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(close, ["cancel", "complete"]))
        self.assertEqual(results.count(True), 1)
        order.refresh_from_db()
        item.refresh_from_db()
        self.assertEqual(order.events.count(), 2)
        self.assertIn((order.state, item.state), {("cancelled", "on_sale"), ("completed", "sold")})
        self.assertEqual(order.payment.state, "released" if order.state == "completed" else "refunded")
        self.assertEqual(
            set(order.journals.values_list("kind", flat=True)),
            {"payment", "release" if order.state == "completed" else "refund"},
        )

    def test_eight_buyers_compete_for_one_item(self):
        seller = User.objects.create_user("owner")
        buyers = [User.objects.create_user(f"buyer{i}") for i in range(8)]
        item = make_item(seller)
        barrier = Barrier(len(buyers))

        def try_reserving(buyer):
            try:
                barrier.wait(timeout=10)
                reserve_listing(listing_id=item.pk, buyer=buyer, version=1)
                return True
            except OrderConflict:
                return False
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=len(buyers)) as pool:
            results = list(pool.map(try_reserving, buyers))
        self.assertEqual(results.count(True), 1)
        self.assertEqual(results.count(False), 7)
        self.assertEqual(Order.objects.count(), 1)
        self.assertEqual(OrderEvent.objects.count(), 1)
        item.refresh_from_db()
        self.assertEqual(item.state, "reserved")
