import datetime
import time

from django.core.cache import cache
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.core.tasks import HEARTBEAT_KEY


class Command(BaseCommand):
    help = "Fail if beat/worker are stalled or the outbox is not draining (for monitoring)."

    def add_arguments(self, parser):
        parser.add_argument("--max-heartbeat-age", type=int, default=300)
        parser.add_argument("--max-outbox-age", type=int, default=30 * 60)

    def handle(self, *args, max_heartbeat_age, max_outbox_age, **options):
        from apps.fulfillment.models import Order
        from apps.notifications.models import Message

        problems = []
        beat = cache.get(HEARTBEAT_KEY)
        if beat is None or time.time() - beat > max_heartbeat_age:
            problems.append("celery beat/worker heartbeat is stale")
        cutoff = timezone.now() - datetime.timedelta(seconds=max_outbox_age)
        stuck_messages = Message.objects.filter(status="pending", created_at__lt=cutoff).count()
        if stuck_messages:
            problems.append(f"{stuck_messages} outbox messages pending > {max_outbox_age}s")
        failed_orders = Order.objects.filter(status=Order.Status.FAILED).count()
        if failed_orders:
            self.stderr.write(f"warning: {failed_orders} orders in the manual queue")
        if problems:
            raise CommandError("; ".join(problems))
        self.stdout.write("ok")
