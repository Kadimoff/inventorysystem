from django.contrib.auth.models import Group, User
from django.core import mail
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework_simplejwt.tokens import RefreshToken

from warehouse.models import (
    NewsItem,
    RegistrationOtpChallenge,
    RegistrationRequest,
    Student,
    StudentApplication,
    Team,
    TeamMembership,
)
from warehouse.permissions import ROLE_OPERATOR, ROLE_STUDENT


NEWS_KEYS = {
    'id', 'slug', 'title', 'summary', 'content', 'content_type', 'category', 'cover_url',
    'event_date', 'event_location', 'event_status', 'published_at',
}


@override_settings(API_RATE_LIMIT_PER_MINUTE=0)
class AnnouncementPublicApiTests(TestCase):
    def setUp(self):
        self.published = NewsItem.objects.create(
            title='Qəbul elanı', summary='Qısa', content='Tam mətn', content_type=NewsItem.ContentType.ANNOUNCEMENT,
        )
        self.hidden = NewsItem.objects.create(
            title='Gizli elan', content_type=NewsItem.ContentType.ANNOUNCEMENT, is_published=False,
        )
        self.news = NewsItem.objects.create(title='Adi xəbər', content_type=NewsItem.ContentType.NEWS)

    def test_list_and_detail(self):
        listed = self.client.get('/api/v2/public/announcements/')
        self.assertEqual(listed.status_code, 200, listed.content)
        body = listed.json()
        self.assertEqual([row['slug'] for row in body['data']], [self.published.slug])
        self.assertEqual(body['meta']['total'], 1)
        self.assertEqual(set(body['data'][0]), NEWS_KEYS)
        self.assertEqual(body['data'][0]['content_type'], 'announcement')
        self.assertEqual(body['data'][0]['content'], '')
        detail = self.client.get(f'/api/v2/public/announcements/{self.published.slug}/')
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.json()['data']['content'], 'Tam mətn')
        self.assertEqual(self.client.get(f'/api/v2/public/announcements/{self.hidden.slug}/').status_code, 404)
        self.assertEqual(self.client.get(f'/api/v2/public/announcements/{self.news.slug}/').status_code, 404)
        self.assertEqual(self.client.get(f'/api/v2/public/news/{self.published.slug}/').status_code, 404)
        searched = self.client.get('/api/v2/public/announcements/?q=qəbul').json()
        self.assertEqual(len(searched['data']), 1)

    def test_bootstrap_includes_latest_five_published_announcements(self):
        for index in range(6):
            NewsItem.objects.create(title=f'Elan {index}', content_type=NewsItem.ContentType.ANNOUNCEMENT)
        response = self.client.get('/api/v2/public/bootstrap/')
        self.assertEqual(response.status_code, 200)
        data = response.json()['data']
        self.assertIn('announcements', data)
        self.assertEqual(len(data['announcements']), 5)
        self.assertTrue(all(row['content_type'] == 'announcement' for row in data['announcements']))
        self.assertNotIn(self.hidden.slug, [row['slug'] for row in data['announcements']])
        self.assertEqual([row['slug'] for row in data['news']], [self.news.slug])


class AnnouncementOperatorPanelTests(TestCase):
    def setUp(self):
        self.operator = User.objects.create_user('operator-elan', password='x')
        self.operator.groups.add(Group.objects.get_or_create(name=ROLE_OPERATOR)[0])
        self.legacy_student = User.objects.create_user('legacy-elan', password='x')
        self.legacy_student.groups.add(Group.objects.get_or_create(name=ROLE_STUDENT)[0])
        self.root = User.objects.create_superuser('root-elan', 'root-elan@example.com', 'Root-Pass-1!')

    def test_operator_can_create_edit_and_delete_announcements(self):
        self.client.force_login(self.operator)
        listing = self.client.get('/announcements-admin/')
        self.assertEqual(listing.status_code, 200)
        self.assertContains(listing, 'Elanlar')
        self.assertContains(listing, 'href="/announcements-admin/"')
        self.assertEqual(self.client.get('/announcements-admin/new/').status_code, 200)
        created = self.client.post('/announcements-admin/new/', {
            'title': 'Hakaton elanı',
            'summary': 'Qeydiyyat açıqdır',
            'content': 'Detallar',
            'priority': '1',
            'is_published': 'on',
            'event_location': 'Bu sahə elan üçün saxlanmır',
        })
        self.assertRedirects(created, '/announcements-admin/?status=created', fetch_redirect_response=False)
        item = NewsItem.objects.get(title='Hakaton elanı')
        self.assertEqual(item.content_type, NewsItem.ContentType.ANNOUNCEMENT)
        self.assertEqual(item.event_location, '')
        self.assertEqual(item.created_by, self.operator)
        self.assertEqual(self.client.get(f'/announcements-admin/{item.pk}/edit/').status_code, 200)
        edited = self.client.post(f'/announcements-admin/{item.pk}/edit/', {
            'title': 'Hakaton elanı (yeniləndi)', 'priority': '0', 'is_published': 'on',
        })
        self.assertEqual(edited.status_code, 302)
        item.refresh_from_db()
        self.assertEqual(item.title, 'Hakaton elanı (yeniləndi)')
        news = NewsItem.objects.create(title='Xəbər', content_type=NewsItem.ContentType.NEWS)
        self.assertEqual(self.client.get(f'/announcements-admin/{news.pk}/edit/').status_code, 404)
        self.assertEqual(self.client.post(f'/announcements-admin/{item.pk}/delete/').status_code, 302)
        self.assertFalse(NewsItem.objects.filter(pk=item.pk).exists())

    def test_students_cannot_manage_announcements(self):
        self.client.force_login(self.legacy_student)
        self.assertEqual(self.client.get('/announcements-admin/').status_code, 403)
        self.assertEqual(self.client.post('/announcements-admin/new/', {'title': 'X'}).status_code, 403)
        self.assertFalse(NewsItem.objects.exists())

    def test_operator_nav_shows_announcements_and_root_content_center_tab(self):
        self.client.force_login(self.operator)
        page = self.client.get('/applications/')
        self.assertContains(page, 'href="/announcements-admin/"')
        NewsItem.objects.create(title='Mərkəz elanı', content_type=NewsItem.ContentType.ANNOUNCEMENT)
        self.client.force_login(self.root)
        tab = self.client.get('/content-admin/?tab=announcements')
        self.assertEqual(tab.status_code, 200)
        self.assertContains(tab, 'Mərkəz elanı')
        self.assertContains(tab, '/announcements-admin/')


@override_settings(
    EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
    API_CORS_ALLOWED_ORIGINS=['http://testserver'],
    FRONTEND_PUBLIC_URL='http://testserver',
    API_RATE_LIMIT_PER_MINUTE=0,
)
class RegistrationProfileFieldsTests(TestCase):
    password = 'Portal-Strong-934!'
    base_payload = {
        'first_name': 'Aysel',
        'last_name': 'Məmmədova',
        'father_name': 'Elçin',
        'student_card_number': 'ST-EXTRA-001',
        'email': 'aysel.extra@example.com',
    }

    def _register(self, **extra):
        requested = self.client.post(
            '/api/v2/auth/register/otp/request/', {**self.base_payload, **extra}, content_type='application/json',
        )
        self.assertEqual(requested.status_code, 201, requested.content)
        otp = mail.outbox[-1].body.split('Təsdiq kodunuz: ', 1)[1].splitlines()[0]
        verified = self.client.post(
            '/api/v2/auth/register/otp/verify/',
            {'challenge_id': requested.json()['data']['challenge_id'], 'otp': otp},
            content_type='application/json',
        )
        completed = self.client.post(
            '/api/v2/auth/register/complete/',
            {
                'registration_token': verified.json()['data']['registration_token'],
                'password': self.password,
                'password_confirm': self.password,
            },
            content_type='application/json',
        )
        self.assertEqual(completed.status_code, 201, completed.content)
        return requested.json()['data']['challenge_id']

    def test_extra_fields_are_persisted_on_challenge_student_and_request(self):
        extra = {
            'phone': '+994 50 123 45 67', 'faculty': 'İnformasiya texnologiyaları',
            'specialty': 'Kompüter mühəndisliyi', 'group_number': '651a2',
        }
        challenge_id = self._register(**extra)
        challenge = RegistrationOtpChallenge.objects.get(pk=challenge_id)
        student = Student.objects.get(email='aysel.extra@example.com')
        request = RegistrationRequest.objects.get(student=student)
        for field, value in extra.items():
            with self.subTest(field=field):
                self.assertEqual(getattr(challenge, field), value)
                self.assertEqual(getattr(student, field), value)
                self.assertEqual(getattr(request, field), value)

    def test_extra_fields_are_optional(self):
        self._register()
        student = Student.objects.get(email='aysel.extra@example.com')
        self.assertEqual((student.phone, student.faculty, student.specialty, student.group_number), ('', '', '', ''))

    def test_relinked_student_keeps_operator_data_when_not_supplied(self):
        Student.objects.create(
            full_name='Köhnə', student_card_number='ST-EXTRA-001', email='aysel.extra@example.com',
            faculty='Operator fakültəsi', phone='+994700000000',
        )
        self._register(group_number='G-9')
        student = Student.objects.get(student_card_number='ST-EXTRA-001')
        self.assertEqual(student.faculty, 'Operator fakültəsi')
        self.assertEqual(student.phone, '+994700000000')
        self.assertEqual(student.group_number, 'G-9')

    def test_extra_fields_are_validated(self):
        cases = [
            ({'faculty': 'x' * 161}, 'faculty'),
            ({'specialty': 'x' * 181}, 'specialty'),
            ({'group_number': 'x' * 81}, 'group_number'),
            ({'phone': '1' * 41}, 'phone'),
            ({'phone': 'zəng et'}, 'phone'),
            ({'first_name': 'x' * 121}, 'first_name'),
        ]
        for payload, field in cases:
            with self.subTest(field=field):
                response = self.client.post(
                    '/api/v2/auth/register/otp/request/', {**self.base_payload, **payload}, content_type='application/json',
                )
                self.assertEqual(response.status_code, 400, response.content)
                self.assertIn(field, response.json()['error']['fields'])
        self.assertFalse(RegistrationOtpChallenge.objects.exists())

    def test_me_patch_updates_profile_fields(self):
        user = User.objects.create_user('me-patch', 'me-patch@example.com', self.password)
        student = Student.objects.create(user=user, full_name='Me Patch', email=user.email)
        headers = {'HTTP_AUTHORIZATION': f'Bearer {RefreshToken.for_user(user).access_token}'}
        response = self.client.patch(
            '/api/v2/me/',
            {'phone': '+994551112233', 'faculty': 'Energetika', 'specialty': 'Elektrik', 'group_number': 'E-12', 'bio': 'Salam'},
            content_type='application/json',
            **headers,
        )
        self.assertEqual(response.status_code, 200, response.content)
        data = response.json()['data']
        self.assertEqual((data['phone'], data['faculty'], data['specialty'], data['group_number']),
                         ('+994551112233', 'Energetika', 'Elektrik', 'E-12'))
        student.refresh_from_db()
        self.assertEqual(student.group_number, 'E-12')
        self.assertEqual(student.bio, 'Salam')
        too_long = self.client.patch('/api/v2/me/', {'faculty': 'x' * 200}, content_type='application/json', **headers)
        self.assertEqual(too_long.status_code, 400)
        bad_phone = self.client.patch('/api/v2/me/', {'phone': 'abc'}, content_type='application/json', **headers)
        self.assertEqual(bad_phone.status_code, 400)
        student.refresh_from_db()
        self.assertEqual(student.faculty, 'Energetika')


class StudentsCsvExportTests(TestCase):
    def setUp(self):
        self.operator = User.objects.create_user('operator-csv', password='x')
        self.operator.groups.add(Group.objects.get_or_create(name=ROLE_OPERATOR)[0])
        self.legacy_student = User.objects.create_user('legacy-csv', password='x')
        self.legacy_student.groups.add(Group.objects.get_or_create(name=ROLE_STUDENT)[0])
        portal_user = User.objects.create_user('portal-csv', password='x')
        self.student = Student.objects.create(
            user=portal_user, full_name='Şəms Əliyeva', father_name='Ağa', student_card_number='CSV-001',
            email='sems@example.com', phone='+994501234567', faculty='Neft-qaz', specialty='Geologiya',
            group_number='G-1', account_status=Student.AccountStatus.APPROVED,
        )
        team = Team.objects.create(name='Günəş')
        TeamMembership.objects.create(student=self.student, team=team, is_active=True, is_primary=True)
        Student.objects.create(full_name='=HYPERLINK("x")', faculty='Digər')

    def test_operator_gets_utf8_bom_csv(self):
        self.client.force_login(self.operator)
        response = self.client.get('/students/export/csv/')
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response['Content-Type'].startswith('text/csv'))
        self.assertTrue(response.content.startswith(b'\xef\xbb\xbf'))
        lines = response.content.decode('utf-8-sig').splitlines()
        self.assertEqual(
            lines[0],
            'Ad Soyad,Ata adı,Tələbə bileti,Email,Telefon,Fakültə,İxtisas,Qrup,Hesab statusu,Komanda,Yaradılma tarixi',
        )
        row = next(line for line in lines if line.startswith('Şəms'))
        today = timezone.localdate().strftime('%Y-%m-%d')
        self.assertTrue(row.startswith(
            f'Şəms Əliyeva,Ağa,CSV-001,sems@example.com,+994501234567,Neft-qaz,Geologiya,G-1,Təsdiqlənib,Günəş,{today}'
        ), row)
        self.assertIn('"\'=HYPERLINK(""x"")"', response.content.decode('utf-8-sig'))
        filtered = self.client.get('/students/export/csv/?faculty=Neft-qaz').content.decode('utf-8-sig')
        self.assertEqual(len(filtered.splitlines()), 2)

    def test_students_cannot_export(self):
        self.client.force_login(self.legacy_student)
        self.assertEqual(self.client.get('/students/export/csv/').status_code, 403)
        self.client.force_login(self.student.user)
        self.assertEqual(self.client.get('/students/export/csv/').status_code, 403)
        self.client.logout()
        self.assertEqual(self.client.get('/students/export/csv/').status_code, 302)

    def test_students_list_shows_csv_button_for_operator(self):
        self.client.force_login(self.operator)
        self.assertContains(self.client.get('/students/'), 'href="/students/export/csv/"')


class DjangoAdminRegistrationTests(TestCase):
    def setUp(self):
        self.root = User.objects.create_superuser('root-admin', 'root-admin@example.com', 'Root-Pass-1!')
        portal_user = User.objects.create_user('admin-student', password='x')
        self.student = Student.objects.create(user=portal_user, full_name='Admin Test', email='a@example.com')
        self.application = StudentApplication.objects.create(
            student=self.student, title='Admin müraciəti', description='x', category='funding', status='submitted',
        )
        self.client.force_login(self.root)

    def test_student_application_admin_pages(self):
        base = '/admin/warehouse/studentapplication/'
        self.assertContains(self.client.get(base), self.application.reference)
        for query in ('?status__exact=submitted', '?category__exact=funding', '?priority__exact=normal', '?q=Admin'):
            with self.subTest(query=query):
                response = self.client.get(base + query)
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, self.application.reference)
        self.assertEqual(self.client.get(f'{base}{self.application.pk}/change/').status_code, 200)

    def test_admin_status_change_records_timeline_and_notifies(self):
        url = f'/admin/warehouse/studentapplication/{self.application.pk}/change/'
        response = self.client.post(url, {
            'student': self.student.pk, 'team': '', 'category': 'funding', 'title': 'Admin müraciəti',
            'description': 'x', 'expected_outcome': '', 'contact_email': '', 'contact_phone': '',
            'status': 'approved', 'priority': 'normal', 'assigned_to': '', 'response_note': 'Təbriklər',
            'internal_note': '',
            'events-TOTAL_FORMS': '0', 'events-INITIAL_FORMS': '0', 'events-MIN_NUM_FORMS': '0', 'events-MAX_NUM_FORMS': '1000',
        })
        self.assertEqual(response.status_code, 302, response.content[:2000])
        self.application.refresh_from_db()
        self.assertEqual(self.application.status, 'approved')
        event = self.application.events.get()
        self.assertEqual((event.status_from, event.status_to, event.note), ('submitted', 'approved', 'Təbriklər'))
        self.assertTrue(portal_user_has_notification(self.student.user))

    def test_news_admin_filters_by_announcement_content_type(self):
        NewsItem.objects.create(title='Admin elanı', content_type=NewsItem.ContentType.ANNOUNCEMENT)
        NewsItem.objects.create(title='Admin xəbəri', content_type=NewsItem.ContentType.NEWS)
        response = self.client.get('/admin/warehouse/newsitem/?content_type__exact=announcement')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Admin elanı')
        self.assertNotContains(response, 'Admin xəbəri')


def portal_user_has_notification(user):
    return user.portal_notifications.filter(notification_type='student_application').exists()
