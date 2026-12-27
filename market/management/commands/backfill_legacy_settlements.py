from django.core.management.base import BaseCommand

from market.legacy_settlements import backfill_order
from market.models import Order


class Command(BaseCommand):
    help = "Record payments and releases for completed legacy orders without emitting notifications."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, **options):
        ids = Order.objects.filter(state=Order.State.COMPLETED, payment__isnull=True).values_list(
            "pk", flat=True
        )
        if options["dry_run"]:
            self.stdout.write(f"Eligible legacy settlements: {ids.count()} (dry-run)")
            return
        total = sum(backfill_order(pk) for pk in list(ids))
        self.stdout.write(f"Backfilled legacy settlements: {total}")
