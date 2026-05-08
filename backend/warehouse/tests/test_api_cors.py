from decimal import Decimal

from django.contrib.auth.models import Group, User
from django.test import TestCase, override_settings
from rest_framework.authtoken.models import Token

from warehouse.models import InventoryBalance, Location, Product


@override_settings(
    API_CORS_ALLOWED_ORIGINS=['https://frontend.example'],
    API_CORS_ALLOW_CREDENTIALS=True,
)
class ApiCorsMiddlewareTests(TestCase):
    def setUp(self):
        self.location = Location.objects.create(name='Əsas Anbar')
        self.product = Product.objects.create(
            sku='CORS-1',
            name='Cors Product',
            unit='ədəd',
            price=Decimal('5.00'),
        )
        InventoryBalance.objects.create(product=self.product, location=self.location, quantity=Decimal('3'))
        group, _ = Group.objects.get_or_create(name='Tələbə')
        self.user = User.objects.create_user(username='cors_student', password='pass1234')
        self.user.groups.add(group)
        self.token = Token.objects.create(user=self.user)

    def test_preflight_allowed_origin_returns_204(self):
        response = self.client.options(
            '/api/v1/products/',
            HTTP_ORIGIN='https://frontend.example',
            HTTP_ACCESS_CONTROL_REQUEST_METHOD='GET',
        )
        self.assertEqual(response.status_code, 204)
        self.assertEqual(response['Access-Control-Allow-Origin'], 'https://frontend.example')
        self.assertIn('GET', response['Access-Control-Allow-Methods'])
        self.assertIn('Authorization', response['Access-Control-Allow-Headers'])

    def test_preflight_denied_for_unknown_origin(self):
        response = self.client.options(
            '/api/v1/products/',
            HTTP_ORIGIN='https://evil.example',
            HTTP_ACCESS_CONTROL_REQUEST_METHOD='GET',
        )
        self.assertEqual(response.status_code, 403)
        body = response.json()
        self.assertFalse(body['ok'])
        self.assertEqual(body['error']['code'], 'cors_origin_denied')

    def test_api_response_includes_cors_headers_for_allowed_origin(self):
        response = self.client.get(
            '/api/v1/products/?limit=5',
            HTTP_ORIGIN='https://frontend.example',
            HTTP_AUTHORIZATION=f'Token {self.token.key}',
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Access-Control-Allow-Origin'], 'https://frontend.example')
        self.assertEqual(response['Access-Control-Allow-Credentials'], 'true')
        self.assertIn('X-RateLimit-Limit', response['Access-Control-Expose-Headers'])
