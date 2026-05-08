from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone

from warehouse.models import ApiIdempotencyKey, ApiRequestLog, AuditLog


class Command(BaseCommand):
    help = 'Apply governance retention policy for API request logs and audit logs.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--api-days',
            type=int,
            default=int(getattr(settings, 'API_REQUEST_LOG_RETENTION_DAYS', 30)),
            help='Retention window (days) for ApiRequestLog records.',
        )
        parser.add_argument(
            '--idempotency-days',
            type=int,
            default=int(getattr(settings, 'API_IDEMPOTENCY_RETENTION_DAYS', 30)),
            help='Retention window (days) for ApiIdempotencyKey records.',
        )
        parser.add_argument(
            '--audit-days',
            type=int,
            default=int(getattr(settings, 'AUDIT_LOG_RETENTION_DAYS', 365)),
            help='Retention window (days) for AuditLog records.',
        )
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='Show counts only, do not delete data.',
        )

    def handle(self, *args, **options):
        api_days = max(int(options.get('api_days') or 0), 1)
        idempotency_days = max(int(options.get('idempotency_days') or 0), 1)
        audit_days = max(int(options.get('audit_days') or 0), 1)
        dry_run = bool(options.get('dry_run'))

        now = timezone.now()
        api_threshold = now - timedelta(days=api_days)
        idempotency_threshold = now - timedelta(days=idempotency_days)
        audit_threshold = now - timedelta(days=audit_days)

        api_qs = ApiRequestLog.objects.filter(created_at__lt=api_threshold)
        idempotency_qs = ApiIdempotencyKey.objects.filter(created_at__lt=idempotency_threshold)
        audit_qs = AuditLog.objects.filter(created_at__lt=audit_threshold)
        api_count = api_qs.count()
        idempotency_count = idempotency_qs.count()
        audit_count = audit_qs.count()

        self.stdout.write(f'ApiRequestLog retention days: {api_days} | candidates: {api_count}')
        self.stdout.write(
            f'ApiIdempotencyKey retention days: {idempotency_days} | candidates: {idempotency_count}'
        )
        self.stdout.write(f'AuditLog retention days: {audit_days} | candidates: {audit_count}')

        if dry_run:
            self.stdout.write('Dry-run mode. No rows deleted.')
            return

        api_deleted, _ = api_qs.delete()
        idempotency_deleted, _ = idempotency_qs.delete()
        audit_deleted, _ = audit_qs.delete()
        self.stdout.write(self.style.SUCCESS(f'Deleted ApiRequestLog rows: {api_deleted}'))
        self.stdout.write(self.style.SUCCESS(f'Deleted ApiIdempotencyKey rows: {idempotency_deleted}'))
        self.stdout.write(self.style.SUCCESS(f'Deleted AuditLog rows: {audit_deleted}'))
