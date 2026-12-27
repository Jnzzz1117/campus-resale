"""Retrieve comparable sales with character bigram TF-IDF and cosine similarity."""

import math
import re
import unicodedata
from collections import Counter
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal
from statistics import median

from django.db.models import Q
from django.utils import timezone

from .demo import DEMO_USERS
from .models import Order

PRICING_DAYS = 90
PRICING_MIN = 3
PRICING_LIMIT = 12
CANDIDATE_LIMIT = 300
MIN_SCORE = 0.16


def bigrams(text):
    normalized = unicodedata.normalize("NFKC", text).casefold()
    compact = re.sub(r"[\W_]+", "", normalized)
    return Counter(compact[i : i + 2] for i in range(len(compact) - 1))


def rank_sales(title, orders, *, min_score=MIN_SCORE):
    tokens = [bigrams(entry.listing.title) for entry in orders]
    counts = Counter(token for row in tokens for token in row)

    def vector(row):
        weights = {
            key: freq * (1 + math.log((1 + len(tokens)) / (1 + counts[key]))) for key, freq in row.items()
        }
        norm = math.sqrt(sum(w * w for w in weights.values())) or 1
        return {key: w / norm for key, w in weights.items()}

    query = vector(bigrams(title))
    ranked = []
    for order, row in zip(orders, tokens):
        score = sum(query.get(key, 0) * weight for key, weight in vector(row).items())
        if score >= min_score:
            ranked.append((score, order))
    ranked.sort(key=lambda pair: pair[0], reverse=True)
    return [
        {
            "title": order.listing.title,
            "date": order.closed_at,
            "price": order.agreed_price,
            "similarity": round(score * 100),
        }
        for score, order in ranked[:PRICING_LIMIT]
    ]


def estimate_price(*, category, condition, demo, title, min_score=MIN_SCORE):
    now = timezone.now()
    demo_order = Q(listing__is_demo=True) | Q(buyer__username__in=DEMO_USERS.values())
    candidates = list(
        Order.objects.select_related("listing")
        .filter(
            demo_order if demo else ~demo_order,
            state=Order.State.COMPLETED,
            closed_at__range=(now - timedelta(days=PRICING_DAYS), now),
            listing__category=category,
            listing__condition=condition,
        )
        .order_by("-closed_at", "-pk")[:CANDIDATE_LIMIT]
    )
    samples = rank_sales(title, candidates, min_score=min_score)
    prices = [sample["price"] for sample in samples]
    suggestion = None
    if len(prices) >= PRICING_MIN:
        suggestion = median(prices).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return {
        "samples": samples,
        "suggestion": suggestion,
        "candidates": len(candidates),
        "low": min(prices, default=None),
        "high": max(prices, default=None),
    }
