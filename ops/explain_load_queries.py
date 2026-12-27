"""Capture the MySQL optimizer plans for four demo workloads."""

import json
import os
from datetime import timedelta

import django
from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import connection
from django.db.models import Q
from django.utils import timezone


def explain(queryset):
    sql, params = queryset.query.sql_with_params()
    with connection.cursor() as cursor:
        cursor.execute("EXPLAIN " + sql, params)
        columns = [description[0] for description in cursor.description]
        keys = ("table", "type", "key", "rows", "Extra")
        return [{name: row[columns.index(name)] for name in keys} for row in cursor.fetchall()]


def main():
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "campus_market.settings")
    django.setup()
    from market.demo import DEMO_USERS
    from market.live import participating_orders
    from market.models import Category, Condition, JournalEntry, Listing, Order, Posting
    from market.pricing import CANDIDATE_LIMIT, PRICING_DAYS

    if not settings.DEMO_MODE or connection.vendor != "mysql":
        raise SystemExit("The EXPLAIN snapshot requires the demo MySQL database.")
    buyer = get_user_model().objects.get(username=DEMO_USERS["buyer"])
    catalog = (
        Listing.objects.filter(state=Listing.State.ON_SALE, category=Category.ELECTRONICS)
        .select_related("seller")
        .order_by("-created_at", "-pk")[:9]
    )
    orders = (
        participating_orders(buyer)
        .exclude(listing__demo_key__startswith="historical-")
        .select_related("listing", "listing__seller", "buyer", "payment")[:12]
    )
    now = timezone.now()
    demo_order = Q(listing__is_demo=True) | Q(buyer__username__in=DEMO_USERS.values())
    pricing = (
        Order.objects.select_related("listing")
        .filter(
            demo_order,
            state=Order.State.COMPLETED,
            closed_at__range=(now - timedelta(days=PRICING_DAYS), now),
            listing__category=Category.ELECTRONICS,
            listing__condition=Condition.GOOD,
        )
        .order_by("-closed_at", "-pk")[:CANDIDATE_LIMIT]
    )
    journals = JournalEntry.objects.select_related("order__listing")
    journal_ids = list(journals.values_list("pk", flat=True))
    postings = Posting.objects.select_related("account").filter(journal_id__in=journal_ids)
    proof = {
        "database": connection.vendor,
        "table_counts": {
            "listings": Listing.objects.count(),
            "orders": Order.objects.count(),
            "journals": len(journal_ids),
            "postings": Posting.objects.count(),
        },
        "catalog": explain(catalog),
        "orders": explain(orders),
        "pricing": explain(pricing),
        "reconciliation": {
            "journals": explain(journals),
            "postings": explain(postings) if journal_ids else [],
        },
    }
    print(json.dumps(proof, indent=2))


if __name__ == "__main__":
    main()
