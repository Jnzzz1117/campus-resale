"""Compare retrieval and quote quality against annotated demo sales."""

import json
import math
from decimal import Decimal
from pathlib import Path
from statistics import mean
from time import perf_counter

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from market.embeddings import QUERY_PREFIX, EmbeddingUnavailable, embed_texts
from market.pricing import SEMANTIC_MIN_SCORE, candidate_sales, estimate_price

MODES = {"tfidf", "embedding", "hybrid"}
DEFAULT_LABELS = Path(settings.BASE_DIR) / "ops" / "pricing-recall-labels.json"


def metrics(rows):
    positives = [row for row in rows if row["expected_quote"]]
    negatives = [row for row in rows if not row["expected_quote"]]
    matched = [row for row in positives if row["suggestion"] is not None]
    durations = sorted(row["ms"] for row in rows)

    def average(values):
        values = list(values)
        return round(mean(values), 4) if values else None

    return {
        "queries": len(rows),
        "recall_at_5": average(row["recall_at_5"] for row in positives),
        "mrr": average(row["reciprocal_rank"] for row in positives),
        "hit_at_1": average(row["hit_at_1"] for row in positives),
        "quote_coverage": average(row["suggestion"] is not None for row in positives),
        "false_quote_rate": average(row["suggestion"] is not None for row in negatives),
        "mae_cny": average(row["absolute_error_cny"] for row in matched),
        "mean_ms": average(durations),
        "p95_ms": durations[math.ceil(len(durations) * 0.95) - 1],
        "fallbacks": sum(row["actual_mode"] == "tfidf-fallback" for row in rows),
    }


def score(case, result, elapsed):
    relevant = {item["title"] for item in case["relevant"]}
    titles = [sample["title"] for sample in result["samples"]]
    rank = next((i for i, title in enumerate(titles, 1) if title in relevant), None)
    quote = result["suggestion"]
    reference = case["expected_price"]
    return {
        "id": case["id"],
        "expected_quote": case["expected_quote"],
        "actual_mode": result["mode"],
        "suggestion": str(quote) if quote is not None else None,
        "absolute_error_cny": float(abs(Decimal(reference) - quote))
        if reference is not None and quote is not None
        else None,
        "matches": len(titles),
        "top_5": titles[:5],
        "recall_at_5": len(set(titles[:5]) & relevant) / len(relevant) if relevant else None,
        "reciprocal_rank": 1 / rank if rank else 0,
        "hit_at_1": rank == 1,
        "ms": round(elapsed * 1000, 3),
    }


class Command(BaseCommand):
    help = "Evaluate price recall against annotated titles in the demo database."

    def add_arguments(self, parser):
        parser.add_argument("--json", action="store_true")
        parser.add_argument("--modes", default="tfidf,embedding,hybrid")
        parser.add_argument("--labels", type=Path, default=DEFAULT_LABELS)
        parser.add_argument("--query-prefix", choices=("on", "off"))
        parser.add_argument("--weight", type=float, default=settings.SELL_PRICING_LEXICAL_WEIGHT)
        parser.add_argument("--semantic-min", type=float, default=SEMANTIC_MIN_SCORE)

    def handle(self, *args, **options):
        if not settings.DEMO_MODE:
            raise CommandError("Demo mode is required for this evaluation.")
        modes = options["modes"].split(",")
        if not set(modes) <= MODES or len(modes) != len(set(modes)):
            raise CommandError("Choose distinct modes from tfidf,embedding,hybrid.")
        weight = options["weight"]
        semantic_min = options["semantic_min"]
        if not 0 <= weight <= 1 or not 0 <= semantic_min <= 1:
            raise CommandError("Weights and thresholds must be between 0 and 1.")
        prefix = (
            settings.SELL_EMBED_QUERY_PREFIX
            if options["query_prefix"] is None
            else options["query_prefix"] == "on"
        )
        labels = json.loads(options["labels"].read_text(encoding="utf-8"))
        if not labels:
            raise CommandError("The evaluation requires at least one query.")
        pools = {}
        queries = []
        for case in labels:
            pair = case["category"], case["condition"]
            if pair not in pools:
                pools[pair] = set(candidate_sales(*pair, True).values_list("listing__title", flat=True))
            if case["sample"] != "demo" or not {item["title"] for item in case["relevant"]} <= pools[pair]:
                raise CommandError(f"{case['id']} references titles outside its current demo pool.")
            if pools[pair]:
                queries.append((QUERY_PREFIX if prefix else "") + case["title"])
        if any(mode != "tfidf" for mode in modes):
            try:
                embed_texts([*queries, *sorted(set().union(*pools.values()))])
            except EmbeddingUnavailable as exc:
                raise CommandError(f"Unable to prewarm semantic evaluation: {exc}") from exc

        runs = {}
        for mode in modes:
            self.stderr.write(f"Evaluating {mode} on {len(labels)} queries")
            rows = []
            for case in labels:
                started = perf_counter()
                result = estimate_price(
                    title=case["title"],
                    category=case["category"],
                    condition=case["condition"],
                    demo=True,
                    mode=mode,
                    query_prefix=prefix,
                    lexical_weight=weight,
                    semantic_min=semantic_min,
                )
                rows.append(score(case, result, perf_counter() - started))
            runs[mode] = {"summary": metrics(rows), "rows": rows}

        result = {
            "label_count": len(labels),
            "query_prefix": prefix,
            "weight": weight,
            "semantic_min": semantic_min,
            "semantic_pre_warm": True,
            "modes": runs,
        }
        if options["json"]:
            self.stdout.write(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            for mode, data in runs.items():
                self.stdout.write(f"{mode}: {json.dumps(data['summary'])}")
