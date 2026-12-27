"""Reconcile stored balances, payment state, journals and the daily projection."""

from collections import defaultdict
from datetime import timedelta

from django.db import connection, transaction
from django.utils import timezone

from .ledger import CLEARING, CREDIT, DEBIT, ESCROW, REVENUE, ZERO, fee_for, wallet_code
from .models import DailyMetrics, JournalEntry, LedgerAccount, Order, OutboxEvent, Payment

NAMES = (
    "journal_balanced",
    "account_balance",
    "escrow_liability",
    "gateway_clearing",
    "revenue_fees",
    "wallet_balances",
    "order_payment_consistency",
    "daily_metrics",
)
FIELDS = (
    "paid_count",
    "paid_total",
    "released_count",
    "released_gmv",
    "fee_total",
    "refund_count",
    "refund_total",
)


def amount_text(value):
    return f"{value:.2f}"


def collect_findings():
    if connection.vendor == "mysql" and not connection.in_atomic_block:
        # Reconcile one snapshot even when a payment or the relay commits during the scan.
        with connection.cursor() as cursor:
            cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
    with transaction.atomic():
        return scan_snapshot()


def scan_snapshot():
    checks = {name: {"passed": True, "details": []} for name in NAMES}

    def report(name, condition, detail):
        if not condition:
            checks[name]["passed"] = False
            checks[name]["details"].append(detail)

    accounts = {account.code: account for account in LedgerAccount.objects.all()}
    balances = {code: account.balance for code, account in accounts.items()}
    recomputed = defaultdict(lambda: ZERO)
    expected_wallet = defaultdict(lambda: ZERO)
    expected_days = defaultdict(lambda: dict.fromkeys(FIELDS, 0))
    journal_kinds = defaultdict(set)
    journal_count = 0
    paid_count = release_count = refund_count = 0
    fees = ZERO
    journals = JournalEntry.objects.select_related("order__listing").prefetch_related("postings__account")
    for journal in journals:
        journal_count += 1
        kinds = journal_kinds[journal.order_id]
        kinds.add(journal.kind)
        postings = list(journal.postings.all())
        debits = sum((p.amount for p in postings if p.direction == DEBIT), ZERO)
        credits = sum((p.amount for p in postings if p.direction == CREDIT), ZERO)
        report(
            "journal_balanced",
            len(postings) >= 2 and debits == credits == journal.amount,
            f"凭证 {journal.pk}: 借 {debits:.2f} / 贷 {credits:.2f} / 凭证 {journal.amount:.2f}",
        )
        for item in postings:
            normal = DEBIT if item.account.type == LedgerAccount.Type.ASSET else CREDIT
            recomputed[item.account.code] += item.amount if item.direction == normal else -item.amount
        daily = expected_days[timezone.localdate(journal.created_at)]
        if journal.kind == JournalEntry.Kind.RELEASE:
            fee = fee_for(journal.amount)
            fees += fee
            expected_wallet[wallet_code(journal.order.listing.seller_id)] += journal.amount - fee
            daily["released_count"] += 1
            daily["released_gmv"] += journal.amount
            daily["fee_total"] += fee
            release_count += 1
        elif journal.kind == JournalEntry.Kind.REFUND:
            daily["refund_count"] += 1
            daily["refund_total"] += journal.amount
            refund_count += 1
        else:
            daily["paid_count"] += 1
            daily["paid_total"] += journal.amount
            paid_count += 1

    for code, balance in balances.items():
        report(
            "account_balance",
            balance == recomputed[code],
            f"{code}: 物化余额 {balance:.2f} / 分录重算 {recomputed[code]:.2f}",
        )
    held = ZERO
    captured = ZERO
    payments = 0
    for order in Order.objects.select_related("payment"):
        payment = getattr(order, "payment", None)
        kinds = journal_kinds[order.pk]
        if order.state == Order.State.COMPLETED:
            report(
                "order_payment_consistency",
                payment is not None
                and payment.state == Payment.State.RELEASED
                and JournalEntry.Kind.RELEASE in kinds,
                f"订单 {order.pk}: 已完成但缺放款支付或凭证",
            )
        if payment is None:
            continue
        payments += 1
        if payment.state == Payment.State.HELD:
            held += payment.amount
        if payment.state in (Payment.State.HELD, Payment.State.RELEASED):
            captured += payment.amount
        expected_state = {
            Payment.State.PENDING: Order.State.RESERVED,
            Payment.State.HELD: Order.State.RESERVED,
            Payment.State.RELEASED: Order.State.COMPLETED,
            Payment.State.REFUNDED: Order.State.CANCELLED,
            Payment.State.FAILED: Order.State.CANCELLED,
        }
        expected_kinds = {
            Payment.State.PENDING: set(),
            Payment.State.HELD: {JournalEntry.Kind.PAYMENT},
            Payment.State.RELEASED: {JournalEntry.Kind.PAYMENT, JournalEntry.Kind.RELEASE},
            Payment.State.REFUNDED: {JournalEntry.Kind.PAYMENT, JournalEntry.Kind.REFUND},
            Payment.State.FAILED: set(),
        }
        report(
            "order_payment_consistency",
            expected_state.get(payment.state) == order.state
            and expected_kinds.get(payment.state) == kinds
            and payment.amount == order.agreed_price,
            f"订单 {order.pk}: {order.state} / {payment.state} / 凭证 {', '.join(sorted(kinds))}",
        )

    for name, code, expected in (
        ("escrow_liability", ESCROW, held),
        ("gateway_clearing", CLEARING, captured),
        ("revenue_fees", REVENUE, fees),
    ):
        observed = balances.get(code, ZERO)
        report(
            name,
            observed == expected and recomputed[code] == expected,
            f"{code}: 余额 {observed:.2f} / 分录 {recomputed[code]:.2f} / 业务应计 {expected:.2f}",
        )
    wallet_codes = {code for code in balances if code.startswith("user:")} | set(expected_wallet)
    for code in sorted(wallet_codes):
        report(
            "wallet_balances",
            balances.get(code, ZERO) == expected_wallet[code] == recomputed[code],
            f"{code}: 余额 {balances.get(code, ZERO):.2f} / 应计 {expected_wallet[code]:.2f}",
        )

    observed_days = {
        row.date: {field: getattr(row, field) for field in FIELDS} for row in DailyMetrics.objects.all()
    }
    for day in sorted(set(observed_days) | set(expected_days)):
        current = observed_days.get(day, dict.fromkeys(FIELDS, 0))
        expected = expected_days[day]
        for field in FIELDS:
            report(
                "daily_metrics",
                current[field] == expected[field],
                f"{day} {field}: 指标 {current[field]} / 分录 {expected[field]}",
            )

    stale = OutboxEvent.objects.filter(
        published_at__isnull=True,
        dead_at__isnull=True,
        created_at__lt=timezone.now() - timedelta(seconds=60),
    ).count()
    dead = OutboxEvent.objects.filter(dead_at__isnull=False).count()
    warnings = []
    if stale:
        warnings.append({"name": "outbox_backlog", "count": stale})
    if dead:
        warnings.append({"name": "outbox_dead_letters", "count": dead})
    return {
        "ok": all(item["passed"] for item in checks.values()),
        "checks": checks,
        "warnings": warnings,
        "summary": {
            "payments": payments,
            "journals": journal_count,
            "paid_count": paid_count,
            "released_count": release_count,
            "refund_count": refund_count,
            "escrow": amount_text(balances.get(ESCROW, ZERO)),
            "revenue": amount_text(balances.get(REVENUE, ZERO)),
            "gateway_clearing": amount_text(balances.get(CLEARING, ZERO)),
            "wallets": {code: amount_text(balances.get(code, ZERO)) for code in sorted(wallet_codes)},
        },
    }
