from datetime import timedelta
from io import StringIO

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone
from rest_framework.authtoken.models import Token

from warehouse.models import ApiRequestLog


class TokenLifecycleCommandTests(TestCase):
    def setUp(self):
        self.keep_user = User.objects.create_user(username='token_keep')
        self.stale_user = User.objects.create_user(username='token_stale')
        self.disabled_user = User.objects.create_user(username='token_disabled', is_active=False)
        self.superuser = User.objects.create_user(
            username='token_root',
            is_staff=True,
            is_superuser=True,
        )

        self.keep_token = Token.objects.create(user=self.keep_user)
        self.stale_token = Token.objects.create(user=self.stale_user)
        self.disabled_token = Token.objects.create(user=self.disabled_user)
        self.super_token = Token.objects.create(user=self.superuser)

        now = timezone.now()
        old_time = now - timedelta(days=120)
        recent_time = now - timedelta(days=5)
        Token.objects.filter(pk=self.stale_token.pk).update(created=old_time)
        Token.objects.filter(pk=self.disabled_token.pk).update(created=recent_time)
        Token.objects.filter(pk=self.super_token.pk).update(created=old_time)

        ApiRequestLog.objects.create(
            framework='rest',
            endpoint='/api/v1/products/',
            method='GET',
            status_code=200,
            duration_ms=12,
            user=self.keep_user,
        )

    def test_dry_run_keeps_tokens(self):
        out = StringIO()
        call_command(
            'enforce_token_lifecycle',
            '--max-age-days',
            '30',
            '--inactive-days',
            '30',
            '--dry-run',
            stdout=out,
        )
        self.assertEqual(Token.objects.count(), 4)
        self.assertIn('Dry-run mode. No tokens revoked.', out.getvalue())

    def test_apply_revokes_stale_and_disabled_tokens(self):
        out = StringIO()
        call_command(
            'enforce_token_lifecycle',
            '--max-age-days',
            '30',
            '--inactive-days',
            '30',
            stdout=out,
        )
        self.assertFalse(Token.objects.filter(pk=self.stale_token.pk).exists())
        self.assertFalse(Token.objects.filter(pk=self.disabled_token.pk).exists())
        self.assertTrue(Token.objects.filter(pk=self.keep_token.pk).exists())
        self.assertTrue(Token.objects.filter(pk=self.super_token.pk).exists())
        self.assertIn('Revoked tokens: 2', out.getvalue())

    def test_include_superusers_revokes_superuser_tokens(self):
        out = StringIO()
        call_command(
            'enforce_token_lifecycle',
            '--max-age-days',
            '30',
            '--inactive-days',
            '30',
            '--include-superusers',
            stdout=out,
        )
        self.assertFalse(Token.objects.filter(pk=self.super_token.pk).exists())
        self.assertIn('Revoked tokens: 3', out.getvalue())
