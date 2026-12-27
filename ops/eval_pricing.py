"""Measure sensitivity to the catalog pricing threshold on the local demo database."""

import json
import os
from datetime import datetime, timezone

import django

THRESHOLDS = (0.10, 0.16, 0.22, 0.30)
CASES = [
    ("头戴式蓝牙耳机", "electronics", "good"),
    ("蓝牙耳机", "electronics", "good"),
    ("降噪头戴耳麦", "electronics", "good"),
    ("奶油绿机械键盘", "electronics", "like_new"),
    ("暖光宿舍台灯", "dorm", "good"),
    ("录音笔", "electronics", "good"),
    # Exploratory boundary cases selected by inspecting threshold sensitivity.
    ("头戴无线蓝牙耳机新款", "electronics", "good"),
    ("头戴双模电竞耳机", "electronics", "good"),
    ("键盘保护套奶油绿款", "electronics", "like_new"),
]


def main():
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "campus_market.settings")
    django.setup()
    from market.pricing import MIN_SCORE, estimate_price

    cases = []
    for title, category, condition in CASES:
        results = []
        for threshold in THRESHOLDS:
            estimate = estimate_price(
                title=title,
                category=category,
                condition=condition,
                demo=True,
                min_score=threshold,
                mode="tfidf",
            )
            results.append(
                {
                    "min_score": threshold,
                    "candidates": estimate["candidates"],
                    "matches": len(estimate["samples"]),
                    "suggested_cny": str(estimate["suggestion"])
                    if estimate["suggestion"] is not None
                    else None,
                }
            )
        cases.append({"title": title, "category": category, "condition": condition, "results": results})

    print(
        json.dumps(
            {
                "measured_at_utc": datetime.now(timezone.utc).isoformat(),
                "dataset": "local_simulated_sales",
                "default_min_score": MIN_SCORE,
                "cases": cases,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
