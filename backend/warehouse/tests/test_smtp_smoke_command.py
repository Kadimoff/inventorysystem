from io import StringIO

from django.core import mail
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings


class SmtpSmokeCommandTests(TestCase):
    @override_settings(
        EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
        DEFAULT_FROM_EMAIL='noreply@test.local',
    )
    def test_smtp_smoke_sends_email(self):
        out = StringIO()
        call_command('smtp_smoke', '--to', 'user@example.com', stdout=out)

        self.assertIn('SMTP smoke OK', out.getvalue())
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ['user@example.com'])
        self.assertEqual(mail.outbox[0].from_email, 'noreply@test.local')

    @override_settings(EMAIL_BACKEND='not.a.real.backend')
    def test_smtp_smoke_raises_command_error_on_backend_failure(self):
        with self.assertRaises(CommandError):
            call_command('smtp_smoke', '--to', 'user@example.com')
