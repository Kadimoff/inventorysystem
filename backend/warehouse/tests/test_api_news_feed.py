from django.contrib.auth.models import Group, User
from django.test import TestCase, override_settings
from django.utils import timezone

from warehouse.models import NewsCategory, NewsItem
from warehouse.permissions import ROLE_OPERATOR, ROLE_STUDENT


class ApiNewsFeedTests(TestCase):
    def setUp(self):
        self.student_group, _ = Group.objects.get_or_create(name=ROLE_STUDENT)
        self.operator_group, _ = Group.objects.get_or_create(name=ROLE_OPERATOR)

        self.student_user = User.objects.create_user(
            username='news_student',
            password='secret123',
            email='news_student@example.com',
        )
        self.student_user.groups.add(self.student_group)

        self.operator_user = User.objects.create_user(
            username='news_operator',
            password='secret123',
            email='news_operator@example.com',
        )
        self.operator_user.groups.add(self.operator_group)

        self.category = NewsCategory.objects.create(name='Startup', slug='startup', color_hex='#22C55E')
        NewsItem.objects.create(
            title='Hackathon xəbəri',
            slug='hackathon-xeberi',
            summary='Qeydiyyat açıldı',
            content='Detallı məlumat',
            category=self.category,
            side=NewsItem.Side.RIGHT,
            priority=5,
            is_published=True,
            published_at=timezone.now(),
        )
        NewsItem.objects.create(
            title='Frontend seminarı',
            slug='frontend-seminari',
            summary='Yeni sessiya',
            content='UI və React',
            category=self.category,
            side=NewsItem.Side.LEFT,
            priority=2,
            is_published=True,
            published_at=timezone.now(),
        )
        NewsItem.objects.create(
            title='Draft xəbər',
            slug='draft-xeber',
            summary='Gizli',
            content='Hələ dərc edilməyib',
            category=self.category,
            side=NewsItem.Side.LEFT,
            priority=10,
            is_published=False,
        )
        NewsItem.objects.create(
            title='Demo Day tədbiri',
            slug='demo-day-tedbiri',
            summary='Event summary',
            content='Event details',
            category=self.category,
            content_type=NewsItem.ContentType.EVENT,
            event_status='Qeydiyyat açıqdır',
            side=NewsItem.Side.LEFT,
            priority=7,
            is_published=True,
            published_at=timezone.now(),
        )

    @override_settings(
        API_NEWS_LIMIT_STUDENT=12,
        API_NEWS_CACHE_TTL_SECONDS=0,
    )
    def test_news_feed_returns_items_from_backend_cms(self):
        self.client.force_login(self.student_user)
        response = self.client.get('/api/v1/news/?limit=2')
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body['ok'])
        self.assertEqual(body['meta']['source'], 'backend-cms')
        self.assertEqual(len(body['items']), 2)
        self.assertEqual(body['items'][0]['title'], 'Hackathon xəbəri')
        self.assertEqual(body['items'][0]['side'], 'right')
        returned_titles = {item['title'] for item in body['items']}
        self.assertNotIn('Draft xəbər', returned_titles)

    @override_settings(
        API_NEWS_LIMIT_STUDENT=2,
    )
    def test_news_feed_enforces_student_limit(self):
        self.client.force_login(self.student_user)
        response = self.client.get('/api/v1/news/?limit=3')
        self.assertEqual(response.status_code, 400)
        body = response.json()
        self.assertFalse(body['ok'])
        self.assertEqual(body['error']['code'], 'validation_error')

    @override_settings(
        API_NEWS_LIMIT_STUDENT=4,
        API_NEWS_LIMIT_OPERATOR=20,
        API_NEWS_CACHE_TTL_SECONDS=0,
    )
    def test_news_feed_operator_gets_higher_limit(self):
        for index in range(7):
            NewsItem.objects.create(
                title=f'Operator xəbər {index}',
                slug=f'operator-xeber-{index}',
                summary='Operator üçün',
                side=NewsItem.Side.LEFT,
                is_published=True,
                published_at=timezone.now(),
            )

        self.client.force_login(self.operator_user)
        response = self.client.get('/api/v1/news/?limit=6')
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body['ok'])
        self.assertEqual(body['meta']['role_limit'], 20)
        self.assertEqual(len(body['items']), 6)

    @override_settings(
        API_NEWS_LIMIT_STUDENT=12,
        API_NEWS_CACHE_TTL_SECONDS=0,
    )
    def test_news_feed_supports_offset_for_archive_paging(self):
        NewsItem.objects.create(
            title='Arxiv 1',
            slug='arxiv-1',
            summary='s1',
            side=NewsItem.Side.LEFT,
            is_published=True,
            published_at=timezone.now(),
        )
        NewsItem.objects.create(
            title='Arxiv 2',
            slug='arxiv-2',
            summary='s2',
            side=NewsItem.Side.LEFT,
            is_published=True,
            published_at=timezone.now(),
        )
        self.client.force_login(self.student_user)
        response = self.client.get('/api/v1/news/?limit=2&offset=1')
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body['ok'])
        self.assertEqual(body['meta']['limit'], 2)
        self.assertEqual(body['meta']['offset'], 1)
        self.assertGreaterEqual(body['meta']['total'], 2)
        self.assertEqual(len(body['items']), 2)

    @override_settings(
        API_NEWS_LIMIT_STUDENT=12,
        API_NEWS_CACHE_TTL_SECONDS=0,
    )
    def test_news_feed_supports_content_type_filter(self):
        self.client.force_login(self.student_user)
        response = self.client.get('/api/v1/news/?content_type=event&limit=10')
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body['ok'])
        self.assertEqual(body['meta']['content_type'], 'event')
        self.assertEqual(len(body['items']), 1)
        self.assertEqual(body['items'][0]['content_type'], 'event')
        self.assertEqual(body['items'][0]['title'], 'Demo Day tədbiri')
