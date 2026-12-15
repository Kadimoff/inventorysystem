import json
from io import BytesIO
from unittest.mock import patch

from django.contrib.auth.models import Group, User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db.utils import OperationalError
from django.test import TestCase
from PIL import Image

from warehouse.models import HomeSpotlight, NewsCategory, NewsItem
from warehouse.permissions import ROLE_ADMIN, ROLE_STUDENT


def _make_png(name='spotlight.png', size=(720, 400), color=(40, 110, 220)):
    image = Image.new('RGB', size, color)
    output = BytesIO()
    image.save(output, format='PNG')
    output.seek(0)
    return SimpleUploadedFile(name, output.read(), content_type='image/png')


class ApiHomeSpotlightCmsTests(TestCase):
    def setUp(self):
        student_group, _ = Group.objects.get_or_create(name=ROLE_STUDENT)
        admin_group, _ = Group.objects.get_or_create(name=ROLE_ADMIN)

        self.student_user = User.objects.create_user(
            username='spotlight_student',
            password='secret123',
            email='spotlight_student@example.com',
        )
        self.student_user.groups.add(student_group)

        self.admin_user = User.objects.create_user(
            username='spotlight_admin',
            password='secret123',
            email='spotlight_admin@example.com',
        )
        self.admin_user.groups.add(admin_group)
        self.admin_user.is_superuser = True
        self.admin_user.is_staff = True
        self.admin_user.save(update_fields=['is_superuser', 'is_staff'])

    def test_student_cannot_access_spotlight_cms(self):
        self.client.force_login(self.student_user)
        response = self.client.get('/api/v1/cms/home/spotlight/')
        self.assertEqual(response.status_code, 403)
        self.assertFalse(response.json()['ok'])

    def test_public_spotlight_contains_only_cms_item(self):
        spotlight = HomeSpotlight.objects.create(
            title='Inventory Spotlight',
            summary='Qısa mətn',
            content='Inventory sistem xəbəri',
            is_active=True,
            updated_by=self.admin_user,
        )
        response = self.client.get('/api/v1/home/spotlight/')
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body['meta'], {'version': 'v1'})
        self.assertEqual(body['item']['id'], spotlight.id)
        self.assertNotIn('members', body)

    def test_public_spotlight_falls_back_if_table_is_unavailable(self):
        with patch('warehouse.api_v1.HomeSpotlight.objects.filter', side_effect=OperationalError('missing table')):
            response = self.client.get('/api/v1/home/spotlight/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['item']['title'], 'ASOIU Startup Hub')

    def test_admin_can_update_spotlight_content(self):
        self.client.force_login(self.admin_user)
        response = self.client.patch(
            '/api/v1/cms/home/spotlight/',
            data=json.dumps(
                {
                    'title': 'Yeni Spotlight',
                    'summary': 'Qısa mətn',
                    'content': 'Ətraflı məzmun',
                }
            ),
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body['ok'])
        self.assertEqual(body['item']['title'], 'Yeni Spotlight')
        self.assertEqual(body['item']['summary'], 'Qısa mətn')
        self.assertEqual(HomeSpotlight.objects.count(), 1)

    def test_admin_can_clear_spotlight_media(self):
        self.client.force_login(self.admin_user)
        spotlight = HomeSpotlight.objects.create(
            title='Media Spotlight',
            summary='Media var',
            content='Məzmun',
            media=_make_png(),
            is_active=True,
            updated_by=self.admin_user,
        )
        self.assertTrue(bool(spotlight.media))

        clear_response = self.client.patch(
            '/api/v1/cms/home/spotlight/',
            data=json.dumps({'clear_media': True}),
            content_type='application/json',
        )
        self.assertEqual(clear_response.status_code, 200)
        clear_body = clear_response.json()
        self.assertEqual(clear_body['item']['media_url'], '')

    def test_admin_can_fill_spotlight_from_news_item(self):
        self.client.force_login(self.admin_user)
        category = NewsCategory.objects.create(name='Startup', slug='startup')
        news = NewsItem.objects.create(
            title='Seçilmiş xəbər',
            slug='secilmis-xeber',
            summary='Qısa xəbər mətni',
            content='Tam xəbər mətni',
            category=category,
            cover=_make_png(name='news-cover.png'),
            is_published=True,
        )

        response = self.client.patch(
            '/api/v1/cms/home/spotlight/',
            data=json.dumps({'news_id': news.id}),
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body['ok'])
        self.assertEqual(body['item']['title'], 'Seçilmiş xəbər')
        self.assertEqual(body['item']['summary'], 'Qısa xəbər mətni')
        self.assertTrue(body['item']['media_url'])
