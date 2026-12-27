import json
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from .ledger import CLEARING, ESCROW, REVENUE, wallet_balance
from .models import LedgerAccount, Listing, Order, OutboxEvent, Payment, WebhookEvent
from .payments import sign_mockpay, signed_success, start_payment
from .services import change_order, reserve_listing
from .tasks import expire_reservations


class MockPaymentTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model()
        cls.seller = users.objects.create_user("phase2-seller")
        cls.buyer = users.objects.create_user("phase2-buyer")
        cls.stranger = users.objects.create_user("phase2-stranger")

    def setUp(self):
        cache.clear()
        self.order = self.reserve()
        self.api = f"/api/v1/orders/{self.order.pk}/"
        self.client.force_login(self.buyer)

    def reserve(self):
        listing = Listing.objects.create(
            seller=self.seller,
            title="模拟键盘",
            category="electronics",
            condition="good",
            price="128.00",
        )
        return reserve_listing(listing_id=listing.pk, buyer=self.buyer, version=1)[0]

    def callback(self, payment, *, amount="128.00", signature=None, event="evt_a21"):
        body = json.dumps(
            {
                "event_id": event,
                "type": "payment.succeeded",
                "payment_ref": payment.provider_ref,
                "amount": amount,
            }
        ).encode()
        return Client(enforce_csrf_checks=True).post(
            "/api/v1/payments/mockpay/webhook/",
            body,
            content_type="application/json",
            HTTP_X_MOCKPAY_SIGNATURE=sign_mockpay(body) if signature is None else signature,
        )

    def balance(self, code=ESCROW):
        row = LedgerAccount.objects.filter(code=code).first()
        return row.balance if row else Decimal("0.00")

    def paid(self):
        payment, _ = start_payment(self.order, self.buyer)
        self.assertEqual(signed_success(payment), (200, "held"))
        return payment

    def test_buyer_creates_and_reuses_pending_payment(self):
        first = self.client.post(self.api + "payments/")
        again = self.client.post(self.api + "payments/")
        self.assertEqual((first.status_code, again.status_code), (201, 200))
        self.assertEqual(first.json(), again.json())
        self.assertEqual(Payment.objects.count(), 1)

    def test_seller_and_stranger_cannot_start_payment(self):
        self.client.force_login(self.seller)
        self.assertEqual(self.client.post(self.api + "payments/").status_code, 403)
        self.client.force_login(self.stranger)
        self.assertEqual(self.client.post(self.api + "payments/").status_code, 404)
        self.assertFalse(Payment.objects.exists())

    def test_cancelled_order_rejects_start(self):
        change_order(order_id=self.order.pk, actor=self.buyer, action="cancel")
        self.assertEqual(self.client.post(self.api + "payments/").status_code, 409)

    @override_settings(DEMO_MODE=False)
    def test_demo_payment_is_disabled_outside_demo(self):
        self.assertEqual(self.client.post(self.api + "pay/").status_code, 403)
        self.assertFalse(Payment.objects.exists())

    @override_settings(DEMO_MODE=True)
    def test_demo_payment_creates_held_journal_and_outbox(self):
        response = self.client.post(self.api + "pay/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["payment"]["state"], "held")
        self.assertEqual(self.order.journals.count(), 1)
        self.assertEqual(self.balance(), Decimal("128.00"))
        self.assertEqual(OutboxEvent.objects.get(topic="payment.held").payload["amount"], "128.00")

    def test_signed_webhook_is_csrf_independent_and_idempotent(self):
        payment, _ = start_payment(self.order, self.buyer)
        first, repeat = self.callback(payment), self.callback(payment)
        self.assertEqual((first.status_code, first.json()["result"]), (200, "held"))
        self.assertEqual((repeat.status_code, repeat.json()["result"]), (200, "duplicate"))
        self.assertEqual(WebhookEvent.objects.count(), 1)
        self.assertEqual(self.order.journals.count(), 1)
        self.assertEqual(self.balance(), Decimal("128.00"))

    def test_invalid_signature_leaves_no_audit_or_funds(self):
        payment, _ = start_payment(self.order, self.buyer)
        self.assertEqual(self.callback(payment, signature="sha256=" + "0" * 64).status_code, 400)
        self.assertFalse(WebhookEvent.objects.exists())
        self.assertFalse(self.order.journals.exists())
        payment.refresh_from_db()
        self.assertEqual(payment.state, Payment.State.PENDING)

    def test_malformed_shape_and_wrong_amount_do_not_move_money(self):
        payment, _ = start_payment(self.order, self.buyer)
        self.assertEqual(self.callback(payment, amount=128).status_code, 400)
        self.assertFalse(WebhookEvent.objects.exists())
        self.assertEqual(self.callback(payment, amount="127.99").status_code, 400)
        self.assertEqual(WebhookEvent.objects.get().outcome, "ignored")
        self.assertFalse(self.order.journals.exists())

    def test_unknown_payment_is_audited_as_ignored(self):
        reference = Payment(provider_ref="missing")
        self.assertEqual(self.callback(reference).status_code, 404)
        self.assertEqual(WebhookEvent.objects.get().outcome, "ignored")

    def test_late_signed_success_after_cancel_is_refunded(self):
        payment, _ = start_payment(self.order, self.buyer)
        change_order(order_id=self.order.pk, actor=self.buyer, action="cancel")
        self.assertEqual(self.callback(payment).json()["result"], "refunded")
        payment.refresh_from_db()
        self.assertEqual(payment.state, Payment.State.REFUNDED)
        self.assertEqual(set(self.order.journals.values_list("kind", flat=True)), {"payment", "refund"})
        self.assertEqual(self.balance(), Decimal("0.00"))
        self.assertEqual(OutboxEvent.objects.get(topic="payment.refunded").payload["reason"], "late_payment")

    def test_unpaid_completion_returns_conflict(self):
        self.client.force_login(self.seller)
        response = self.client.post(self.api + "transition/", {"action": "complete"})
        self.assertEqual(response.status_code, 409)
        self.assertFalse(self.order.journals.exists())

    def test_paid_completion_releases_once_and_fees_balance(self):
        payment = self.paid()
        for _ in range(2):
            change_order(order_id=self.order.pk, actor=self.seller, action="complete")
        payment.refresh_from_db()
        self.assertEqual(payment.state, Payment.State.RELEASED)
        self.assertEqual(self.balance(), Decimal("0.00"))
        self.assertEqual(self.balance(REVENUE), Decimal("6.40"))
        self.assertEqual(wallet_balance(self.seller.pk), Decimal("121.60"))
        self.assertEqual(self.order.journals.count(), 2)
        self.assertEqual(OutboxEvent.objects.get(topic="payment.released").payload["seller_net"], "121.60")

    def test_paid_cancellation_refunds_held_amount(self):
        payment = self.paid()
        for _ in range(2):
            change_order(order_id=self.order.pk, actor=self.seller, action="cancel")
        payment.refresh_from_db()
        self.assertEqual(payment.state, Payment.State.REFUNDED)
        self.assertEqual(self.balance(), Decimal("0.00"))
        self.assertEqual(self.balance(CLEARING), Decimal("0.00"))
        self.assertEqual(self.order.journals.count(), 2)
        self.assertTrue(OutboxEvent.objects.get(topic="order.cancelled").payload["refunded"])

    def test_pending_cancellation_closes_without_journal(self):
        payment, _ = start_payment(self.order, self.buyer)
        change_order(order_id=self.order.pk, actor=self.buyer, action="cancel")
        payment.refresh_from_db()
        self.assertEqual(payment.state, Payment.State.FAILED)
        self.assertFalse(self.order.journals.exists())
        self.assertFalse(OutboxEvent.objects.get(topic="order.cancelled").payload["refunded"])

    @override_settings(ORDER_TTL_HOURS=24)
    def test_expiry_skips_paid_reservations_and_closes_unpaid(self):
        held = self.paid()
        other = self.reserve()
        Order.objects.filter(pk__in=[self.order.pk, other.pk]).update(
            created_at=timezone.now() - timedelta(hours=25),
        )
        self.assertEqual(expire_reservations(), 1)
        held.refresh_from_db()
        self.order.refresh_from_db()
        other.refresh_from_db()
        self.assertEqual((held.state, self.order.state, other.state), ("held", "reserved", "cancelled"))
