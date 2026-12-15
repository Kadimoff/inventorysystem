from django.contrib.auth.models import Group, User
from django.test import TestCase

from warehouse.models import NewsItem
from warehouse.permissions import ROLE_ADMIN, ROLE_OPERATOR, ROLE_STUDENT


class NewsEventsAdminPanelTests(TestCase):
    def setUp(self):
        self.admin_group, _ = Group.objects.get_or_create(name=ROLE_ADMIN)
        self.operator_group, _ = Group.objects.get_or_create(name=ROLE_OPERATOR)
        self.student_group, _ = Group.objects.get_or_create(name=ROLE_STUDENT)

        self.admin_user = User.objects.create_user(
            username='news_admin_user',
            password='secret123',
            email='news_admin@example.com',
        )
        self.admin_user.groups.add(self.admin_group)
        self.admin_user.is_superuser = True
        self.admin_user.is_staff = True
        self.admin_user.save(update_fields=['is_superuser', 'is_staff'])

        self.student_user = User.objects.create_user(
            username='news_student_user',
            password='secret123',
            email='news_student@example.com',
        )
        self.student_user.groups.add(self.student_group)

        self.operator_user = User.objects.create_user(
            username='news_operator_user',
            password='secret123',
            email='news_operator@example.com',
        )
        self.operator_user.groups.add(self.operator_group)

    def test_admin_can_open_news_and_events_pages(self):
        self.client.force_login(self.admin_user)
        news_response = self.client.get('/news-admin/', follow=True)
        events_response = self.client.get('/events-admin/', follow=True)
        self.assertEqual(news_response.status_code, 200)
        self.assertEqual(events_response.status_code, 200)
        self.assertContains(news_response, 'Kontent mərkəzi')
        self.assertContains(events_response, 'Kontent mərkəzi')

    def test_operator_cannot_open_news_and_events_pages(self):
        self.client.force_login(self.operator_user)
        news_response = self.client.get('/news-admin/')
        events_response = self.client.get('/events-admin/')
        self.assertEqual(news_response.status_code, 403)
        self.assertEqual(events_response.status_code, 403)

    def test_admin_can_create_news_and_event_items(self):
        self.client.force_login(self.admin_user)

        news_create = self.client.post(
            '/news-admin/new/',
            data={
                'title': 'Yeni backend xəbəri',
                'summary': 'Qısa xəbər',
                'content': 'Ətraflı xəbər mətni',
                'category_name': 'Xəbər',
                'priority': '1',
                'is_published': 'on',
            },
        )
        self.assertEqual(news_create.status_code, 302)
        self.assertTrue(NewsItem.objects.filter(title='Yeni backend xəbəri', content_type=NewsItem.ContentType.NEWS).exists())

        event_create = self.client.post(
            '/events-admin/new/',
            data={
                'title': 'Demo day',
                'summary': 'Tədbir xülasəsi',
                'content': 'Tədbir detalları',
                'category_name': 'Tədbir',
                'event_location': 'ASOIU Hall',
                'event_status': 'Aktiv',
                'priority': '2',
                'is_published': 'on',
            },
        )
        self.assertEqual(event_create.status_code, 302)
        self.assertTrue(NewsItem.objects.filter(title='Demo day', content_type=NewsItem.ContentType.EVENT).exists())

    def test_student_cannot_access_news_events_admin_pages(self):
        self.client.force_login(self.student_user)
        self.assertEqual(self.client.get('/news-admin/').status_code, 403)
        self.assertEqual(self.client.get('/events-admin/').status_code, 403)
