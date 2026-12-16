from decimal import Decimal
from urllib.parse import parse_qs, urlparse

from django.contrib.auth.models import User
from django.core import mail
from django.core.mail.backends.base import BaseEmailBackend
from django.test import Client, TestCase, TransactionTestCase, override_settings

from warehouse.models import (
    Category,
    InventoryBalance,
    Location,
    Product,
    ProductRequest,
    RegistrationRequest,
    Student,
)


class FailingEmailBackend(BaseEmailBackend):
    def send_messages(self, email_messages):
        raise RuntimeError('SMTP unavailable')


@override_settings(
    EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
    API_CORS_ALLOWED_ORIGINS=['http://testserver'],
    FRONTEND_PUBLIC_URL='http://testserver',
)
class ApiV2PortalTests(TestCase):
    password = 'Portal-Strong-934!'

    def _register(self):
        payload = {
            'first_name': 'Aysel',
            'last_name': 'Məmmədova',
            'father_name': 'Elçin',
            'student_card_number': 'ST-2026-001',
            'email': 'aysel@example.com',
        }
        requested = self.client.post(
            '/api/v2/auth/register/otp/request/',
            payload,
            content_type='application/json',
        )
        self.assertEqual(requested.status_code, 201, requested.content)
        challenge = requested.json()['data']
        otp = mail.outbox[-1].body.split('Təsdiq kodunuz: ', 1)[1].splitlines()[0]
        verified = self.client.post(
            '/api/v2/auth/register/otp/verify/',
            {'challenge_id': challenge['challenge_id'], 'otp': otp},
            content_type='application/json',
        )
        self.assertEqual(verified.status_code, 200, verified.content)
        completed = self.client.post(
            '/api/v2/auth/register/complete/',
            {
                'registration_token': verified.json()['data']['registration_token'],
                'password': self.password,
                'password_confirm': self.password,
            },
            content_type='application/json',
        )
        self.assertEqual(completed.status_code, 201, completed.content)
        return completed

    def _approved_login(self):
        completed = self._register()
        student = Student.objects.get(email='aysel@example.com')
        student.account_status = Student.AccountStatus.APPROVED
        student.save(update_fields=['account_status'])
        logged_in = self.client.post(
            '/api/v2/auth/login/',
            {'identifier': 'aysel@example.com', 'password': self.password},
            content_type='application/json',
        )
        self.assertEqual(logged_in.status_code, 200, logged_in.content)
        return student, logged_in.json()['data']['access_token'], completed

    def test_registration_creates_pending_student_and_review_request(self):
        response = self._register()
        self.assertEqual(response.json()['data']['user']['account_status'], Student.AccountStatus.PENDING)
        student = Student.objects.get(email='aysel@example.com')
        self.assertEqual(student.account_status, Student.AccountStatus.PENDING)
        self.assertEqual(student.user.email, 'aysel@example.com')
        self.assertTrue(RegistrationRequest.objects.filter(student=student, status='pending').exists())
        self.assertEqual(len(mail.outbox), 1)

    def test_existing_unlinked_student_is_relinked_on_registration(self):
        student = Student.objects.create(
            full_name='Köhnə Ad',
            father_name='Ata',
            student_card_number='ST-2026-001',
            email='aysel@example.com',
        )
        self._register()
        student.refresh_from_db()
        self.assertIsNotNone(student.user_id)
        self.assertEqual(student.full_name, 'Aysel Məmmədova')
        self.assertEqual(student.account_status, Student.AccountStatus.PENDING)
        self.assertEqual(Student.objects.filter(student_card_number='ST-2026-001').count(), 1)

    def test_portal_student_cannot_open_operator_backend(self):
        student, _token, _completed = self._approved_login()
        self.client.force_login(student.user)
        self.assertEqual(self.client.get('/').status_code, 403)
        self.assertEqual(self.client.get('/products/').status_code, 403)

    def test_public_auth_endpoints_ignore_existing_operator_session_csrf(self):
        admin = User.objects.create_superuser('root-test', 'root@example.com', 'Root-Password-498!')
        browser = Client(enforce_csrf_checks=True)
        browser.force_login(admin)
        requested = browser.post(
            '/api/v2/auth/register/otp/request/',
            {
                'first_name': 'Nigar',
                'last_name': 'Həsənova',
                'father_name': 'Rauf',
                'student_card_number': 'ST-COOKIE-001',
                'email': 'nigar@example.com',
            },
            content_type='application/json',
        )
        self.assertEqual(requested.status_code, 201, requested.content)
        invalid_login = browser.post(
            '/api/v2/auth/login/',
            {'identifier': 'missing@example.com', 'password': 'wrong'},
            content_type='application/json',
        )
        self.assertEqual(invalid_login.status_code, 401, invalid_login.content)

    @override_settings(
        DEBUG=True,
        EMAIL_BACKEND='warehouse.tests.test_api_v2_portal.FailingEmailBackend',
    )
    def test_debug_registration_returns_otp_when_smtp_is_unavailable(self):
        requested = self.client.post(
            '/api/v2/auth/register/otp/request/',
            {
                'first_name': 'Leyla',
                'last_name': 'Quliyeva',
                'father_name': 'Anar',
                'student_card_number': 'ST-SMTP-001',
                'email': 'leyla@example.com',
            },
            content_type='application/json',
        )
        self.assertEqual(requested.status_code, 201, requested.content)
        self.assertEqual(requested.json()['data']['email_delivery'], 'debug_fallback')
        self.assertRegex(requested.json()['data']['debug_otp'], r'^\d{6}$')

    @override_settings(
        DEBUG=True,
        EMAIL_BACKEND='warehouse.tests.test_api_v2_portal.FailingEmailBackend',
        FRONTEND_PUBLIC_URL='http://testserver',
    )
    def test_debug_forgot_password_returns_link_when_smtp_is_unavailable(self):
        user = User.objects.create_user('smtp-student', 'smtp-student@example.com', self.password)
        Student.objects.create(
            user=user,
            full_name='SMTP Student',
            email=user.email,
            account_status=Student.AccountStatus.APPROVED,
        )
        response = self.client.post(
            '/api/v2/auth/password/forgot/',
            {'identifier': user.email},
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 202, response.content)
        self.assertTrue(response.json()['data']['debug_reset_url'].startswith('http://testserver/reset-password?token='))

    def test_refresh_requires_double_submit_csrf_and_rotates_cookie(self):
        _student, _token, completed = self._approved_login()
        csrf = self.client.cookies['innovation_csrf'].value
        missing_header = self.client.post('/api/v2/auth/refresh/', {}, content_type='application/json')
        self.assertEqual(missing_header.status_code, 403)
        refreshed = self.client.post(
            '/api/v2/auth/refresh/',
            {},
            content_type='application/json',
            HTTP_ORIGIN='http://testserver',
            HTTP_X_CSRFTOKEN=csrf,
        )
        self.assertEqual(refreshed.status_code, 200, refreshed.content)
        self.assertIn('access_token', refreshed.json()['data'])
        self.assertIn('innovation_refresh', refreshed.cookies)

    def test_approved_student_can_search_inventory_code_and_create_request(self):
        _student, token, _completed = self._approved_login()
        category = Category.objects.create(name='Elektronika')
        location = Location.objects.create(name='Anbar')
        product = Product.objects.create(
            sku='DEV-001', name='Test cihazı', category=category, unit='ədəd', price=Decimal('10.00')
        )
        InventoryBalance.objects.create(product=product, location=location, quantity=Decimal('3'))
        headers = {'HTTP_AUTHORIZATION': f'Bearer {token}'}
        listed = self.client.get(f'/api/v2/products/?q={product.inventory_code}', **headers)
        self.assertEqual(listed.status_code, 200, listed.content)
        self.assertEqual(listed.json()['data'][0]['inventory_code'], product.inventory_code)
        created = self.client.post(
            '/api/v2/me/product-requests/',
            {
                'requested_duration': 'semester',
                'justification': 'Prototip sınağı',
                'items': [{'product_id': product.id, 'quantity': 1}],
            },
            content_type='application/json',
            **headers,
        )
        self.assertEqual(created.status_code, 201, created.content)
        request = ProductRequest.objects.get()
        self.assertEqual(request.requested_duration, ProductRequest.RequestedDuration.SEMESTER)
        self.assertEqual(request.items.get().product, product)

    def test_forgot_password_link_is_one_time_and_invalidates_old_password(self):
        student, _token, _completed = self._approved_login()
        mail.outbox.clear()
        with self.captureOnCommitCallbacks(execute=True):  # the link is mailed after commit
            forgot = self.client.post(
                '/api/v2/auth/password/forgot/',
                {'identifier': student.email},
                content_type='application/json',
            )
        self.assertEqual(forgot.status_code, 202)
        reset_url = mail.outbox[0].body.splitlines()[1]
        token = parse_qs(urlparse(reset_url).query)['token'][0]
        new_password = 'New-Portal-Password-482!'
        reset = self.client.post(
            '/api/v2/auth/password/reset/',
            {'token': token, 'password': new_password, 'password_confirm': new_password},
            content_type='application/json',
        )
        self.assertEqual(reset.status_code, 200, reset.content)
        reused = self.client.post(
            '/api/v2/auth/password/reset/',
            {'token': token, 'password': new_password, 'password_confirm': new_password},
            content_type='application/json',
        )
        self.assertEqual(reused.status_code, 400)
        user = User.objects.get(pk=student.user_id)
        self.assertFalse(user.check_password(self.password))
        self.assertTrue(user.check_password(new_password))


@override_settings(
    EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
    API_CORS_ALLOWED_ORIGINS=['http://testserver'],
    FRONTEND_PUBLIC_URL='http://testserver',
)
class ApiV2RegistrationTransactionTests(TransactionTestCase):
    reset_sequences = True

    def test_registration_completion_owns_its_database_transaction(self):
        requested = self.client.post(
            '/api/v2/auth/register/otp/request/',
            {
                'first_name': 'Transaction',
                'last_name': 'Student',
                'father_name': 'Test',
                'student_card_number': 'ST-TRANSACTION-001',
                'email': 'transaction@example.com',
            },
            content_type='application/json',
        )
        self.assertEqual(requested.status_code, 201, requested.content)
        otp = mail.outbox[-1].body.split('Təsdiq kodunuz: ', 1)[1].splitlines()[0]
        verified = self.client.post(
            '/api/v2/auth/register/otp/verify/',
            {'challenge_id': requested.json()['data']['challenge_id'], 'otp': otp},
            content_type='application/json',
        )
        self.assertEqual(verified.status_code, 200, verified.content)
        completed = self.client.post(
            '/api/v2/auth/register/complete/',
            {
                'registration_token': verified.json()['data']['registration_token'],
                'password': 'Transaction-Password-934!',
                'password_confirm': 'Transaction-Password-934!',
            },
            content_type='application/json',
        )
        self.assertEqual(completed.status_code, 201, completed.content)
        self.assertTrue(User.objects.filter(email='transaction@example.com').exists())
