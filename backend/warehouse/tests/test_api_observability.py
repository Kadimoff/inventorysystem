from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import Group, User
from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework_simplejwt.tokens import AccessToken

from warehouse.models import ApiRequestLog, InventoryBalance, Location, Product, Student


@override_settings(API_RATE_LIMIT_PER_MINUTE=2, API_RATE_LIMIT_ADMIN_PER_MINUTE=4, API_AUDIT_LOG_ENABLED=True)
class ApiObservabilityTests(TestCase):
    def setUp(self):
        cache.clear()
        self.location = Location.objects.create(name='Əsas Anbar')
        self.product = Product.objects.create(
            sku='OBS-1',
            name='Observability Product',
            unit='ədəd',
            price=Decimal('12.00'),
        )
        InventoryBalance.objects.create(
            product=self.product,
            location=self.location,
            quantity=Decimal('10'),
        )
        self.user = User.objects.create_user(username='obs_student', password='pass1234')
        Student.objects.create(
            user=self.user,
            full_name='Obs Student',
            account_status=Student.AccountStatus.APPROVED,
        )

    def _jwt_header(self):
        return {'HTTP_AUTHORIZATION': f'Bearer {AccessToken.for_user(self.user)}'}

    def test_rate_limit_returns_429(self):
        r1 = self.client.get('/api/v2/health/')
        r2 = self.client.get('/api/v2/health/')
        r3 = self.client.get('/api/v2/health/')

        self.assertEqual(r1.status_code, 200)
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(r3.status_code, 429)
        body = r3.json()
        self.assertFalse(body['ok'])
        self.assertEqual(body['error']['code'], 'rate_limited')
        self.assertEqual(r3['X-RateLimit-Limit'], '2')
        self.assertEqual(r3['X-RateLimit-Remaining'], '0')

    def test_admin_rate_limit_uses_admin_quota(self):
        admin_group, _ = Group.objects.get_or_create(name='Admin')
        admin_user = User.objects.create_user(username='obs_admin', password='pass1234')
        admin_user.groups.add(admin_group)
        admin_user.is_staff = True
        admin_user.save(update_fields=['is_staff'])
        self.client.login(username='obs_admin', password='pass1234')

        responses = [self.client.get('/api/v2/health/') for _ in range(5)]

        self.assertEqual([r.status_code for r in responses[:4]], [200, 200, 200, 200])
        self.assertEqual(responses[4].status_code, 429)
        self.assertEqual(responses[4]['X-RateLimit-Limit'], '4')

    def test_api_requests_are_logged_with_jwt_user(self):
        response = self.client.get(
            '/api/v2/products/?limit=5',
            HTTP_X_REQUEST_ID='v2-req-1',
            **self._jwt_header(),
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response['X-Request-ID'], 'v2-req-1')

        log = ApiRequestLog.objects.filter(request_id='v2-req-1').first()
        self.assertIsNotNone(log)
        self.assertEqual(log.framework, 'rest')
        self.assertEqual(log.endpoint, '/api/v2/products/')
        self.assertEqual(log.status_code, 200)
        self.assertEqual(log.user_id, self.user.id)

    def test_cleanup_command_deletes_old_logs(self):
        ApiRequestLog.objects.create(
            framework='rest',
            endpoint='/api/v2/products/',
            method='GET',
            status_code=200,
            duration_ms=15,
            user=self.user,
        )
        old_log = ApiRequestLog.objects.create(
            framework='rest',
            endpoint='/api/v2/products/',
            method='GET',
            status_code=200,
            duration_ms=20,
            user=self.user,
        )
        old_time = timezone.now() - timedelta(days=45)
        ApiRequestLog.objects.filter(pk=old_log.pk).update(created_at=old_time)

        call_command('cleanup_api_request_logs', '--days', '30')
        self.assertEqual(ApiRequestLog.objects.filter(pk=old_log.pk).count(), 0)
        self.assertEqual(ApiRequestLog.objects.count(), 1)
