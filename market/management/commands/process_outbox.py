from django.core.management.base import BaseCommand, CommandError

from market.models import OutboxEvent
from market.outbox import pending_events, relay_once


class Command(BaseCommand):
    help = "Publish pending outbox events, bounded by --limit."

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=100)

    def handle(self, *args, **options):
        limit = options["limit"]
        if limit < 1:
            raise CommandError("--limit must be positive")
        published = 0
        while published < limit:
            count = relay_once(batch_size=min(100, limit - published))
            if not count:
                break
            published += count
        failed = pending_events().filter(attempts__gt=0).count()
        dead = OutboxEvent.objects.filter(dead_at__isnull=False).count()
        self.stdout.write(f"Published: {published}; retryable failures: {failed}; dead letters: {dead}")
