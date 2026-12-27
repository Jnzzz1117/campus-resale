import json
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TransactionTestCase, override_settings

from .models import Listing, Order, OrderEvent


@override_settings(DEMO_MODE=True)
class ContentionCommandTests(TransactionTestCase):
    def test_one_winner_three_conflicts_and_cleanup(self):
        stdout = StringIO()
        call_command("loadtest_contention", buyers=4, rounds=1, stdout=stdout)
        self.assertIn('"success": 1', stdout.getvalue())
        self.assertIn('"conflict": 3', stdout.getvalue())
        self.assertFalse(Listing.objects.filter(demo_key__startswith="loadtest-").exists())
        self.assertFalse(Order.objects.exists())
        self.assertFalse(OrderEvent.objects.exists())

    def test_json_and_output_file_are_identical_and_users_safe(self):
        stdout = StringIO()
        with TemporaryDirectory() as folder:
            proof = Path(folder) / "result.json"
            call_command("loadtest_contention", "--json", buyers=4, rounds=1, output=proof, stdout=stdout)
            result = json.loads(stdout.getvalue())
            self.assertEqual(result, json.loads(proof.read_text(encoding="utf-8")))
        self.assertTrue(result["summary"]["ok"])
        users = get_user_model().objects.filter(username__startswith="loadtest_")
        self.assertEqual(users.count(), 5)
        self.assertTrue(all(user.is_active and not user.has_usable_password() for user in users))

    @override_settings(DEMO_MODE=False)
    def test_refuses_nondemo_database(self):
        with self.assertRaises(CommandError):
            call_command("loadtest_contention", buyers=4, rounds=1, stdout=StringIO())
        self.assertFalse(get_user_model().objects.exists())
