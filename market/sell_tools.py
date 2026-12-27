"""Aggregated read-only marketplace tools for an already validated draft."""

from decimal import ROUND_HALF_UP, Decimal
from statistics import median, quantiles

from .models import Listing
from .pricing import PRICING_MIN, candidate_sales

MONEY_UNIT = Decimal("0.01")


def price(value):
    return str(value.quantize(MONEY_UNIT, rounding=ROUND_HALF_UP))


def get_market_stats(category, condition, demo):
    prices = list(candidate_sales(category, condition, demo, days=30).values_list("agreed_price", flat=True))
    if len(prices) < PRICING_MIN:
        return {
            "available": False,
            "days": 30,
            "count": len(prices),
            "reason": "近 30 天同类同成色成交不足。",
        }
    low, _, high = quantiles(prices, n=4, method="inclusive")
    return {
        "available": True,
        "days": 30,
        "count": len(prices),
        "median": price(median(prices)),
        "p25": price(low),
        "p75": price(high),
    }


def list_active_competition(owner, category, demo):
    prices = list(
        Listing.objects.filter(state=Listing.State.ON_SALE, category=category, is_demo=demo)
        .exclude(seller_id=owner.pk)
        .values_list("price", flat=True)
    )
    if not prices:
        return {"available": False, "count": 0, "reason": "暂无其他卖家同类在售商品。"}
    return {
        "available": True,
        "count": len(prices),
        "min": price(min(prices)),
        "median": price(median(prices)),
    }
