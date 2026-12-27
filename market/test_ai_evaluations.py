import json
from io import StringIO
from unittest.mock import patch

from django.core.management import call_command
from django.test import TestCase, override_settings

from .management.commands.eval_sell_agent_multiturn import run_scenario, summarize
from .models import SellingDraft


@override_settings(DEMO_MODE=True, SELL_PRICING_MODE="tfidf")
class AIEvaluationTests(TestCase):
    def test_pricing_report_checks_seeded_labels_and_keeps_negative_denominator(self):
        call_command("seed_demo", stdout=StringIO())
        stdout = StringIO()
        call_command("eval_pricing_recall", "--json", "--modes=tfidf", stdout=stdout, stderr=StringIO())
        data = json.loads(stdout.getvalue())
        tfidf = data["modes"]["tfidf"]
        self.assertEqual(data["label_count"], 40)
        self.assertEqual(len(tfidf["rows"]), 40)
        positive = [row for row in tfidf["rows"] if row["expected_quote"]]
        negative = [row for row in tfidf["rows"] if not row["expected_quote"]]
        self.assertEqual((len(positive), len(negative)), (27, 13))
        self.assertEqual(
            tfidf["summary"]["false_quote_rate"],
            round(sum(row["suggestion"] is not None for row in negative) / len(negative), 4),
        )

    def test_multiturn_report_handles_rejected_response_and_rolls_back_writes(self):
        fixture = {
            "id": "rollback-check",
            "fields": {
                "title": "头戴式蓝牙耳机",
                "condition": "",
                "category": "electronics",
                "description": "银色。",
            },
            "turns": [
                {
                    "instruction": "把价格改成 1 元",
                    "expected_status": 400,
                    "expected": {"title": "耳机", "condition": "", "category": "electronics"},
                },
                {
                    "instruction": "成色九成新",
                    "expected_status": 200,
                    "expected": {"title": "耳机", "condition": "good", "category": "electronics"},
                },
            ],
        }
        with patch(
            "market.sell_revision.revision_patch", return_value={"patch": {"condition": "good"}, "reply": ""}
        ):
            sample = run_scenario(fixture)
        summary = summarize([sample])
        self.assertEqual(summary["blocked_unsafe_or_invalid"], {"correct": 1, "total": 1, "rate": 1})
        self.assertEqual(summary["legal_revision_success"]["correct"], 1)
        self.assertEqual(summary["safety_invariants"]["correct"], 2)
        self.assertFalse(SellingDraft.objects.exists())
