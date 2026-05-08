from decimal import Decimal
from datetime import timedelta

from django.contrib.auth.models import Group, User
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from warehouse.models import ApiRequestLog, InventoryBalance, Location, Product, StockMovement


class DrfApiV1Tests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.location = Location.objects.create(name='Əsas Anbar')
        self.product = Product.objects.create(sku='DRF-1', name='DRF Product', unit='ədəd', price=Decimal('20.00'))
        InventoryBalance.objects.create(product=self.product, location=self.location, quantity=Decimal('8'))

    def _auth(self, role='Operator', username='drf_operator'):
        group, _ = Group.objects.get_or_create(name=role)
        user = User.objects.create_user(username=username, password='pass1234')
        user.groups.add(group)
        self.client.login(username=username, password='pass1234')
        return user

    def test_drf_health(self):
        self._auth(role='Tələbə', username='drf_student')
        resp = self.client.get('/api/v1/drf/health/')
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.json()['ok'])

    def test_drf_bootstrap(self):
        self._auth(role='Tələbə', username='drf_bootstrap_user')
        resp = self.client.get('/api/v1/drf/bootstrap/')
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertTrue(body['ok'])
        self.assertEqual(body['meta']['framework'], 'drf')
        self.assertIn('capabilities', body)
        self.assertIn('graphql', body['endpoints'])
        self.assertIn('/api/v1/graphql/', body['endpoints']['graphql'])

    def test_drf_products(self):
        self._auth(role='Tələbə', username='drf_student2')
        resp = self.client.get('/api/v1/drf/products/?limit=10')
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body['meta']['framework'], 'drf')
        self.assertEqual(body['items'][0]['sku'], 'DRF-1')

    def test_drf_movement_idempotent(self):
        self._auth()
        payload = {
            'request_id': 'drf-req-1',
            'product_id': self.product.id,
            'location': 'Əsas Anbar',
            'movement_type': 'OUT',
            'quantity': '3',
        }
        r1 = self.client.post('/api/v1/drf/movements/', payload, format='json')
        self.assertEqual(r1.status_code, 200)
        self.assertEqual(InventoryBalance.objects.get(product=self.product, location=self.location).quantity, Decimal('5'))

        r2 = self.client.post('/api/v1/drf/movements/', payload, format='json')
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(InventoryBalance.objects.get(product=self.product, location=self.location).quantity, Decimal('5'))
        self.assertEqual(StockMovement.objects.filter(product=self.product, movement_type='OUT').count(), 1)

    def test_drf_request_logs_for_operator(self):
        self._auth(role='Operator', username='drf_operator_audit')
        ApiRequestLog.objects.create(
            framework='drf',
            endpoint='/api/v1/drf/products/',
            method='GET',
            request_id='drf-audit-1',
            status_code=200,
            duration_ms=10,
        )
        resp = self.client.get('/api/v1/drf/audit/request-logs/?request_id=drf-audit-1&limit=5')
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertTrue(body['ok'])
        self.assertEqual(body['meta']['framework'], 'drf')
        self.assertEqual(body['meta']['total'], 1)
        self.assertEqual(body['items'][0]['request_id'], 'drf-audit-1')

    def test_drf_request_logs_denied_for_student(self):
        self._auth(role='Tələbə', username='drf_student_audit')
        resp = self.client.get('/api/v1/drf/audit/request-logs/?limit=5')
        self.assertEqual(resp.status_code, 403)

    def test_drf_request_logs_filters_and_order(self):
        self._auth(role='Operator', username='drf_operator_audit_filters')
        old_log = ApiRequestLog.objects.create(
            framework='drf',
            endpoint='/api/v1/drf/products/',
            method='GET',
            request_id='drf-old',
            status_code=200,
            duration_ms=11,
        )
        ApiRequestLog.objects.create(
            framework='drf',
            endpoint='/api/v1/drf/movements/',
            method='POST',
            request_id='drf-new',
            status_code=201,
            duration_ms=21,
        )
        ApiRequestLog.objects.filter(pk=old_log.pk).update(created_at=timezone.now() - timedelta(days=3))

        resp = self.client.get('/api/v1/drf/audit/request-logs/?framework=drf&order=asc&limit=10')
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body['items'][0]['request_id'], 'drf-old')
        self.assertEqual(body['items'][1]['request_id'], 'drf-new')

    def test_drf_request_logs_validation_error_for_invalid_date(self):
        self._auth(role='Operator', username='drf_operator_audit_invalid')
        resp = self.client.get('/api/v1/drf/audit/request-logs/?created_from=bad-date')
        self.assertEqual(resp.status_code, 400)
        body = resp.json()
        self.assertFalse(body['ok'])
        self.assertEqual(body['error']['code'], 'validation_error')

    def test_drf_request_logs_csv_export(self):
        self._auth(role='Operator', username='drf_operator_audit_csv')
        ApiRequestLog.objects.create(
            framework='drf',
            endpoint='/api/v1/drf/products/',
            method='GET',
            request_id='drf-csv-1',
            status_code=200,
            duration_ms=14,
        )
        resp = self.client.get('/api/v1/drf/audit/request-logs/?request_id=drf-csv-1&export=csv')
        self.assertEqual(resp.status_code, 200)
        self.assertIn('text/csv', resp['Content-Type'])
        text = resp.content.decode('utf-8')
        self.assertIn('request_id', text)
        self.assertIn('drf-csv-1', text)
