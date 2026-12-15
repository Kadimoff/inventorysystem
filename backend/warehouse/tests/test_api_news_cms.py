import json
from io import BytesIO

from django.contrib.auth.models import Group, User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from PIL import Image

from warehouse.models import NewsCategory, NewsItem
from warehouse.permissions import ROLE_ADMIN, ROLE_OPERATOR, ROLE_STUDENT


def _make_png(name='cover.png', size=(640, 360), color=(20, 120, 200)):
    image = Image.new('RGB', size, color)
    output = BytesIO()
    image.save(output, format='PNG')
    output.seek(0)
    return SimpleUploadedFile(name, output.read(), content_type='image/png')


class ApiNewsCmsTests(TestCase):
    def setUp(self):
        student_group, _ = Group.objects.get_or_create(name=ROLE_STUDENT)
        operator_group, _ = Group.objects.get_or_create(name=ROLE_OPERATOR)
        admin_group, _ = Group.objects.get_or_create(name=ROLE_ADMIN)

        self.student_user = User.objects.create_user(
            username='cms_student',
            password='secret123',
            email='cms_student@example.com',
        )
        self.student_user.groups.add(student_group)

        self.operator_user = User.objects.create_user(
            username='cms_operator',
            password='secret123',
            email='cms_operator@example.com',
        )
        self.operator_user.groups.add(operator_group)

        self.admin_user = User.objects.create_user(
            username='cms_admin',
            password='secret123',
            email='cms_admin@example.com',
        )
        self.admin_user.is_superuser = True
        self.admin_user.is_staff = True
        self.admin_user.save(update_fields=['is_superuser', 'is_staff'])
        self.admin_user.groups.add(admin_group)

        self.staff_user = User.objects.create_user(
            username='cms_staff',
            password='secret123',
            email='cms_staff@example.com',
            is_staff=True,
        )

    def test_student_cannot_access_cms_endpoints(self):
        self.client.force_login(self.student_user)
        response = self.client.get('/api/v1/cms/news/')
        self.assertEqual(response.status_code, 403)
        body = response.json()
        self.assertFalse(body['ok'])

    def test_operator_cannot_access_cms_endpoints(self):
        self.client.force_login(self.operator_user)
        response = self.client.get('/api/v1/cms/news/')
        self.assertEqual(response.status_code, 403)
        body = response.json()
        self.assertFalse(body['ok'])

    def test_operator_cannot_create_news(self):
        self.client.force_login(self.operator_user)
        category = NewsCategory.objects.create(name='Operator xəbərləri', slug='operator-xeberleri')

        response = self.client.post(
            '/api/v1/cms/news/',
            data={
                'title': 'Operator paylaşımı',
                'summary': 'Operator tərəfindən paylaşılmış xəbər.',
                'content': 'Operator xəbəri frontenddə görünməlidir.',
                'category_id': str(category.id),
                'side': 'left',
                'is_published': '1',
            },
        )
        self.assertEqual(response.status_code, 403)
        body = response.json()
        self.assertFalse(body['ok'])

    def test_admin_can_create_category_and_news(self):
        self.client.force_login(self.admin_user)

        category_response = self.client.post(
            '/api/v1/cms/news-categories/',
            data=json.dumps({
                'name': 'Yeniliklər',
                'slug': 'yenilikler',
                'color_hex': '#14B8A6',
            }),
            content_type='application/json',
        )
        self.assertEqual(category_response.status_code, 201)
        category_body = category_response.json()
        category_id = category_body['item']['id']

        news_response = self.client.post(
            '/api/v1/cms/news/',
            data={
                'title': 'Yeni startup elan olundu',
                'summary': 'Qısa xəbər',
                'content': 'Ətraflı məlumat mətnidir.',
                'category_id': str(category_id),
                'side': 'left',
                'priority': '4',
                'is_published': '1',
                'seo_title': 'SEO başlıq',
                'seo_description': 'SEO təsvir',
                'seo_keywords': 'startup,asoiu',
                'cover': _make_png(),
            },
        )
        self.assertEqual(news_response.status_code, 201)
        news_body = news_response.json()
        self.assertTrue(news_body['ok'])
        self.assertEqual(news_body['item']['category_id'], category_id)
        self.assertEqual(news_body['item']['side'], 'left')
        self.assertEqual(news_body['item']['priority'], 4)
        self.assertTrue(news_body['item']['cover_url'])

        self.assertGreaterEqual(NewsCategory.objects.count(), 1)
        self.assertEqual(NewsItem.objects.count(), 1)

    def test_admin_can_patch_and_delete_news(self):
        self.client.force_login(self.admin_user)
        category = NewsCategory.objects.create(name='Forum', slug='forum')
        item = NewsItem.objects.create(
            title='Köhnə başlıq',
            slug='kohne-basliq',
            category=category,
            is_published=True,
        )

        patch_response = self.client.patch(
            f'/api/v1/cms/news/{item.id}/',
            data=json.dumps({
                'title': 'Yeni başlıq',
                'is_published': False,
                'side': 'right',
                'priority': 11,
            }),
            content_type='application/json',
        )
        self.assertEqual(patch_response.status_code, 200)
        item.refresh_from_db()
        self.assertEqual(item.title, 'Yeni başlıq')
        self.assertFalse(item.is_published)
        self.assertIsNone(item.published_at)
        self.assertEqual(item.side, NewsItem.Side.RIGHT)
        self.assertEqual(item.priority, 11)

        delete_response = self.client.delete(f'/api/v1/cms/news/{item.id}/')
        self.assertEqual(delete_response.status_code, 200)
        self.assertFalse(NewsItem.objects.filter(pk=item.id).exists())

    def test_staff_user_cannot_access_cms_endpoints(self):
        self.client.force_login(self.staff_user)
        response = self.client.get('/api/v1/cms/news/')
        self.assertEqual(response.status_code, 403)
        self.assertFalse(response.json()['ok'])

    def test_admin_group_user_can_access_cms_endpoints(self):
        self.client.force_login(self.admin_user)
        response = self.client.get('/api/v1/cms/news/')
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['ok'])
