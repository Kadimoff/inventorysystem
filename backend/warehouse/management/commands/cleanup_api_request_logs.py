from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from warehouse.models import ApiRequestLog


class Command(BaseCommand):
    help = 'Delete old API request logs.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--days',
            type=int,
            default=30,
            help='Delete logs older than this many days (default: 30).',
        )

    def handle(self, *args, **options):
        days = max(int(options.get('days') or 30), 1)
        threshold = timezone.now() - timedelta(days=days)
        deleted, _ = ApiRequestLog.objects.filter(created_at__lt=threshold).delete()
        self.stdout.write(self.style.SUCCESS(f'Deleted API request logs: {deleted}'))
