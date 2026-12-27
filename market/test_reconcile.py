import json
from decimal import Decimal
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase

from .ledger import ESCROW
from .models import JournalEntry, LedgerAccount, Listing, Payment, Posting
from .outbox import relay_once
from .payments import signed_success, start_payment
from .reconcile import collect_findings
from .services import change_order, reserve_listing


class ReconciliationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo", stdout=StringIO())
        users = get_user_model()
        seller = users.objects.create_user("recon-seller")
        buyer = users.objects.create_user("recon-buyer")

        def pay():
            item = Listing.objects.create(
                seller=seller,
                title="评测记录",
                category="books",
                condition="good",
                price="128.00",
            )
            order = reserve_listing(listing_id=item.pk, buyer=buyer, version=1)[0]
            signed_success(start_payment(order, buyer)[0])
            return order

        cls.refund = pay()
        change_order(order_id=cls.refund.pk, actor=buyer, action="cancel")
        cls.release = pay()
        change_order(order_id=cls.release.pk, actor=seller, action="complete")
        cls.held = pay()
        relay_once()

    def test_seed_released_refunded_and_held_work_together(self):
        result = collect_findings()
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["summary"]["escrow"], "128.00")
        output = StringIO()
        call_command("reconcile_ledger", "--json", "--strict", stdout=output)
        self.assertEqual(json.loads(output.getvalue()), result)

    def test_posting_amount_change_detected(self):
        row = Posting.objects.filter(journal__order=self.release).first()
        Posting.objects.filter(pk=row.pk).update(amount=row.amount + Decimal("0.01"))
        self.assertFalse(collect_findings()["checks"]["journal_balanced"]["passed"])

    def test_materialized_balance_change_detected(self):
        LedgerAccount.objects.filter(code=ESCROW).update(balance=300)
        self.assertFalse(collect_findings()["checks"]["account_balance"]["passed"])

    def test_missing_refund_detected_in_escrow_recomputation(self):
        self.refund.journals.filter(kind=JournalEntry.Kind.REFUND).delete()
        checks = collect_findings()["checks"]
        self.assertFalse(checks["escrow_liability"]["passed"])
        self.assertFalse(checks["order_payment_consistency"]["passed"])

    def test_released_payment_on_reserved_order_is_a_mismatch(self):
        Payment.objects.filter(order=self.held).update(
            state=Payment.State.RELEASED, closed_at=self.held.created_at
        )
        self.assertFalse(collect_findings()["checks"]["order_payment_consistency"]["passed"])

    def test_failed_reconciliation_still_emits_json(self):
        LedgerAccount.objects.filter(code=ESCROW).update(balance=300)
        output = StringIO()
        with self.assertRaises(CommandError):
            call_command("reconcile_ledger", "--json", stdout=output)
        self.assertFalse(json.loads(output.getvalue())["ok"])
