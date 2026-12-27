from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from .models import Listing
from .payments import signed_success, start_payment
from .services import change_order, reserve_listing


@override_settings(DEMO_MODE=True)
class WalletAndClassicPaymentTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model()
        cls.seller = users.objects.create_user("wallet-seller")
        cls.buyer = users.objects.create_user("wallet-buyer")
        item = Listing.objects.create(
            seller=cls.seller,
            title="钱包订单",
            category="electronics",
            condition="good",
            price="128.00",
        )
        cls.order = reserve_listing(listing_id=item.pk, buyer=cls.buyer, version=1)[0]

    def test_wallet_is_private_and_contains_only_the_sellers_credit(self):
        self.assertEqual(self.client.get("/api/v1/wallet/").status_code, 403)
        signed_success(start_payment(self.order, self.buyer)[0])
        change_order(order_id=self.order.pk, actor=self.seller, action="complete")
        self.client.force_login(self.buyer)
        self.assertEqual(self.client.get("/api/v1/wallet/").json(), {"balance": "0.00", "entries": []})
        self.client.force_login(self.seller)
        response = self.client.get("/api/v1/wallet/")
        data = response.json()
        self.assertEqual(data["balance"], "121.60")
        self.assertEqual(data["entries"][0]["delta"], "+121.60")
        self.assertEqual(data["entries"][0]["order_id"], self.order.pk)
        self.assertIn("no-store", response["Cache-Control"])

    def test_classic_buyer_pays_and_seller_confirms(self):
        self.client.force_login(self.buyer)
        page = self.client.get(self.order.get_absolute_url())
        self.assertContains(page, "去支付（演示）")
        self.assertRedirects(self.client.post(f"/orders/{self.order.pk}/pay/"), self.order.get_absolute_url())
        self.client.force_login(self.seller)
        self.assertContains(self.client.get(self.order.get_absolute_url()), "已付款 · 平台担保中")
        self.assertRedirects(
            self.client.post(f"/orders/{self.order.pk}/complete/"), self.order.get_absolute_url()
        )
        self.assertContains(self.client.get(self.order.get_absolute_url()), "已完成 · 已放款")
