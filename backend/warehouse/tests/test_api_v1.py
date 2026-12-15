from decimal import Decimal

from django.contrib.auth.models import Group, User
from django.test import TestCase

from warehouse.models import Category, InventoryBalance, Location, Product


class ApiV1Tests(TestCase):
    def setUp(self):
        self.location = Location.objects.create(name='Əsas Anbar')
        self.category_main = Category.objects.create(name='Elektronika')
        self.category_other = Category.objects.create(name='Mexanika')
        self.product = Product.objects.create(
            sku='SKU-1',
            name='Test Product',
            category=self.category_main,
            unit='ədəd',
            price=Decimal('10.00'),
        )
        self.other_product = Product.objects.create(
            sku='SKU-2',
            name='Drill Kit',
            category=self.category_other,
            unit='ədəd',
            price=Decimal('12.00'),
        )
        InventoryBalance.objects.create(product=self.product, location=self.location, quantity=Decimal('5'))
        InventoryBalance.objects.create(product=self.other_product, location=self.location, quantity=Decimal('7'))

    def _login_with_role(self, role_name, username):
        group, _ = Group.objects.get_or_create(name=role_name)
        user = User.objects.create_user(username=username, password='pass1234')
        user.groups.add(group)
        self.client.login(username=username, password='pass1234')
        return user

    def test_products_endpoint_requires_role_and_returns_payload(self):
        self._login_with_role('Tələbə', 'student1')
        response = self.client.get('/api/v1/products/?limit=5')
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body['ok'])
        self.assertEqual(body['meta']['version'], 'v1')
        self.assertIn('SKU-1', {item['sku'] for item in body['items']})
        self.assertIn('category_id', body['items'][0])

    def test_products_endpoint_supports_search_and_category_filter(self):
        self._login_with_role('Tələbə', 'student_filter_products')
        search_response = self.client.get('/api/v1/products/?limit=10&q=drill')
        self.assertEqual(search_response.status_code, 200)
        self.assertEqual(search_response.json()['items'][0]['sku'], 'SKU-2')

        category_response = self.client.get(
            f'/api/v1/products/?limit=10&category_id={self.category_main.id}'
        )
        self.assertEqual(category_response.status_code, 200)
        self.assertEqual(category_response.json()['items'][0]['sku'], 'SKU-1')
        self.assertEqual(self.client.get('/api/v1/products/?category_id=bad').status_code, 400)

    def test_entrypoint_exposes_inventory_endpoints_only(self):
        self._login_with_role('Tələbə', 'student_bootstrap')
        response = self.client.get('/api/v1/')
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body['ok'])
        self.assertEqual(body['meta']['framework'], 'rest')
        self.assertIn('products', body['endpoints'])
        self.assertIn('movements', body['endpoints'])
        self.assertIn('home_spotlight', body['endpoints'])
        for removed_key in (
            'matrix_session',
            'matrix_bootstrap',
            'matrix_workspaces',
            'community_profiles',
            'community_matches',
            'student_submissions',
            'moderation_queue',
            'public_quick_register',
        ):
            self.assertNotIn(removed_key, body['endpoints'])

    def test_removed_social_and_quick_registration_routes_return_404(self):
        self._login_with_role('Tələbə', 'student_removed_routes')
        removed_paths = (
            '/messages/',
            '/community/profiles/',
            '/backend-guide/',
            '/api/v1/matrix/session/',
            '/api/v1/community/profiles/',
            '/api/v1/yh/feed',
            '/api/v1/submissions/',
            '/api/v1/moderation/queue/',
            '/api/v1/public/quick-register/',
        )
        for path in removed_paths:
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 404)
