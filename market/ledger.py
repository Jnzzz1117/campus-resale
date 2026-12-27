"""Double-entry ledger. Callers lock orders before changing payment or account state."""

from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from django.db import transaction
from django.db.models import F

from .models import JournalEntry, LedgerAccount, Order, Posting
from .observability import JOURNAL

CENT = Decimal("0.01")
ZERO = Decimal("0.00")
FEE_RATE = Decimal("0.05")
CLEARING = "gateway:clearing"
ESCROW = "escrow:platform"
REVENUE = "platform:revenue"
ACCOUNTS = {
    CLEARING: ("通道清算户", LedgerAccount.Type.ASSET),
    ESCROW: ("平台担保托管户", LedgerAccount.Type.LIABILITY),
    REVENUE: ("平台手续费收入", LedgerAccount.Type.REVENUE),
}
DEBIT, CREDIT = Posting.Direction.DEBIT, Posting.Direction.CREDIT


class LedgerError(ValueError):
    """A journal cannot be posted without violating accounting invariants."""


def money(amount):
    try:
        if not isinstance(amount, Decimal) or not amount.is_finite() or amount <= ZERO:
            raise LedgerError("Positive Decimal amount required")
        result = amount.quantize(CENT, rounding=ROUND_HALF_UP)
        if result != amount:
            raise LedgerError("Amounts must use at most two decimal places")
        return result
    except InvalidOperation as exc:
        raise LedgerError("Invalid monetary amount") from exc


def fee_for(amount):
    return (money(amount) * FEE_RATE).quantize(CENT, rounding=ROUND_HALF_UP)


def wallet_code(user_id):
    return f"user:{user_id}:wallet"


def wallet_balance(user_id):
    row = LedgerAccount.objects.filter(code=wallet_code(user_id)).only("balance").first()
    return row.balance if row else ZERO


def account_spec(code):
    if code in ACCOUNTS:
        return ACCOUNTS[code]
    parts = code.split(":")
    if (
        len(parts) == 3
        and parts[0] == "user"
        and parts[1].isascii()
        and parts[1].isdigit()
        and parts[2] == "wallet"
    ):
        return ("卖家钱包", LedgerAccount.Type.LIABILITY)
    raise LedgerError(f"Unknown ledger account: {code}")


def post_journal(*, order, kind, amount, lines, occurred_at=None):
    if not transaction.get_connection().in_atomic_block:
        raise LedgerError("Posting requires a transaction")
    with transaction.atomic():
        Order.objects.select_for_update().only("pk").get(pk=order.pk)
        existing = JournalEntry.objects.filter(order=order, kind=kind).first()
        if existing is not None:
            return existing, False

        amount = money(amount)
        normalized = [(code, direction, money(value)) for code, direction, value in lines]
        debits = sum((value for _, direction, value in normalized if direction == DEBIT), ZERO)
        credits = sum((value for _, direction, value in normalized if direction == CREDIT), ZERO)
        if len(normalized) < 2 or debits != amount or credits != amount:
            raise LedgerError("Journal debits and credits must equal its amount")

        accounts = {}
        for code in sorted({code for code, _, _ in normalized}):
            name, account_type = account_spec(code)
            LedgerAccount.objects.get_or_create(code=code, defaults={"name": name, "type": account_type})
            accounts[code] = LedgerAccount.objects.select_for_update().get(code=code)

        adjustments = defaultdict(lambda: ZERO)
        for code, direction, value in normalized:
            if direction not in Posting.Direction.values:
                raise LedgerError("Unknown posting direction")
            normal = DEBIT if accounts[code].type == LedgerAccount.Type.ASSET else CREDIT
            adjustments[code] += value if direction == normal else -value

        for code, account in accounts.items():
            delta = adjustments[code]
            if account.balance + delta < ZERO:
                raise LedgerError(f"Insufficient balance in {code}")
            LedgerAccount.objects.filter(pk=account.pk).update(balance=F("balance") + delta)
        fields = {"created_at": occurred_at} if occurred_at is not None else {}
        journal = JournalEntry.objects.create(order=order, kind=kind, amount=amount, **fields)
        Posting.objects.bulk_create(
            [
                Posting(journal=journal, account=accounts[code], direction=direction, amount=value)
                for code, direction, value in normalized
            ]
        )
        transaction.on_commit(JOURNAL.labels(kind).inc)
        return journal, True


def post_payment(order, amount, *, occurred_at=None):
    return post_journal(
        order=order,
        kind=JournalEntry.Kind.PAYMENT,
        amount=amount,
        lines=[(CLEARING, DEBIT, amount), (ESCROW, CREDIT, amount)],
        occurred_at=occurred_at,
    )


def post_release(order, amount, seller_id, *, occurred_at=None):
    fee = fee_for(amount)
    lines = [(ESCROW, DEBIT, amount), (wallet_code(seller_id), CREDIT, amount - fee)]
    if fee:
        lines.append((REVENUE, CREDIT, fee))
    return post_journal(
        order=order,
        kind=JournalEntry.Kind.RELEASE,
        amount=amount,
        lines=lines,
        occurred_at=occurred_at,
    )


def post_refund(order, amount, *, occurred_at=None):
    return post_journal(
        order=order,
        kind=JournalEntry.Kind.REFUND,
        amount=amount,
        lines=[(ESCROW, DEBIT, amount), (CLEARING, CREDIT, amount)],
        occurred_at=occurred_at,
    )
