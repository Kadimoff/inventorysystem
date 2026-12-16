"""v2 auth under concurrent and repeated requests.

- the registration OTP allows API_REGISTER_OTP_MAX_ATTEMPTS guesses in all,
  however many arrive at once;
- a password reset link works once, however many requests race with it;
- "forgot password" mails a user at most once per cooldown and answers the
  same whether or not the account exists.
"""

import hashlib
import threading
from datetime import timedelta
from unittest import mock

from django.conf import settings
from django.contrib.auth.models import User
from django.core import mail
from django.db import connection
from django.test import Client, TestCase, TransactionTestCase, override_settings
from django.utils import timezone

from warehouse.models import PasswordResetChallenge, RegistrationOtpChallenge, Student

RACE_SETTINGS = dict(API_RATE_LIMIT_PER_MINUTE=0, API_RATE_LIMIT_ADMIN_PER_MINUTE=0, API_REGISTER_OTP_MAX_ATTEMPTS=3)


def run_together(count, request):
    """Fire ``request()`` from ``count`` threads released at the same instant."""
    barrier = threading.Barrier(count)
    results, lock = [], threading.Lock()

    def worker():
        try:
            barrier.wait()
            outcome = request()
        finally:
            connection.close()
        with lock:
            results.append(outcome)

    threads = [threading.Thread(target=worker) for _ in range(count)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return results


@override_settings(**RACE_SETTINGS)
class OtpAttemptRaceTests(TransactionTestCase):
    def test_parallel_guesses_cannot_exceed_the_attempt_limit(self):
        challenge = RegistrationOtpChallenge.objects.create(
            first_name='A', last_name='B', email='race@example.com', student_card_number='RACE-1',
            otp_hash=hashlib.sha256(f'{settings.SECRET_KEY}:123456'.encode()).hexdigest(),
            expires_at=timezone.now() + timedelta(minutes=5),
        )

        def guess():
            response = Client().post(
                '/api/v2/auth/register/otp/verify/',
                {'challenge_id': challenge.id, 'otp': '000000'},
                content_type='application/json',
            )
            return response.json()['error']['code']

        codes = run_together(12, guess)
        challenge.refresh_from_db()
        self.assertLessEqual(codes.count('otp_invalid'), 3, codes)
        self.assertEqual(codes.count('otp_invalid') + codes.count('otp_attempts_exceeded'), 12, codes)
        self.assertLessEqual(challenge.attempts, 3)

        # the right code no longer helps once the attempts are spent
        right = Client().post(
            '/api/v2/auth/register/otp/verify/',
            {'challenge_id': challenge.id, 'otp': '123456'},
            content_type='application/json',
        )
        self.assertEqual(right.status_code, 429)


@override_settings(**RACE_SETTINGS)
class ResetTokenRaceTests(TransactionTestCase):
    def test_a_reset_link_works_once_under_parallel_use(self):
        user = User.objects.create_user('reset-race', 'reset-race@example.com', 'Old-Pass-7781!')
        Student.objects.create(user=user, full_name='Race', email=user.email, account_status=Student.AccountStatus.APPROVED)
        raw = 'race-token-value'
        PasswordResetChallenge.objects.create(
            user=user, token_hash=hashlib.sha256(raw.encode()).hexdigest(),
            expires_at=timezone.now() + timedelta(minutes=30),
        )
        passwords = iter(f'New-Pass-{n}-9931!' for n in range(8))
        lock = threading.Lock()

        def reset():
            with lock:
                password = next(passwords)
            response = Client().post(
                '/api/v2/auth/password/reset/',
                {'token': raw, 'password': password, 'password_confirm': password},
                content_type='application/json',
            )
            return response.status_code

        statuses = run_together(8, reset)
        self.assertEqual(statuses.count(200), 1, statuses)


@override_settings(
    API_RATE_LIMIT_PER_MINUTE=0,
    EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
    FRONTEND_PUBLIC_URL='http://testserver',
    DEBUG=False,
)
class ForgotPasswordTests(TestCase):
    url = '/api/v2/auth/password/forgot/'

    def setUp(self):
        self.user = User.objects.create_user('forgetful', 'forgetful@example.com', 'Pass-1234-Strong!')
        Student.objects.create(user=self.user, full_name='Unutqan', email=self.user.email,
                               account_status=Student.AccountStatus.APPROVED)

    def ask(self, identifier):
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(self.url, {'identifier': identifier}, content_type='application/json')
        self.assertEqual(response.status_code, 202)
        return response.json()

    def test_one_mail_per_cooldown(self):
        first = self.ask('forgetful@example.com')
        second = self.ask('forgetful@example.com')
        self.assertEqual(first, second)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(PasswordResetChallenge.objects.filter(user=self.user).count(), 1)

        PasswordResetChallenge.objects.update(created_at=timezone.now() - timedelta(minutes=5))
        self.ask('forgetful@example.com')
        self.assertEqual(len(mail.outbox), 2)

    def test_unknown_and_known_accounts_get_the_same_answer(self):
        self.assertEqual(self.ask('nobody@example.com'), self.ask('forgetful@example.com'))
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('/reset-password?token=', mail.outbox[0].body)


@override_settings(API_RATE_LIMIT_PER_MINUTE=0)
class LoginTimingTests(TestCase):
    def test_unknown_accounts_cost_a_password_hash_too(self):
        from django.contrib.auth import hashers

        user = User.objects.create_user('known', 'known@example.com', 'Pass-1234-Strong!')
        Student.objects.create(user=user, full_name='Known', email=user.email, account_status=Student.AccountStatus.APPROVED)
        counts = {}
        for identifier in ('known@example.com', 'nobody@example.com'):
            with mock.patch.object(hashers, 'make_password', wraps=hashers.make_password) as made, \
                    mock.patch('django.contrib.auth.base_user.make_password', made), \
                    mock.patch.object(hashers, 'check_password', wraps=hashers.check_password) as checked, \
                    mock.patch('django.contrib.auth.base_user.check_password', checked):
                response = self.client.post(
                    '/api/v2/auth/login/', {'identifier': identifier, 'password': 'wrong-password'},
                    content_type='application/json',
                )
            self.assertEqual(response.status_code, 401)
            counts[identifier] = made.call_count + checked.call_count
        self.assertGreaterEqual(counts['nobody@example.com'], 1, counts)
