import json
from decimal import Decimal

from django.contrib.auth.models import Group, User
from django.test import Client, TestCase
from rest_framework.authtoken.models import Token

from warehouse.models import ApiRequestLog, InventoryBalance, Location, Product


class ApiTokenAuthTests(TestCase):
    def setUp(self):
        self.location = Location.objects.create(name='Əsas Anbar')
        self.product = Product.objects.create(
            sku='TOK-1',
            name='Token Product',
            unit='ədəd',
            price=Decimal('7.50'),
        )
        InventoryBalance.objects.create(
            product=self.product,
            location=self.location,
            quantity=Decimal('5'),
        )
        group, _ = Group.objects.get_or_create(name='Tələbə')
        self.user = User.objects.create_user(username='token_student', password='pass1234')
        self.user.groups.add(group)
        self.token = Token.objects.create(user=self.user)

    def test_api_v1_products_accepts_token_auth(self):
        response = self.client.get(
            '/api/v1/products/',
            HTTP_AUTHORIZATION=f'Token {self.token.key}',
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body['ok'])
        self.assertGreaterEqual(body['meta']['total'], 1)

    def test_api_v1_product_requests_post_accepts_token_auth_with_csrf_enforced_client(self):
        csrf_client = Client(enforce_csrf_checks=True)
        payload = {
            'items': [
                {'product_id': self.product.id, 'quantity': 2},
            ],
            'note': 'token csrf check',
        }
        response = csrf_client.post(
            '/api/v1/product-requests/',
            data=json.dumps(payload),
            content_type='application/json',
            HTTP_AUTHORIZATION=f'Token {self.token.key}',
        )
        self.assertEqual(response.status_code, 201)
        body = response.json()
        self.assertTrue(body['ok'])
        self.assertEqual(body['item']['status'], 'pending')
        self.assertEqual(body['item']['items'][0]['product_id'], self.product.id)
        self.assertEqual(body['item']['items'][0]['quantity'], 2)

    def test_graphql_accepts_token_auth(self):
        payload = {
            'query': """
                query Products {
                  products(limit: 10, offset: 0) {
                    meta { total }
                    items { id sku name }
                  }
                }
            """
        }
        response = self.client.post(
            '/api/v1/graphql/',
            data=json.dumps(payload),
            content_type='application/json',
            HTTP_AUTHORIZATION=f'Token {self.token.key}',
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertNotIn('errors', body)
        self.assertGreaterEqual(body['data']['products']['meta']['total'], 1)

    def test_api_entrypoint_accepts_token_auth(self):
        response = self.client.get(
            '/api/v1/',
            HTTP_AUTHORIZATION=f'Token {self.token.key}',
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body['ok'])
        self.assertEqual(body['meta']['framework'], 'rest')
        self.assertIn('capabilities', body)

    def test_api_v1_requires_authentication(self):
        response = self.client.get('/api/v1/products/')
        self.assertEqual(response.status_code, 401)
        body = response.json()
        self.assertFalse(body['ok'])
        self.assertEqual(body['error']['code'], 'authentication_required')

    def test_drf_accepts_token_auth(self):
        response = self.client.get(
            '/api/v1/drf/products/?limit=10',
            HTTP_AUTHORIZATION=f'Token {self.token.key}',
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body['ok'])
        self.assertEqual(body['meta']['framework'], 'drf')

    def test_audit_endpoint_denied_for_student_token(self):
        response = self.client.get(
            '/api/v1/audit/request-logs/?limit=5',
            HTTP_AUTHORIZATION=f'Token {self.token.key}',
        )
        self.assertEqual(response.status_code, 403)

    def test_audit_endpoint_accepts_operator_token(self):
        operator_group, _ = Group.objects.get_or_create(name='Operator')
        operator = User.objects.create_user(username='token_operator', password='pass1234')
        operator.groups.add(operator_group)
        operator_token = Token.objects.create(user=operator)
        ApiRequestLog.objects.create(
            framework='rest',
            endpoint='/api/v1/products/',
            method='GET',
            request_id='tok-audit-1',
            status_code=200,
            duration_ms=8,
        )
        response = self.client.get(
            '/api/v1/audit/request-logs/?request_id=tok-audit-1',
            HTTP_AUTHORIZATION=f'Token {operator_token.key}',
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body['ok'])
        self.assertEqual(body['meta']['total'], 1)
