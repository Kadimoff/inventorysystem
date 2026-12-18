"""The public v2 surface the portal's open pages read: news, events, programs, bootstrap.

Restores the coverage the removed v1 CMS tests used to give (T-27). Announcements
have their own tests in ``test_announcements_registration_exports``.
"""

from datetime import timedelta

from django.contrib.auth.models import Group, User
from django.test import TestCase, override_settings
from django.utils import timezone

from warehouse.models import HomeSpotlight, IncubationProgram, NewsItem, ProgramApplication, Student
from warehouse.permissions import ROLE_STUDENT

API = '/api/v2/public'


def news(title, **fields):
    fields.setdefault('content_type', NewsItem.ContentType.NEWS)
    return NewsItem.objects.create(title=title, **fields)


def program(name, status=IncubationProgram.Status.ACTIVE, **fields):
    return IncubationProgram.objects.create(name=name, status=status, **fields)


@override_settings(API_RATE_LIMIT_PER_MINUTE=0)
class PublicNewsAndEventsTests(TestCase):
    def setUp(self):
        self.story = news('Hakaton yekunları', summary='Qısa', content='Uzun mətn: komandalar və qaliblər')
        self.draft = news('Hələ hazır deyil', is_published=False)
        self.event = news(
            'Demo günü', content_type=NewsItem.ContentType.EVENT,
            event_date=timezone.now() + timedelta(days=5), event_location='B korpusu, 301',
        )

    def test_news_list_holds_only_published_news_without_bodies(self):
        body = self.client.get(f'{API}/news/').json()
        self.assertEqual([row['slug'] for row in body['data']], [self.story.slug])
        self.assertEqual(body['meta'], {'limit': 20, 'offset': 0, 'total': 1})
        self.assertEqual(body['data'][0]['content'], '')

    def test_news_detail_has_the_body_and_hides_drafts_and_other_types(self):
        detail = self.client.get(f'{API}/news/{self.story.slug}/')
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.json()['data']['content'], 'Uzun mətn: komandalar və qaliblər')
        for path in (f'news/{self.draft.slug}/', f'news/{self.event.slug}/', f'events/{self.story.slug}/', 'news/yoxdur/'):
            response = self.client.get(f'{API}/{path}')
            self.assertEqual(response.status_code, 404, path)
            self.assertEqual(response.json()['error']['code'], 'not_found')

    def test_events_carry_date_and_place(self):
        rows = self.client.get(f'{API}/events/').json()['data']
        self.assertEqual([row['slug'] for row in rows], [self.event.slug])
        self.assertEqual(rows[0]['event_location'], 'B korpusu, 301')
        self.assertIsNotNone(rows[0]['event_date'])
        self.assertEqual(self.client.get(f'{API}/events/{self.event.slug}/').status_code, 200)

    def test_pinned_first_then_newest(self):
        now = timezone.now()
        older = news('Köhnə', published_at=now - timedelta(days=3))
        pinned = news('Sabitlənmiş', priority=5, published_at=now - timedelta(days=9))
        NewsItem.objects.filter(pk=self.story.pk).update(published_at=now)
        slugs = [row['slug'] for row in self.client.get(f'{API}/news/').json()['data']]
        self.assertEqual(slugs, [pinned.slug, self.story.slug, older.slug])

    def test_search_reads_title_summary_and_body(self):
        for term, expected in (('hakaton', 1), ('qaliblər', 1), ('yoxdur-belə-söz', 0)):
            rows = self.client.get(f'{API}/news/', {'q': term}).json()['data']
            self.assertEqual(len(rows), expected, term)

    def test_pagination_window_and_clamps(self):
        for index in range(4):
            news(f'Xəbər {index}')
        page = self.client.get(f'{API}/news/', {'limit': 2, 'offset': 2}).json()
        self.assertEqual(len(page['data']), 2)
        self.assertEqual(page['meta'], {'limit': 2, 'offset': 2, 'total': 5})
        clamped = self.client.get(f'{API}/news/', {'limit': 1000, 'offset': -4}).json()['meta']
        self.assertEqual((clamped['limit'], clamped['offset']), (100, 0))
        self.assertEqual(self.client.get(f'{API}/news/', {'limit': ''}).json()['meta']['limit'], 20)

    def test_bad_pagination_is_a_readable_400_not_a_500(self):
        for path, param in (('news/', 'limit'), ('events/', 'offset'), ('programs/', 'limit'), ('announcements/', 'offset')):
            response = self.client.get(f'{API}/{path}', {param: 'abc'})
            self.assertEqual(response.status_code, 400, path)
            error = response.json()['error']
            self.assertEqual(error['code'], 'validation_error')
            self.assertEqual(list(error['fields']), [param])

    def test_public_reads_ignore_a_broken_token(self):
        # an expired portal session must not lock a visitor out of the open pages
        response = self.client.get(f'{API}/news/', HTTP_AUTHORIZATION='Bearer not-a-token')
        self.assertEqual(response.status_code, 200)


@override_settings(API_RATE_LIMIT_PER_MINUTE=0)
class PublicProgramsTests(TestCase):
    def setUp(self):
        now = timezone.now()
        self.open = program('Açıq inkubasiya', application_deadline=now + timedelta(days=10))
        self.late = program('Müddəti keçmiş', application_deadline=now - timedelta(days=1))
        self.done = program('Bitmiş proqram', status=IncubationProgram.Status.COMPLETED)
        self.draft = program('Qaralama proqram', status=IncubationProgram.Status.DRAFT)

    def test_list_hides_drafts_and_says_which_take_applications(self):
        rows = {row['slug']: row for row in self.client.get(f'{API}/programs/').json()['data']}
        self.assertNotIn(self.draft.slug, rows)
        self.assertEqual(set(rows), {self.open.slug, self.late.slug, self.done.slug})
        self.assertTrue(rows[self.open.slug]['application_open'])
        self.assertFalse(rows[self.late.slug]['application_open'])
        self.assertFalse(rows[self.done.slug]['application_open'])
        self.assertIsNone(rows[self.open.slug]['own_application_status'])

    def test_detail_hides_drafts(self):
        self.assertEqual(self.client.get(f'{API}/programs/{self.open.slug}/').status_code, 200)
        missing = self.client.get(f'{API}/programs/{self.draft.slug}/')
        self.assertEqual(missing.status_code, 404)
        self.assertEqual(missing.json()['error']['code'], 'not_found')

    def test_public_detail_never_shows_a_students_own_application(self):
        user = User.objects.create_user('aysel', 'aysel@example.test', 'x')
        user.groups.add(Group.objects.get_or_create(name=ROLE_STUDENT)[0])
        student = Student.objects.create(
            user=user, full_name='Aysel Tələbə', student_card_number='ST-1',
            account_status=Student.AccountStatus.APPROVED,
        )
        ProgramApplication.objects.create(program=self.open, student=student)
        self.client.force_login(user)
        data = self.client.get(f'{API}/programs/{self.open.slug}/').json()['data']
        self.assertIsNone(data['own_application_id'])


@override_settings(API_RATE_LIMIT_PER_MINUTE=0)
class PublicBootstrapTests(TestCase):
    def _data(self):
        response = self.client.get(f'{API}/bootstrap/')
        self.assertEqual(response.status_code, 200)
        return response.json()['data']

    def test_empty_site_has_no_spotlight(self):
        data = self._data()
        self.assertIsNone(data['spotlight'])
        for key in ('news', 'events', 'announcements', 'programs'):
            self.assertEqual(data[key], [], key)

    def test_uses_the_active_spotlight_only(self):
        HomeSpotlight.objects.create(title='Köhnə vitrin', is_active=False)
        HomeSpotlight.objects.create(title='Qış qəbulu', summary='Müraciətlər açıqdır', eyebrow='TEKNOFEST',
                                     link_url='/rezervasiya')
        spotlight = self._data()['spotlight']
        self.assertEqual(spotlight['title'], 'Qış qəbulu')
        self.assertEqual(spotlight['eyebrow'], 'TEKNOFEST')
        self.assertEqual(spotlight['link_url'], '/rezervasiya')
        self.assertEqual(spotlight['link_label'], 'Ətraflı')

    def test_sections_are_published_typed_and_capped(self):
        for index in range(6):
            news(f'Xəbər {index}')
        news('Gizli', is_published=False)
        news('Tədbir', content_type=NewsItem.ContentType.EVENT)
        program('Aktiv proqram')
        program('Qaralama', status=IncubationProgram.Status.DRAFT)
        program('Bitmiş', status=IncubationProgram.Status.COMPLETED)
        data = self._data()
        self.assertEqual(len(data['news']), 4)
        self.assertNotIn('Gizli', [row['title'] for row in data['news']])
        self.assertEqual([row['title'] for row in data['events']], ['Tədbir'])
        self.assertEqual([row['name'] for row in data['programs']], ['Aktiv proqram'])
