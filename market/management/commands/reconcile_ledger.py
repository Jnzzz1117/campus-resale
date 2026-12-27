import json

from django.core.management.base import BaseCommand, CommandError

from market.reconcile import collect_findings


class Command(BaseCommand):
    help = "Check mock payments, journals, account balances and the daily projection."

    def add_arguments(self, parser):
        parser.add_argument("--json", action="store_true")
        parser.add_argument("--strict", action="store_true")

    def handle(self, *args, **options):
        result = collect_findings()
        if options["json"]:
            self.stdout.write(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            for name, check in result["checks"].items():
                self.stdout.write(f"{name}: {'PASS' if check['passed'] else 'FAIL'}")
                for detail in check["details"]:
                    self.stdout.write(f"  {detail}")
            for warning in result["warnings"]:
                self.stdout.write(f"WARNING {warning['name']}: {warning['count']}")
            self.stdout.write(json.dumps(result["summary"], ensure_ascii=False))
        if not result["ok"] or options["strict"] and result["warnings"]:
            raise CommandError("Ledger reconciliation failed")
