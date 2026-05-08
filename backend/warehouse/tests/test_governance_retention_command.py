from datetime import timedelta
from io import StringIO

from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from warehouse.models import ApiIdempotencyKey, ApiRequestLog, AuditLog


class GovernanceRetentionCommandTests(TestCase):
    def setUp(self):
        self.recent_api = ApiRequestLog.objects.create(
            framework='rest',
            endpoint='/api/v1/products/',
            method='GET',
            status_code=200,
            duration_ms=10,
        )
        self.old_api = ApiRequestLog.objects.create(
            framework='rest',
            endpoint='/api/v1/products/',
            method='GET',
            status_code=200,
            duration_ms=10,
        )
        self.recent_idempotency = ApiIdempotencyKey.objects.create(
            key='idem-recent',
            endpoint='api.v1.movements.create',
            request_hash='hash-recent',
        )
        self.old_idempotency = ApiIdempotencyKey.objects.create(
            key='idem-old',
            endpoint='api.v1.movements.create',
            request_hash='hash-old',
        )
        self.recent_audit = AuditLog.objects.create(action='test_recent')
        self.old_audit = AuditLog.objects.create(action='test_old')

        old_time = timezone.now() - timedelta(days=40)
        ApiRequestLog.objects.filter(pk=self.old_api.pk).update(created_at=old_time)
        ApiIdempotencyKey.objects.filter(pk=self.old_idempotency.pk).update(created_at=old_time)
        AuditLog.objects.filter(pk=self.old_audit.pk).update(created_at=old_time)

    def test_dry_run_does_not_delete_rows(self):
        out = StringIO()
        call_command(
            'enforce_governance_retention',
            '--api-days',
            '30',
            '--audit-days',
            '30',
            '--dry-run',
            stdout=out,
        )
        self.assertEqual(ApiRequestLog.objects.count(), 2)
        self.assertEqual(ApiIdempotencyKey.objects.count(), 2)
        self.assertEqual(AuditLog.objects.count(), 2)
        self.assertIn('Dry-run mode. No rows deleted.', out.getvalue())

    def test_apply_deletes_only_old_rows(self):
        out = StringIO()
        call_command(
            'enforce_governance_retention',
            '--api-days',
            '30',
            '--audit-days',
            '30',
            stdout=out,
        )
        self.assertEqual(ApiRequestLog.objects.count(), 1)
        self.assertEqual(ApiIdempotencyKey.objects.count(), 1)
        self.assertEqual(AuditLog.objects.count(), 1)
        self.assertIn('Deleted ApiRequestLog rows: 1', out.getvalue())
        self.assertIn('Deleted ApiIdempotencyKey rows: 1', out.getvalue())
        self.assertIn('Deleted AuditLog rows: 1', out.getvalue())
