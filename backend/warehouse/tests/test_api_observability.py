import json
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import Group, User
from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.authtoken.models import Token

from warehouse.models import ApiRequestLog, InventoryBalance, Location, Product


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
        group, _ = Group.objects.get_or_create(name='Tələbə')
        self.user = User.objects.create_user(username='obs_student', password='pass1234')
        self.user.groups.add(group)
        self.token = Token.objects.create(user=self.user)

    def _auth_header(self):
        return {'HTTP_AUTHORIZATION': f'Token {self.token.key}'}

    def test_rate_limit_returns_429(self):
        r1 = self.client.get('/api/v1/products/?limit=5', **self._auth_header())
        r2 = self.client.get('/api/v1/products/?limit=5', **self._auth_header())
        r3 = self.client.get('/api/v1/products/?limit=5', **self._auth_header())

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

        r1 = self.client.get('/api/v1/products/?limit=5')
        r2 = self.client.get('/api/v1/products/?limit=5')
        r3 = self.client.get('/api/v1/products/?limit=5')
        r4 = self.client.get('/api/v1/products/?limit=5')
        r5 = self.client.get('/api/v1/products/?limit=5')

        self.assertEqual(r1.status_code, 200)
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(r3.status_code, 200)
        self.assertEqual(r4.status_code, 200)
        self.assertEqual(r5.status_code, 429)
        self.assertEqual(r5['X-RateLimit-Limit'], '4')

    def test_api_requests_are_logged_for_rest_and_graphql(self):
        rest_response = self.client.get(
            '/api/v1/products/?limit=5',
            HTTP_X_REQUEST_ID='rest-req-1',
            **self._auth_header(),
        )
        self.assertEqual(rest_response.status_code, 200)

        graphql_response = self.client.post(
            '/api/v1/graphql/',
            data=json.dumps(
                {
                    'query': """
                        query Products {
                          products(limit: 5, offset: 0) {
                            meta { total }
                            items { id sku }
                          }
                        }
                    """
                }
            ),
            content_type='application/json',
            HTTP_X_REQUEST_ID='gql-req-1',
            **self._auth_header(),
        )
        self.assertEqual(graphql_response.status_code, 200)

        rest_log = ApiRequestLog.objects.filter(framework='rest', request_id='rest-req-1').first()
        gql_log = ApiRequestLog.objects.filter(framework='graphql', request_id='gql-req-1').first()

        self.assertIsNotNone(rest_log)
        self.assertIsNotNone(gql_log)
        self.assertEqual(rest_log.status_code, 200)
        self.assertEqual(gql_log.status_code, 200)
        self.assertEqual(rest_log.user_id, self.user.id)
        self.assertEqual(gql_log.user_id, self.user.id)

    def test_cleanup_command_deletes_old_logs(self):
        ApiRequestLog.objects.create(
            framework='rest',
            endpoint='/api/v1/products/',
            method='GET',
            status_code=200,
            duration_ms=15,
            user=self.user,
        )
        old_log = ApiRequestLog.objects.create(
            framework='rest',
            endpoint='/api/v1/products/',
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
