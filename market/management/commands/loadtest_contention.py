"""Exercise single-listing reservation contention against a demo database."""

import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from math import ceil
from pathlib import Path
from statistics import median
from threading import Barrier
from time import perf_counter
from uuid import uuid4

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import close_old_connections, connections, transaction

from market.models import Listing, Order
from market.services import OrderConflict, reserve_listing


@transaction.atomic
def demo_users(buyers):
    users = get_user_model()
    accounts = []
    for name in ["loadtest_seller", *(f"loadtest_buyer_{index:02}" for index in range(1, buyers + 1))]:
        user, created = users.objects.get_or_create(username=name, defaults={"is_active": True})
        if not created and user.has_usable_password():
            raise CommandError(f"Existing account {name} has a usable password")
        if created:
            user.set_unusable_password()
        user.is_active = True
        user.save(update_fields=["is_active", "password"])
        accounts.append(user)
    return accounts[0], accounts[1:]


def timings(values):
    ordered = sorted(values)
    return {
        "p50_ms": round(median(ordered), 3),
        "p95_ms": round(ordered[ceil(len(ordered) * 0.95) - 1], 3),
        "worst_ms": round(ordered[-1], 3),
    }


def one_round(seller, buyers):
    listing = Listing.objects.create(
        seller=seller,
        title="压测预订临时商品",
        price=Decimal("10.00"),
        category="books",
        condition="good",
        is_demo=True,
        demo_key=f"loadtest-{uuid4().hex}",
    )
    barrier = Barrier(len(buyers))

    def attempt(buyer):
        close_old_connections()
        started = perf_counter()
        error = None
        try:
            barrier.wait(timeout=15)
            started = perf_counter()
            _, created = reserve_listing(listing_id=listing.pk, buyer=buyer, version=1)
            result = "success" if created else "idempotent"
        except OrderConflict:
            result = "conflict"
        except Exception as exc:
            result, error = "error", type(exc).__name__
        finally:
            connections.close_all()
        return result, 1000 * (perf_counter() - started), error

    try:
        with ThreadPoolExecutor(max_workers=len(buyers)) as pool:
            results = list(pool.map(attempt, buyers))
        listing.refresh_from_db()
        occurrences = Counter(result for result, _, _ in results)
        counts = {name: occurrences[name] for name in ("success", "conflict", "idempotent", "error")}
        orders = list(Order.objects.filter(listing=listing).values_list("buyer_id", flat=True))
        buyer_ids = {buyer.pk for buyer in buyers}
        ok = (
            counts["success"] == 1
            and counts["conflict"] == len(buyers) - 1
            and len(orders) == 1
            and orders[0] in buyer_ids
            and listing.state == Listing.State.RESERVED
        )
        values = [duration for _, duration, _ in results]
        errors = dict(Counter(error for _, _, error in results if error is not None))
        return {
            **counts,
            "orders": len(orders),
            "listing_state": listing.state,
            "ok": ok,
            "errors": errors,
            **timings(values),
        }, values
    finally:
        with transaction.atomic():
            orders = Order.objects.filter(listing=listing)
            orders.filter(buyer_id__in=[buyer.pk for buyer in buyers], payment__isnull=True).delete()
            if not orders.exists():
                listing.delete()


class Command(BaseCommand):
    help = "Race demo buyers against a fresh listing per round and clean up the test orders."

    def add_arguments(self, parser):
        parser.add_argument("--buyers", type=int, default=64)
        parser.add_argument("--rounds", type=int, default=5)
        parser.add_argument("--output", type=Path)
        parser.add_argument("--json", action="store_true")

    def handle(self, *args, **options):
        if not settings.DEMO_MODE:
            raise CommandError("Reservation load test requires the local demo mode")
        buyer_count, rounds = options["buyers"], options["rounds"]
        if not 2 <= buyer_count <= 128 or not 1 <= rounds <= 30:
            raise CommandError("Use 2–128 buyers and 1–30 rounds")
        seller, buyers = demo_users(buyer_count)
        rows, all_durations = [], []
        for index in range(1, rounds + 1):
            row, values = one_round(seller, buyers)
            rows.append({"round": index, **row})
            all_durations.extend(values)
        summary = {
            "rounds": rounds,
            "buyers": buyer_count,
            "ok": all(row["ok"] for row in rows),
            **timings(all_durations),
        }
        report = {"rounds": rows, "summary": summary}
        text = json.dumps(report, indent=2)
        if options["output"]:
            options["output"].write_text(text + "\n", encoding="utf-8")
        if options["json"]:
            self.stdout.write(text)
        else:
            for row in rows:
                self.stdout.write("Round " + json.dumps(row))
            self.stdout.write("Summary " + json.dumps(summary))
        if not summary["ok"]:
            raise CommandError("Reservation consistency assertion failed")
