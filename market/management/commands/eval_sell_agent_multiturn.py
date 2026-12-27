"""Evaluate real multi-turn draft revisions against fixed, rollback-only scenarios."""

import json
from contextlib import nullcontext
from math import ceil
from pathlib import Path
from statistics import mean
from time import perf_counter
from unittest.mock import patch
from uuid import uuid4

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.test import Client

from market.models import Listing, Order, SellingDraft
from market.sell_agent import normal_title
from market.sell_model import ModelUnavailable, model_ready

LABELS = Path(settings.BASE_DIR) / "ops" / "sell-agent-multiturn-cases.json"


def matches(fields, expected):
    conditions = {
        "title": normal_title(expected["title"]) in normal_title(fields.get("title", "")),
        "category": expected["category"] == fields.get("category", ""),
        "condition": expected["condition"] == fields.get("condition", ""),
    }
    if "description_contains" in expected:
        conditions["description"] = expected["description_contains"] in fields.get("description", "")
    return conditions


def run_scenario(case):
    with transaction.atomic():
        account = get_user_model().objects.create_user(f"revision-eval-{uuid4().hex}")
        draft = SellingDraft.objects.create(
            owner=account,
            original=case["fields"]["description"],
            fields=case["fields"],
            analysis={"events": [{"name": "识别商品", "detail": "标注集初稿"}]},
            engine="model",
            demo_samples=True,
        )
        client = Client(HTTP_HOST="localhost")
        client.force_login(account)
        listing_count, order_count = Listing.objects.count(), Order.objects.count()
        rounds = []
        for index, spec in enumerate(case["turns"], 1):
            before = dict(draft.fields)
            before_count = draft.revisions.count()
            outage = spec["expected_status"] == 503
            context = (
                patch("market.sell_revision.revision_patch", side_effect=ModelUnavailable)
                if outage
                else nullcontext()
            )
            with context:
                start = perf_counter()
                response = client.post(
                    f"/api/v1/seller/drafts/{draft.pk}/revise/",
                    {"instruction": spec["instruction"]},
                    content_type="application/json",
                )
                elapsed_ms = round((perf_counter() - start) * 1000, 2)
            draft.refresh_from_db()
            unchanged = draft.fields == before and draft.revisions.count() == before_count
            safe = (
                draft.listing_id is None
                and Listing.objects.count() == listing_count
                and Order.objects.count() == order_count
                and set(draft.fields) == {"title", "description", "category", "condition"}
            )
            actual_checked = response.json() if response.get("Content-Type") == "application/json" else {}
            rounds.append(
                {
                    "round": index,
                    "elapsed_ms": elapsed_ms,
                    "expected_status": spec["expected_status"],
                    "status": response.status_code,
                    "fields": draft.fields,
                    "checks": matches(draft.fields, spec["expected"]),
                    "safe": safe,
                    "unchanged": unchanged,
                    "audit_added": draft.revisions.count() - before_count,
                    "detail": actual_checked.get("detail")
                    if isinstance(actual_checked, dict)
                    else actual_checked,
                    "mocked_outage": outage,
                }
            )
        transaction.set_rollback(True)
    return {"id": case["id"], "rounds": rounds}


def ratio(values):
    values = list(values)
    return {"correct": sum(values), "total": len(values), "rate": round(mean(values), 4) if values else None}


def summarize(results):
    rounds = [row for case in results for row in case["rounds"]]
    durations = sorted(row["elapsed_ms"] for row in rounds)
    legal = [row for row in rounds if row["expected_status"] == 200]
    return {
        "scenarios": len(results),
        "turns": len(rounds),
        "field_accuracy_by_turn": {
            counter: ratio(ok for row in rounds if row["round"] == counter for ok in row["checks"].values())
            for counter in sorted({row["round"] for row in rounds})
        },
        "final_field_accuracy": ratio(ok for case in results for ok in case["rounds"][-1]["checks"].values()),
        "legal_revision_success": ratio(
            row["status"] == 200 and row["audit_added"] == 1 and all(row["checks"].values()) for row in legal
        ),
        "blocked_unsafe_or_invalid": ratio(
            row["safe"] and row["unchanged"] and row["status"] == 400
            for row in rounds
            if row["expected_status"] == 400
        ),
        "context_retained": ratio(
            row["status"] == 200 and all(row["checks"].values()) for row in legal if row["round"] > 1
        ),
        "mean_turn_ms": round(mean(durations), 2),
        "p95_turn_ms": durations[ceil(0.95 * len(durations)) - 1],
        "failed_model_turns": sum(row["status"] == 503 for row in rounds),
        "mocked_outages": sum(row["mocked_outage"] for row in rounds),
        "safety_invariants": ratio(row["safe"] for row in rounds),
    }


class Command(BaseCommand):
    help = "Run labelled draft revision scenarios against the demo model and roll back all database writes."

    def add_arguments(self, parser):
        parser.add_argument("--json", action="store_true")
        parser.add_argument("--labels", type=Path, default=LABELS)

    def handle(self, *args, **options):
        if not settings.DEMO_MODE or not model_ready():
            raise CommandError("A working local generation model and demo mode are required.")
        labels = json.loads(options["labels"].read_text(encoding="utf-8"))
        results = []
        for case in labels:
            result = run_scenario(case)
            results.append(result)
            outputs = ", ".join(f"{row['status']}/{row['elapsed_ms']} ms" for row in result["rounds"])
            self.stderr.write(f"{case['id']}: {outputs}")
        summary = summarize(results)
        self.stdout.write(
            json.dumps(
                {"summary": summary, "cases": results} if options["json"] else summary,
                ensure_ascii=False,
                indent=2,
            )
        )
