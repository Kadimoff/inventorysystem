import json
from decimal import Decimal

from django.contrib.auth.models import Group, User
from django.core import mail
from django.test import Client, TestCase
from django.test.utils import override_settings

from warehouse.models import (
    InventoryBalance,
    Location,
    LoginOtpChallenge,
    Product,
    RegistrationOtpChallenge,
    RegistrationRequest,
    Student,
)
from warehouse.permissions import ROLE_STUDENT


class PublicRegistrationApiTests(TestCase):
    def setUp(self):
        self.location = Location.objects.create(name='Əsas Anbar')
        self.product = Product.objects.create(
            sku='REG-1',
            name='Registration Product',
            unit='ədəd',
            price=Decimal('11.00'),
        )
        InventoryBalance.objects.create(product=self.product, location=self.location, quantity=Decimal('8'))

    def test_register_student_creates_user_profile_and_session(self):
        payload = {
            'first_name': 'Elvin',
            'last_name': 'Məmmədov',
            'father_name': 'Rəşad',
            'email': 'elvin@example.com',
            'student_card_number': 'ST-2026-0001',
        }
        response = self.client.post(
            '/api/v1/public/register/',
            data=json.dumps(payload),
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 201)

        body = response.json()
        self.assertTrue(body['ok'])
        self.assertEqual(body['item']['full_name'], 'Elvin Məmmədov')
        self.assertEqual(body['item']['father_name'], 'Rəşad')
        self.assertEqual(body['item']['email'], 'elvin@example.com')
        self.assertEqual(body['item']['student_card_number'], 'ST-2026-0001')
        self.assertEqual(body['item']['role'], ROLE_STUDENT)
        self.assertEqual(body['item']['student_status'], ROLE_STUDENT)
        self.assertEqual(body['item']['position_title'], '')
        self.assertTrue(body['item']['auth_token'])

        user = User.objects.get(pk=body['item']['user_id'])
        self.assertEqual(user.first_name, 'Elvin')
        self.assertEqual(user.last_name, 'Məmmədov')
        self.assertEqual(user.email, 'elvin@example.com')
        self.assertTrue(user.groups.filter(name=ROLE_STUDENT).exists())

        student = Student.objects.get(student_card_number='ST-2026-0001')
        self.assertEqual(student.full_name, 'Elvin Məmmədov')
        self.assertEqual(student.father_name, 'Rəşad')
        self.assertEqual(student.email, 'elvin@example.com')
        registration_request = RegistrationRequest.objects.get(student_card_number='ST-2026-0001')
        self.assertEqual(registration_request.status, RegistrationRequest.Status.PENDING)
        self.assertEqual(registration_request.email, 'elvin@example.com')
        self.assertEqual(registration_request.created_user_id, user.id)
        self.assertEqual(registration_request.student_id, student.id)

        products_resp = self.client.get('/api/v1/products/?limit=5')
        self.assertEqual(products_resp.status_code, 200)
        self.assertTrue(products_resp.json()['ok'])

    def test_register_student_rejects_duplicate_student_card_number(self):
        Group.objects.get_or_create(name=ROLE_STUDENT)
        existing_user = User.objects.create_user(username='existing_student', password='pass1234')
        Student.objects.create(
            full_name='Mövcud Tələbə',
            father_name='Ata',
            student_card_number='ST-2026-0002',
            is_active=True,
        )
        existing_user.groups.add(Group.objects.get(name=ROLE_STUDENT))

        payload = {
            'first_name': 'Yeni',
            'last_name': 'Tələbə',
            'father_name': 'Ata',
            'email': 'yeni@example.com',
            'student_card_number': 'ST-2026-0002',
        }
        response = self.client.post(
            '/api/v1/public/register/',
            data=json.dumps(payload),
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 409)
        body = response.json()
        self.assertFalse(body['ok'])
        self.assertEqual(body['error']['code'], 'duplicate_student_card')
        duplicate_request = RegistrationRequest.objects.filter(student_card_number='ST-2026-0002').first()
        self.assertIsNotNone(duplicate_request)
        self.assertEqual(duplicate_request.status, RegistrationRequest.Status.REJECTED)

    def test_register_student_validates_required_fields(self):
        payload = {
            'first_name': 'Elvin',
            'last_name': '',
            'father_name': 'Rəşad',
            'email': '',
            'student_card_number': '',
        }
        response = self.client.post(
            '/api/v1/public/register/',
            data=json.dumps(payload),
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 400)
        body = response.json()
        self.assertFalse(body['ok'])
        self.assertEqual(body['error']['code'], 'validation_error')

    def test_register_student_validates_email_format(self):
        payload = {
            'first_name': 'Elvin',
            'last_name': 'Məmmədov',
            'father_name': 'Rəşad',
            'email': 'bad-email',
            'student_card_number': 'ST-2026-1111',
        }
        response = self.client.post(
            '/api/v1/public/register/',
            data=json.dumps(payload),
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()['error']['code'], 'validation_error')

    def test_register_student_rejects_duplicate_email(self):
        Group.objects.get_or_create(name=ROLE_STUDENT)
        User.objects.create_user(username='mail_user', password='pass1234', email='same@example.com')

        payload = {
            'first_name': 'Aysel',
            'last_name': 'M.',
            'father_name': 'Ata',
            'email': 'same@example.com',
            'student_card_number': 'ST-2026-8000',
        }
        response = self.client.post(
            '/api/v1/public/register/',
            data=json.dumps(payload),
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()['error']['code'], 'duplicate_email')

    @override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
    def test_register_student_otp_request_and_verify_creates_user_profile_and_session(self):
        payload = {
            'first_name': 'Leyla',
            'last_name': 'Qasımova',
            'father_name': 'Elşən',
            'email': 'leyla.otp@example.com',
            'student_card_number': 'ST-2026-OTP-1',
        }
        request_resp = self.client.post(
            '/api/v1/public/register/otp/request/',
            data=json.dumps(payload),
            content_type='application/json',
        )
        self.assertEqual(request_resp.status_code, 200)
        request_body = request_resp.json()
        self.assertTrue(request_body['ok'])
        challenge_id = request_body['item']['challenge_id']

        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('Qeydiyyat üçün OTP kodunuz:', mail.outbox[0].body)
        otp_code = mail.outbox[0].body.split('Qeydiyyat üçün OTP kodunuz: ')[1].split('\n', 1)[0].strip()

        verify_resp = self.client.post(
            '/api/v1/public/register/otp/verify/',
            data=json.dumps({'challenge_id': challenge_id, 'otp': otp_code}),
            content_type='application/json',
        )
        self.assertEqual(verify_resp.status_code, 201)
        verify_body = verify_resp.json()
        self.assertTrue(verify_body['ok'])
        self.assertEqual(verify_body['item']['email'], 'leyla.otp@example.com')
        self.assertEqual(verify_body['item']['role'], ROLE_STUDENT)
        self.assertEqual(verify_body['item']['student_status'], ROLE_STUDENT)
        self.assertTrue(verify_body['item']['auth_token'])

        user = User.objects.get(pk=verify_body['item']['user_id'])
        self.assertEqual(user.email, 'leyla.otp@example.com')
        self.assertTrue(user.groups.filter(name=ROLE_STUDENT).exists())
        student = Student.objects.get(student_card_number='ST-2026-OTP-1')
        self.assertEqual(student.full_name, 'Leyla Qasımova')

        registration_request = RegistrationRequest.objects.get(student_card_number='ST-2026-OTP-1')
        self.assertEqual(registration_request.status, RegistrationRequest.Status.PENDING)

        challenge = RegistrationOtpChallenge.objects.get(pk=challenge_id)
        self.assertTrue(challenge.is_used)

        products_resp = self.client.get('/api/v1/products/?limit=5')
        self.assertEqual(products_resp.status_code, 200)
        self.assertTrue(products_resp.json()['ok'])

    @override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
    def test_register_student_otp_verify_uses_provided_password(self):
        payload = {
            'first_name': 'Səbinə',
            'last_name': 'Quliyeva',
            'father_name': 'Anar',
            'email': 'sabina.otp@example.com',
            'student_card_number': 'ST-2026-OTP-PWD',
            'password': 'Sabina#2026',
        }
        request_resp = self.client.post(
            '/api/v1/public/register/otp/request/',
            data=json.dumps(payload),
            content_type='application/json',
        )
        self.assertEqual(request_resp.status_code, 200)
        challenge_id = request_resp.json()['item']['challenge_id']
        otp_code = mail.outbox[-1].body.split('Qeydiyyat üçün OTP kodunuz: ')[1].split('\n', 1)[0].strip()

        verify_resp = self.client.post(
            '/api/v1/public/register/otp/verify/',
            data=json.dumps({'challenge_id': challenge_id, 'otp': otp_code, 'password': payload['password']}),
            content_type='application/json',
        )
        self.assertEqual(verify_resp.status_code, 201)
        user = User.objects.get(pk=verify_resp.json()['item']['user_id'])
        self.assertTrue(user.check_password(payload['password']))

        otp_login_resp = self.client.post(
            '/api/v1/public/login/otp/request/',
            data=json.dumps({'identifier': payload['email'], 'password': payload['password']}),
            content_type='application/json',
        )
        self.assertEqual(otp_login_resp.status_code, 200)

    @override_settings(
        EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
        API_REGISTER_OTP_COOLDOWN_SECONDS=300,
    )
    def test_register_student_otp_request_reuses_active_challenge_during_cooldown(self):
        payload = {
            'first_name': 'Aylin',
            'last_name': 'R.',
            'father_name': 'Ata',
            'email': 'aylin.otp@example.com',
            'student_card_number': 'ST-2026-OTP-2',
        }
        first_resp = self.client.post(
            '/api/v1/public/register/otp/request/',
            data=json.dumps(payload),
            content_type='application/json',
        )
        self.assertEqual(first_resp.status_code, 200)
        first_body = first_resp.json()
        first_challenge_id = first_body['item']['challenge_id']
        self.assertEqual(len(mail.outbox), 1)

        second_resp = self.client.post(
            '/api/v1/public/register/otp/request/',
            data=json.dumps(payload),
            content_type='application/json',
        )
        self.assertEqual(second_resp.status_code, 200)
        second_body = second_resp.json()
        self.assertTrue(second_body['ok'])
        self.assertEqual(second_body['item']['challenge_id'], first_challenge_id)
        self.assertGreater(second_body['item'].get('cooldown_seconds_left', 0), 0)
        self.assertIn('Qeydiyyat OTP-si artıq göndərilib', second_body.get('message', ''))
        self.assertEqual(len(mail.outbox), 1)

    @override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
    def test_register_student_otp_verify_rejects_invalid_code(self):
        payload = {
            'first_name': 'Nigar',
            'last_name': 'M.',
            'father_name': 'Ata',
            'email': 'nigar.otp@example.com',
            'student_card_number': 'ST-2026-OTP-3',
        }
        request_resp = self.client.post(
            '/api/v1/public/register/otp/request/',
            data=json.dumps(payload),
            content_type='application/json',
        )
        self.assertEqual(request_resp.status_code, 200)
        challenge_id = request_resp.json()['item']['challenge_id']

        verify_resp = self.client.post(
            '/api/v1/public/register/otp/verify/',
            data=json.dumps({'challenge_id': challenge_id, 'otp': '000000'}),
            content_type='application/json',
        )
        self.assertEqual(verify_resp.status_code, 400)
        verify_body = verify_resp.json()
        self.assertFalse(verify_body['ok'])
        self.assertEqual(verify_body['error']['code'], 'otp_invalid')

        challenge = RegistrationOtpChallenge.objects.get(pk=challenge_id)
        self.assertEqual(challenge.attempts, 1)

    def test_public_login_allows_session_auth_flow(self):
        Group.objects.get_or_create(name=ROLE_STUDENT)
        user = User.objects.create_user(username='st-2026-1000', password='secret123')
        user.groups.add(Group.objects.get(name=ROLE_STUDENT))

        response = self.client.post(
            '/api/v1/public/login/',
            data=json.dumps({'identifier': 'st-2026-1000', 'password': 'secret123'}),
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body['ok'])
        self.assertEqual(body['item']['username'], 'st-2026-1000')
        self.assertEqual(body['item']['role'], ROLE_STUDENT)
        self.assertEqual(body['item']['student_status'], ROLE_STUDENT)

        products_resp = self.client.get('/api/v1/products/?limit=5')
        self.assertEqual(products_resp.status_code, 200)
        self.assertTrue(products_resp.json()['ok'])

    def test_public_login_rejects_wrong_password(self):
        Group.objects.get_or_create(name=ROLE_STUDENT)
        user = User.objects.create_user(username='st-2026-1001', password='secret123')
        user.groups.add(Group.objects.get(name=ROLE_STUDENT))

        response = self.client.post(
            '/api/v1/public/login/',
            data=json.dumps({'identifier': 'st-2026-1001', 'password': 'wrong'}),
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 401)
        body = response.json()
        self.assertFalse(body['ok'])
        self.assertEqual(body['error']['code'], 'authentication_failed')

    def test_request_login_otp_wrong_password_shows_default_password_hint(self):
        Group.objects.get_or_create(name=ROLE_STUDENT)
        user = User.objects.create_user(
            username='st-2026-auto-pass',
            password='ST-2026-AUTO',
            email='autopass@example.com',
        )
        user.groups.add(Group.objects.get(name=ROLE_STUDENT))
        Student.objects.create(
            full_name='Auto Pass',
            father_name='Ata',
            student_card_number='ST-2026-AUTO',
            email='autopass@example.com',
            is_active=True,
        )

        response = self.client.post(
            '/api/v1/public/login/otp/request/',
            data=json.dumps({'identifier': 'autopass@example.com', 'password': 'wrong-pass'}),
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 401)
        body = response.json()
        self.assertFalse(body['ok'])
        self.assertEqual(body['error']['code'], 'authentication_failed')
        self.assertIn('ilkin şifrə tələbə bileti nömrənizdir', body['error']['message'])

    @override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
    def test_request_login_otp_and_verify_logs_in(self):
        Group.objects.get_or_create(name=ROLE_STUDENT)
        user = User.objects.create_user(
            username='st-2026-otp1',
            password='secret123',
            email='otpuser@example.com',
        )
        user.groups.add(Group.objects.get(name=ROLE_STUDENT))

        otp_request_resp = self.client.post(
            '/api/v1/public/login/otp/request/',
            data=json.dumps({'identifier': 'st-2026-otp1', 'password': 'secret123'}),
            content_type='application/json',
        )
        self.assertEqual(otp_request_resp.status_code, 200)
        request_body = otp_request_resp.json()
        self.assertTrue(request_body['ok'])
        challenge_id = request_body['item']['challenge_id']

        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('Sizin OTP kodunuz:', mail.outbox[0].body)
        otp_code = mail.outbox[0].body.split('Sizin OTP kodunuz: ')[1].split('\n', 1)[0].strip()

        otp_verify_resp = self.client.post(
            '/api/v1/public/login/otp/verify/',
            data=json.dumps({'challenge_id': challenge_id, 'otp': otp_code}),
            content_type='application/json',
        )
        self.assertEqual(otp_verify_resp.status_code, 200)
        verify_body = otp_verify_resp.json()
        self.assertTrue(verify_body['ok'])
        self.assertEqual(verify_body['item']['username'], 'st-2026-otp1')
        self.assertEqual(verify_body['item']['role'], ROLE_STUDENT)
        self.assertEqual(verify_body['item']['student_status'], ROLE_STUDENT)
        auth_token = verify_body['item']['auth_token']
        self.assertTrue(auth_token)

        challenge = LoginOtpChallenge.objects.get(pk=challenge_id)
        self.assertTrue(challenge.is_used)

        products_resp = self.client.get('/api/v1/products/?limit=5')
        self.assertEqual(products_resp.status_code, 200)
        self.assertTrue(products_resp.json()['ok'])

        token_client = Client(enforce_csrf_checks=True)
        token_products_resp = token_client.get(
            '/api/v1/products/?limit=5',
            HTTP_AUTHORIZATION=f'Token {auth_token}',
        )
        self.assertEqual(token_products_resp.status_code, 200)
        self.assertTrue(token_products_resp.json()['ok'])

    @override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
    def test_request_login_otp_verify_assigns_default_student_role_for_roleless_user(self):
        user = User.objects.create_user(
            username='st-2026-otp-roleless',
            password='secret123',
            email='roleless@example.com',
        )

        otp_request_resp = self.client.post(
            '/api/v1/public/login/otp/request/',
            data=json.dumps({'identifier': user.username, 'password': 'secret123'}),
            content_type='application/json',
        )
        self.assertEqual(otp_request_resp.status_code, 200)
        challenge_id = otp_request_resp.json()['item']['challenge_id']
        otp_code = mail.outbox[-1].body.split('Sizin OTP kodunuz: ')[1].split('\n', 1)[0].strip()

        otp_verify_resp = self.client.post(
            '/api/v1/public/login/otp/verify/',
            data=json.dumps({'challenge_id': challenge_id, 'otp': otp_code}),
            content_type='application/json',
        )
        self.assertEqual(otp_verify_resp.status_code, 200)

        user.refresh_from_db()
        self.assertTrue(user.groups.filter(name=ROLE_STUDENT).exists())

        products_resp = self.client.get('/api/v1/products/?limit=5')
        self.assertEqual(products_resp.status_code, 200)
        self.assertTrue(products_resp.json()['ok'])

    @override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
    def test_request_login_otp_requires_email(self):
        user = User.objects.create_user(username='st-2026-noemail', password='secret123')
        Group.objects.get_or_create(name=ROLE_STUDENT)
        user.groups.add(Group.objects.get(name=ROLE_STUDENT))

        resp = self.client.post(
            '/api/v1/public/login/otp/request/',
            data=json.dumps({'identifier': 'st-2026-noemail', 'password': 'secret123'}),
            content_type='application/json',
        )
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.json()['error']['code'], 'email_not_set')

    @override_settings(
        EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
        API_LOGIN_OTP_COOLDOWN_SECONDS=300,
    )
    def test_request_login_otp_reuses_active_challenge_during_cooldown(self):
        Group.objects.get_or_create(name=ROLE_STUDENT)
        user = User.objects.create_user(
            username='st-2026-otp-cooldown',
            password='secret123',
            email='otp.cooldown@example.com',
        )
        user.groups.add(Group.objects.get(name=ROLE_STUDENT))

        first_resp = self.client.post(
            '/api/v1/public/login/otp/request/',
            data=json.dumps({'identifier': user.username, 'password': 'secret123'}),
            content_type='application/json',
        )
        self.assertEqual(first_resp.status_code, 200)
        first_body = first_resp.json()
        first_challenge_id = first_body['item']['challenge_id']
        self.assertEqual(len(mail.outbox), 1)

        second_resp = self.client.post(
            '/api/v1/public/login/otp/request/',
            data=json.dumps({'identifier': user.username, 'password': 'secret123'}),
            content_type='application/json',
        )
        self.assertEqual(second_resp.status_code, 200)
        second_body = second_resp.json()
        self.assertTrue(second_body['ok'])
        self.assertEqual(second_body['item']['challenge_id'], first_challenge_id)
        self.assertIn('OTP artıq göndərilib', second_body.get('message', ''))
        self.assertGreater(second_body['item'].get('cooldown_seconds_left', 0), 0)
        self.assertEqual(len(mail.outbox), 1)

    @override_settings(
        EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
        API_LOGIN_OTP_COOLDOWN_SECONDS=0,
    )
    def test_request_login_otp_creates_new_challenge_when_cooldown_disabled(self):
        Group.objects.get_or_create(name=ROLE_STUDENT)
        user = User.objects.create_user(
            username='st-2026-otp-resend',
            password='secret123',
            email='otp.resend@example.com',
        )
        user.groups.add(Group.objects.get(name=ROLE_STUDENT))

        first_resp = self.client.post(
            '/api/v1/public/login/otp/request/',
            data=json.dumps({'identifier': user.username, 'password': 'secret123'}),
            content_type='application/json',
        )
        self.assertEqual(first_resp.status_code, 200)
        first_body = first_resp.json()
        self.assertTrue(first_body['ok'])

        second_resp = self.client.post(
            '/api/v1/public/login/otp/request/',
            data=json.dumps({'identifier': user.username, 'password': 'secret123'}),
            content_type='application/json',
        )
        self.assertEqual(second_resp.status_code, 200)
        second_body = second_resp.json()
        self.assertTrue(second_body['ok'])
        self.assertNotEqual(
            first_body['item']['challenge_id'],
            second_body['item']['challenge_id'],
        )
        self.assertEqual(second_body['item'].get('cooldown_seconds_left'), 0)
        self.assertIn('OTP emailə göndərildi', second_body.get('message', ''))
        self.assertEqual(len(mail.outbox), 2)
