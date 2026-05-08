import shutil
import tempfile
from decimal import Decimal
from unittest.mock import MagicMock, patch

from django.contrib.auth.models import Group, User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings

from warehouse.models import InventoryBalance, Location, Product


@override_settings(MATRIX_ENABLED=False)
class ProductsListTests(TestCase):
    def setUp(self):
        self.media_dir = tempfile.mkdtemp(prefix='products-list-media-')
        self.override = override_settings(MEDIA_ROOT=self.media_dir)
        self.override.enable()
        self.addCleanup(self.override.disable)
        self.addCleanup(lambda: shutil.rmtree(self.media_dir, ignore_errors=True))

        self.location = Location.objects.create(name='Əsas Anbar')
        self.admin_group, _ = Group.objects.get_or_create(name='Admin')
        self.user = User.objects.create_user(username='products_admin', password='pass1234')
        self.user.groups.add(self.admin_group)
        self.client.login(username='products_admin', password='pass1234')

        self.product = Product.objects.create(
            sku='15',
            name='Test avadanlıq',
            description='Köhnə təsvir',
            unit='ədəd',
            price=Decimal('0.00'),
        )
        InventoryBalance.objects.create(product=self.product, location=self.location, quantity=Decimal('3'))

    def test_products_list_uses_excel_aligned_headers(self):
        resp = self.client.get('/products/')

        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, '<th>Məhsul nömrəsi</th>', html=True)
        self.assertContains(resp, '<th>Məhsulun təsviri</th>', html=True)
        self.assertNotContains(resp, '<th>SKU</th>', html=True)
        self.assertNotContains(resp, '<th>Komanda</th>', html=True)

    def test_quick_update_accepts_description_and_image_upload(self):
        upload = SimpleUploadedFile('quick.png', b'fake-image-bytes', content_type='image/png')

        resp = self.client.post(
            '/products/quick-update/',
            data={
                'id': str(self.product.id),
                'sku': '15',
                'name': 'Test avadanlıq',
                'description': 'Yeni təsvir',
                'price': '4.50',
                'image': upload,
            },
        )

        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertTrue(body['ok'])
        self.assertEqual(body['description'], 'Yeni təsvir')
        self.assertTrue(body['image_url'])
        self.assertEqual(body['stock_state_label'], 'Normal')

        self.product.refresh_from_db()
        self.assertEqual(self.product.description, 'Yeni təsvir')
        self.assertEqual(str(self.product.price), '4.50')
        self.assertTrue(bool(self.product.image))

    def test_quick_update_accepts_image_url_and_saves_to_db(self):
        fake_response = MagicMock()
        fake_response.geturl.return_value = 'https://cdn.example.com/test.png'
        fake_response.read.return_value = b'\x89PNG'
        fake_headers = MagicMock()
        fake_headers.get_content_type.return_value = 'image/png'
        fake_headers.get.return_value = '4'
        fake_response.headers = fake_headers
        fake_context = MagicMock()
        fake_context.__enter__.return_value = fake_response
        fake_context.__exit__.return_value = False

        with patch('warehouse.views._is_public_host', return_value=True), patch('warehouse.views.urlopen', return_value=fake_context):
            resp = self.client.post(
                '/products/quick-update/',
                data={
                    'id': str(self.product.id),
                    'sku': '15',
                    'name': 'Test avadanlıq',
                    'description': 'Linkdən şəkil',
                    'price': '0.00',
                    'image_url': 'https://cdn.example.com/test.png',
                },
            )

        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertTrue(body['ok'])
        self.assertTrue(body['image_url'])
        self.assertTrue(body['image_name'].endswith('.png'))

        self.product.refresh_from_db()
        self.assertTrue(bool(self.product.image))

    def test_bulk_delete_defaults_to_other_without_team(self):
        other = Product.objects.create(
            sku='16',
            name='Silinəcək avadanlıq',
            unit='ədəd',
            price=Decimal('0.00'),
        )
        InventoryBalance.objects.create(product=other, location=self.location, quantity=Decimal('1'))

        resp = self.client.post(
            '/products/bulk/',
            data={
                'action': 'delete',
                'ids[]': [str(self.product.id), str(other.id)],
            },
        )

        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertTrue(body['ok'])
        self.assertEqual(set(body['deleted']), {self.product.id, other.id})
