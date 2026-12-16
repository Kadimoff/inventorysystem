"""Notification mail runs off the request (``warehouse.mail_outbox``).

A gated backend stands in for a slow SMTP server: it holds every send until
the test opens the gate, so "the request finished before any mail went out"
is checked deterministically rather than by timing.
"""

import smtplib
import threading

from django.core import mail
from django.core.mail.backends.base import BaseEmailBackend
from django.test import TestCase, override_settings

from warehouse import mail_outbox
from warehouse.models import RegistrationRequest, Student

from .test_registration_review import make_registration

GATED = 'warehouse.tests.test_mail_outbox.GatedBackend'
FAILING = 'warehouse.tests.test_mail_outbox.FailingBackend'


class GatedBackend(BaseEmailBackend):
    gate = threading.Event()
    sent: list[str] = []
    waited_out = False
    lock = threading.Lock()

    @classmethod
    def reset(cls):
        cls.gate = threading.Event()
        cls.sent = []
        cls.waited_out = False

    def send_messages(self, messages):
        if not type(self).gate.wait(timeout=3):
            # only reachable when a send blocks the request (the bug this guards against)
            type(self).waited_out = True
        with type(self).lock:
            for message in messages:
                type(self).sent.extend(message.to)
        return len(messages)


class FailingBackend(BaseEmailBackend):
    def send_messages(self, messages):
        raise smtplib.SMTPServerDisconnected('Connection unexpectedly closed')


@override_settings(
    FRONTEND_PUBLIC_URL='https://hub.example.test',
    DEFAULT_FROM_EMAIL='hub@example.test',
    NOTIFICATION_MAIL_ASYNC=True,
    API_RATE_LIMIT_PER_MINUTE=0,
    API_RATE_LIMIT_ADMIN_PER_MINUTE=0,
)
class MailOutboxTests(TestCase):
    def setUp(self):
        GatedBackend.reset()
        self.addCleanup(GatedBackend.gate.set)  # never leave the worker parked on a closed gate
        self.addCleanup(mail_outbox.flush, 5)

    def _bulk_approve(self, rows):
        from django.contrib.auth.models import User

        root = User.objects.create_superuser('root', 'root@example.test', 'x')
        self.client.force_login(root)
        return self.client.post('/ideas/', {
            'action': 'bulk_registration_requests',
            'bulk_registration_action': 'status',
            'bulk_registration_status': RegistrationRequest.Status.APPROVED,
            'bulk_registration_review_note': '',
            'registration_request_ids': [str(rr.pk) for _, rr in rows],
        })

    @override_settings(EMAIL_BACKEND=GATED)
    def test_bulk_approval_does_not_wait_for_smtp(self):
        rows = [make_registration(name) for name in ('aysel', 'murad', 'leyla', 'tural')]
        with self.captureOnCommitCallbacks(execute=True):
            response = self._bulk_approve(rows)

        # the request and every commit are done; no mail has left yet
        self.assertEqual(response.status_code, 302)
        self.assertEqual(GatedBackend.sent, [])
        for student, _ in rows:
            student.refresh_from_db()
            self.assertEqual(student.account_status, Student.AccountStatus.APPROVED)

        GatedBackend.gate.set()
        self.assertTrue(mail_outbox.flush(5))
        self.assertFalse(GatedBackend.waited_out)
        self.assertCountEqual(GatedBackend.sent, [student.user.email for student, _ in rows])

    @override_settings(EMAIL_BACKEND=GATED, NOTIFICATION_MAIL_ASYNC=False)
    def test_async_off_sends_inline(self):
        GatedBackend.gate.set()
        rows = [make_registration('aysel')]
        with self.captureOnCommitCallbacks(execute=True):
            self._bulk_approve(rows)
        self.assertEqual(GatedBackend.sent, ['aysel@example.test'])

    @override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
    def test_local_backend_delivers_at_commit(self):
        self.assertTrue(mail_outbox.delivers_inline())
        rows = [make_registration('aysel')]
        with self.captureOnCommitCallbacks(execute=True):
            self._bulk_approve(rows)
        self.assertEqual([m.to for m in mail.outbox], [['aysel@example.test']])

    @override_settings(EMAIL_BACKEND=FAILING)
    def test_background_smtp_failure_is_logged_and_approval_stands(self):
        rows = [make_registration('aysel')]
        with self.assertLogs('warehouse.registrations', 'WARNING') as logs:
            with self.captureOnCommitCallbacks(execute=True):
                response = self._bulk_approve(rows)
            self.assertTrue(mail_outbox.flush(5))
        self.assertEqual(response.status_code, 302)
        self.assertIn('registration review email failed', logs.output[0])
        student = rows[0][0]
        student.refresh_from_db()
        self.assertEqual(student.account_status, Student.AccountStatus.APPROVED)

    @override_settings(EMAIL_BACKEND=GATED)
    def test_a_job_that_raises_does_not_stop_the_worker(self):
        GatedBackend.gate.set()
        ran = []

        def broken():
            raise RuntimeError('boom')

        with self.assertLogs('warehouse.mail_outbox', 'ERROR') as logs:
            with self.captureOnCommitCallbacks(execute=True):
                mail_outbox.after_commit(broken)
                mail_outbox.after_commit(lambda: ran.append('next'))
            self.assertTrue(mail_outbox.flush(5))
        self.assertEqual(ran, ['next'])
        self.assertIn('notification mail job failed', logs.output[0])
