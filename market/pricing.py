"""Retrieve comparable sales with character bigram TF-IDF and cosine similarity."""

import logging
import math
import re
import unicodedata
from collections import Counter
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal
from statistics import median

from django.conf import settings
from django.db.models import Q
from django.utils import timezone

from .demo import DEMO_USERS
from .embeddings import QUERY_PREFIX, EmbeddingUnavailable, embed_texts
from .models import Order
from .observability import PRICING_RECALLS

PRICING_DAYS = 90
PRICING_MIN = 3
PRICING_LIMIT = 12
CANDIDATE_LIMIT = 300
MIN_SCORE = 0.16
SEMANTIC_MIN_SCORE = 0.66
LOGGER = logging.getLogger(__name__)


def bigrams(text):
    normalized = unicodedata.normalize("NFKC", text).casefold()
    compact = re.sub(r"[\W_]+", "", normalized)
    return Counter(compact[i : i + 2] for i in range(len(compact) - 1))


def lexical_scores(title, orders):
    tokens = [bigrams(entry.listing.title) for entry in orders]
    counts = Counter(token for row in tokens for token in row)

    def vector(row):
        weights = {
            key: freq * (1 + math.log((1 + len(tokens)) / (1 + counts[key]))) for key, freq in row.items()
        }
        norm = math.sqrt(sum(w * w for w in weights.values())) or 1
        return {key: w / norm for key, w in weights.items()}

    query = vector(bigrams(title))
    return [sum(query.get(key, 0) * weight for key, weight in vector(row).items()) for row in tokens]


def ranked_samples(scored):
    scored.sort(key=lambda row: row[0], reverse=True)
    return [
        {
            "title": order.listing.title,
            "date": order.closed_at,
            "price": order.agreed_price,
            "similarity": round(100 * min(1, max(0, score))),
            **extra,
        }
        for score, order, extra in scored[:PRICING_LIMIT]
    ]


def rank_sales(title, orders, *, min_score=MIN_SCORE):
    orders = list(orders)
    return ranked_samples(
        [
            (score, order, {})
            for order, score in zip(orders, lexical_scores(title, orders), strict=True)
            if score >= min_score
        ]
    )


def ranked_semantic(title, orders, min_score, mode, query_prefix, lexical_weight, semantic_min):
    if not orders:
        return []
    query = QUERY_PREFIX + title if query_prefix else title
    vector, *documents = embed_texts([query, *(order.listing.title for order in orders)])
    lexical = lexical_scores(title, orders)
    scored = []
    for order, lex, document in zip(orders, lexical, documents, strict=True):
        sem = min(1, max(0, sum(a * b for a, b in zip(vector, document, strict=True))))
        if sem < semantic_min and (mode == "embedding" or lex < min_score):
            continue
        score = sem if mode == "embedding" else lexical_weight * lex + (1 - lexical_weight) * sem
        scored.append(
            (
                score,
                order,
                {"lexical": round(100 * min(1, max(0, lex))), "semantic": round(100 * sem), "mode": mode},
            )
        )
    return ranked_samples(scored)


def candidate_sales(category, condition, demo, *, days=PRICING_DAYS):
    now = timezone.now()
    demo_order = Q(listing__is_demo=True) | Q(buyer__username__in=DEMO_USERS.values())
    return Order.objects.select_related("listing").filter(
        demo_order if demo else ~demo_order,
        state=Order.State.COMPLETED,
        closed_at__range=(now - timedelta(days=days), now),
        listing__category=category,
        listing__condition=condition,
    )


def estimate_price(
    *,
    category,
    condition,
    demo,
    title,
    min_score=MIN_SCORE,
    mode=None,
    query_prefix=None,
    lexical_weight=None,
    semantic_min=SEMANTIC_MIN_SCORE,
):
    candidates = list(
        candidate_sales(category, condition, demo).order_by("-closed_at", "-pk")[:CANDIDATE_LIMIT]
    )
    mode = mode or settings.SELL_PRICING_MODE
    if mode in {"hybrid", "embedding"}:
        try:
            samples = ranked_semantic(
                title,
                candidates,
                min_score,
                mode,
                settings.SELL_EMBED_QUERY_PREFIX if query_prefix is None else query_prefix,
                settings.SELL_PRICING_LEXICAL_WEIGHT if lexical_weight is None else lexical_weight,
                semantic_min,
            )
        except (EmbeddingUnavailable, TimeoutError) as exc:
            LOGGER.warning(
                "Embedding recall unavailable: %s (title length=%d)", type(exc).__name__, len(title)
            )
            samples = rank_sales(title, candidates, min_score=min_score)
            mode = "tfidf-fallback"
    else:
        samples = rank_sales(title, candidates, min_score=min_score)
        mode = "tfidf"
    prices = [sample["price"] for sample in samples]
    suggestion = None
    if len(prices) >= PRICING_MIN:
        suggestion = median(prices).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if mode != "embedding":
        PRICING_RECALLS.labels(mode).inc()
    return {
        "samples": samples,
        "suggestion": suggestion,
        "candidates": len(candidates),
        "low": min(prices, default=None),
        "high": max(prices, default=None),
        "mode": mode,
    }
