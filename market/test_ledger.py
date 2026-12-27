from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase

from .ledger import (
    CLEARING,
    CREDIT,
    DEBIT,
    ESCROW,
    REVENUE,
    LedgerError,
    fee_for,
    post_journal,
    post_payment,
    post_refund,
    post_release,
    wallet_balance,
)
from .models import JournalEntry, LedgerAccount, Listing, Order


class LedgerTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model()
        cls.seller = users.objects.create_user("ledger-seller")
        cls.buyer = users.objects.create_user("ledger-buyer")

    def order(self, price):
        listing = Listing.objects.create(
            seller=self.seller,
            title="账本样例",
            price=price,
            category="books",
            condition="good",
        )
        return Order.objects.create(listing=listing, buyer=self.buyer, agreed_price=price)

    def balances(self):
        return dict(LedgerAccount.objects.values_list("code", "balance"))

    def test_payment_release_refund_all_balance(self):
        amount = Decimal("128.00")
        sold, cancelled = self.order(amount), self.order(amount)
        paid, _ = post_payment(sold, amount)
        self.assertEqual(self.balances(), {CLEARING: amount, ESCROW: amount})
        released, _ = post_release(sold, amount, self.seller.pk)
        post_payment(cancelled, amount)
        refunded, _ = post_refund(cancelled, amount)
        for journal in (paid, released, refunded):
            entries = list(journal.postings.all())
            self.assertGreaterEqual(len(entries), 2)
            for direction in (DEBIT, CREDIT):
                self.assertEqual(sum(row.amount for row in entries if row.direction == direction), amount)
        balances = self.balances()
        self.assertEqual(balances[CLEARING], amount)
        self.assertEqual(balances[ESCROW], Decimal("0.00"))
        self.assertEqual(balances[REVENUE], Decimal("6.40"))
        self.assertEqual(wallet_balance(self.seller.pk), Decimal("121.60"))

    def test_payment_is_idempotent(self):
        amount = Decimal("33.33")
        order = self.order(amount)
        initial, created = post_payment(order, amount)
        again, repeated = post_payment(order, amount)
        self.assertTrue(created)
        self.assertFalse(repeated)
        self.assertEqual(initial.pk, again.pk)
        self.assertEqual(JournalEntry.objects.count(), 1)
        self.assertEqual(self.balances(), {CLEARING: amount, ESCROW: amount})

    def test_fee_rounding_and_zero_fee(self):
        self.assertEqual(fee_for(Decimal("128.00")), Decimal("6.40"))
        self.assertEqual(fee_for(Decimal("33.33")), Decimal("1.67"))
        self.assertEqual(Decimal("33.33") - fee_for(Decimal("33.33")), Decimal("31.66"))
        amount = Decimal("0.09")
        order = self.order(amount)
        post_payment(order, amount)
        release, _ = post_release(order, amount, self.seller.pk)
        self.assertEqual(release.postings.count(), 2)
        self.assertEqual(wallet_balance(self.seller.pk), amount)

    def test_overdraft_rolls_back_accounts_and_journal(self):
        amount = Decimal("5.00")
        with self.assertRaises(LedgerError):
            post_refund(self.order(amount), amount)
        self.assertFalse(JournalEntry.objects.exists())
        self.assertEqual(self.balances(), {})

    def test_unbalanced_lines_and_non_decimal_are_rejected(self):
        order = self.order(Decimal("5.00"))
        with self.assertRaises(LedgerError):
            post_journal(
                order=order,
                kind=JournalEntry.Kind.PAYMENT,
                amount=Decimal("5"),
                lines=[(CLEARING, DEBIT, Decimal("5")), (ESCROW, CREDIT, Decimal("4"))],
            )
        with self.assertRaises(LedgerError):
            post_payment(order, 5)
        self.assertFalse(JournalEntry.objects.exists())
