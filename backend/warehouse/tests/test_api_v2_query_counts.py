"""Every v2 list answers in a fixed number of queries, however many rows it returns.

Each case builds two rows, counts the queries one GET makes, builds four more
and counts again: the two counts must be equal. A serializer that reads a
relation per row (an N+1) makes the second count larger.
"""

from decimal import Decimal
from itertools import count

from django.contrib.auth.models import User
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from rest_framework_simplejwt.tokens import AccessToken

from warehouse.models import (
    Idea,
    IncubationProgram,
    InventoryBalance,
    Location,
    NewsCategory,
    NewsItem,
    Notification,
    Product,
    ProductRequest,
    ProductRequestItem,
    ProgramApplication,
    Student,
    StudentApplication,
    StudentApplicationEvent,
    Survey,
    SurveyResponse,
    Team,
    TeamMembership,
    TeamRequest,
)

API = '/api/v2'
serial = count(1)


class ListQueryCountTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('qc-student', 'qc@example.test', 'x')
        self.student = Student.objects.create(
            user=self.user, full_name='Sorğu Sayı', account_status=Student.AccountStatus.APPROVED,
        )
        self.auth = {'HTTP_AUTHORIZATION': f'Bearer {AccessToken.for_user(self.user)}'}
        self.location = Location.objects.create(name='QC Anbar')
        self.news_category = NewsCategory.objects.create(name='QC')

    def assertFlat(self, url, make, *, auth=True):
        """Same query count for 2 rows and for 6 rows."""
        headers = self.auth if auth else {}
        make(2)
        with CaptureQueriesContext(connection) as small:
            first = self.client.get(url, **headers)
        self.assertEqual(first.status_code, 200, first.content)
        make(4)
        with CaptureQueriesContext(connection) as large:
            second = self.client.get(url, **headers)
        self.assertEqual(second.status_code, 200, second.content)
        self.assertGreater(len(second.content), len(first.content), 'the new rows should be listed')
        self.assertEqual(
            len(small), len(large),
            f'{url}: {len(small)} queries for 2 rows, {len(large)} for 6.\n'
            + '\n'.join(q['sql'][:160] for q in large.captured_queries),
        )

    # factories ------------------------------------------------------------

    def _program(self, **extra):
        n = next(serial)
        return IncubationProgram.objects.create(
            name=f'QC Proqram {n}', slug=f'qc-proqram-{n}', status=IncubationProgram.Status.ACTIVE, **extra,
        )

    def _team(self, *, member=False):
        team = Team.objects.create(name=f'QC Komanda {next(serial)}', is_active=True)
        TeamMembership.objects.create(team=team, student=self.student, is_active=member)
        other = Student.objects.create(full_name=f'Üzv {next(serial)}')
        TeamMembership.objects.create(team=team, student=other, is_active=True)
        return team

    def _news(self, content_type):
        n = next(serial)
        return NewsItem.objects.create(
            title=f'QC xəbər {n}', slug=f'qc-xeber-{n}', content_type=content_type,
            category=self.news_category, is_published=True,
        )

    # public ---------------------------------------------------------------

    def test_public_news(self):
        self.assertFlat(f'{API}/public/news/', lambda n: [self._news(NewsItem.ContentType.NEWS) for _ in range(n)], auth=False)

    def test_public_programs(self):
        self.assertFlat(f'{API}/public/programs/', lambda n: [self._program() for _ in range(n)], auth=False)

    def test_public_bootstrap(self):
        def make(n):
            for _ in range(n):
                self._news(NewsItem.ContentType.NEWS)
                self._news(NewsItem.ContentType.EVENT)
                self._news(NewsItem.ContentType.ANNOUNCEMENT)
                self._program()
        self.assertFlat(f'{API}/public/bootstrap/', make, auth=False)

    # portal ---------------------------------------------------------------

    def test_portal_programs_with_own_applications(self):
        def make(n):
            for _ in range(n):
                ProgramApplication.objects.create(program=self._program(), student=self.student)
        self.assertFlat(f'{API}/programs/', make)

    def test_teams(self):
        self.assertFlat(f'{API}/teams/', lambda n: [self._team(member=True) for _ in range(n)])

    def test_team_requests(self):
        def make(n):
            for _ in range(n):
                TeamRequest.objects.create(name=f'QC sorğu {next(serial)}', requested_by=self.user)
        self.assertFlat(f'{API}/me/team-requests/', make)

    def test_ideas(self):
        def make(n):
            for _ in range(n):
                Idea.objects.create(title=f'QC ideya {next(serial)}', owner=self.student, team=self._team(member=True))
        self.assertFlat(f'{API}/ideas/', make)

    def test_products(self):
        def make(n):
            for _ in range(n):
                product = Product.objects.create(sku=f'QC-{next(serial)}', name='QC cihaz', unit='ədəd')
                InventoryBalance.objects.create(product=product, location=self.location, quantity=Decimal('2'))
        self.assertFlat(f'{API}/products/', make)

    def test_product_requests(self):
        def make(n):
            for _ in range(n):
                row = ProductRequest.objects.create(requested_by=self.user, team=self._team(member=True))
                ProductRequestItem.objects.create(request=row, product_name='QC cihaz', quantity=1)
        self.assertFlat(f'{API}/me/product-requests/', make)

    def test_program_applications(self):
        def make(n):
            for _ in range(n):
                ProgramApplication.objects.create(
                    program=self._program(), student=self.student, team=self._team(member=True),
                )
        self.assertFlat(f'{API}/me/program-applications/', make)

    def test_student_applications(self):
        def make(n):
            for _ in range(n):
                row = StudentApplication.objects.create(
                    student=self.student, title=f'QC müraciət {next(serial)}', category='other',
                    team=self._team(member=True),
                )
                StudentApplicationEvent.objects.create(application=row, status_to=row.status, actor=self.user)
        self.assertFlat(f'{API}/me/applications/', make)

    def test_surveys_open_and_program_bound(self):
        def make(n):
            for i in range(n):
                program = self._program()
                ProgramApplication.objects.create(
                    program=program, student=self.student, status=ProgramApplication.Status.APPROVED,
                )
                bound = Survey.objects.create(title=f'QC sorğu {next(serial)}', status=Survey.Status.ACTIVE, program=program)
                Survey.objects.create(title=f'QC açıq {next(serial)}', status=Survey.Status.ACTIVE)
                hidden = Survey.objects.create(
                    title=f'QC gizli {next(serial)}', status=Survey.Status.ACTIVE, program=self._program(),
                )
                if i % 2 == 0:
                    SurveyResponse.objects.create(survey=bound, respondent=self.user)
                self.assertTrue(hidden.pk)
        self.assertFlat(f'{API}/surveys/', make)

    def test_notifications(self):
        def make(n):
            for _ in range(n):
                Notification.objects.create(recipient=self.user, message=f'QC bildiriş {next(serial)}')
        self.assertFlat(f'{API}/notifications/', make)


class ListContentTests(TestCase):
    """The batched lookups give the same answers the per-row ones did."""

    def setUp(self):
        self.user = User.objects.create_user('qc-content', 'qcc@example.test', 'x')
        self.student = Student.objects.create(
            user=self.user, full_name='Məzmun', account_status=Student.AccountStatus.APPROVED,
        )
        self.auth = {'HTTP_AUTHORIZATION': f'Bearer {AccessToken.for_user(self.user)}'}

    def test_programs_show_only_the_students_own_application(self):
        mine = IncubationProgram.objects.create(name='Mənim', slug='menim', status=IncubationProgram.Status.ACTIVE)
        theirs = IncubationProgram.objects.create(name='Onların', slug='onlarin', status=IncubationProgram.Status.ACTIVE)
        own = ProgramApplication.objects.create(program=mine, student=self.student, status=ProgramApplication.Status.PENDING)
        ProgramApplication.objects.create(program=theirs, student=Student.objects.create(full_name='Başqası'))
        rows = {row['slug']: row for row in self.client.get(f'{API}/programs/', **self.auth).json()['data']}
        self.assertEqual((rows['menim']['own_application_id'], rows['menim']['own_application_status']), (own.id, 'pending'))
        self.assertEqual((rows['onlarin']['own_application_id'], rows['onlarin']['own_application_status']), (None, None))

    def test_team_member_count_counts_active_members_only(self):
        team = Team.objects.create(name='Sayılan', is_active=True)
        TeamMembership.objects.create(team=team, student=self.student, is_active=True)
        TeamMembership.objects.create(team=team, student=Student.objects.create(full_name='Aktiv'), is_active=True)
        TeamMembership.objects.create(team=team, student=Student.objects.create(full_name='Çıxıb'), is_active=False)
        row = self.client.get(f'{API}/teams/', **self.auth).json()['data'][0]
        self.assertEqual((row['member_count'], row['is_member']), (2, True))

    def test_product_availability_from_all_locations(self):
        first, second = Location.objects.create(name='A'), Location.objects.create(name='B')
        empty = Product.objects.create(sku='AV-0', name='Boş', unit='ədəd')
        limited = Product.objects.create(sku='AV-1', name='Az', unit='ədəd', min_stock=Decimal('5'))
        plenty = Product.objects.create(sku='AV-2', name='Çox', unit='ədəd', min_stock=Decimal('5'))
        InventoryBalance.objects.create(product=limited, location=first, quantity=Decimal('2'))
        InventoryBalance.objects.create(product=limited, location=second, quantity=Decimal('3'))
        InventoryBalance.objects.create(product=plenty, location=first, quantity=Decimal('4'))
        InventoryBalance.objects.create(product=plenty, location=second, quantity=Decimal('4'))
        rows = {row['name']: row['availability'] for row in self.client.get(f'{API}/products/', **self.auth).json()['data']}
        self.assertEqual(rows, {'Boş': 'unavailable', 'Az': 'limited', 'Çox': 'available'})
        detail = self.client.get(f'{API}/products/{limited.inventory_code}/', **self.auth).json()['data']
        self.assertEqual(detail['availability'], 'limited')

    def test_surveys_listed_with_completion(self):
        approved = IncubationProgram.objects.create(name='Qəbul', slug='qebul', status=IncubationProgram.Status.ACTIVE)
        pending = IncubationProgram.objects.create(name='Gözləyir', slug='gozleyir', status=IncubationProgram.Status.ACTIVE)
        ProgramApplication.objects.create(program=approved, student=self.student, status=ProgramApplication.Status.APPROVED)
        ProgramApplication.objects.create(program=pending, student=self.student, status=ProgramApplication.Status.PENDING)
        open_done = Survey.objects.create(title='Açıq, doldurulub', status=Survey.Status.ACTIVE)
        Survey.objects.create(title='Açıq', status=Survey.Status.ACTIVE)
        Survey.objects.create(title='Qəbul olunmuş proqram', status=Survey.Status.ACTIVE, program=approved)
        Survey.objects.create(title='Gözləyən proqram', status=Survey.Status.ACTIVE, program=pending)
        Survey.objects.create(title='Bağlı', status=Survey.Status.CLOSED)
        SurveyResponse.objects.create(survey=open_done, respondent=self.user)
        SurveyResponse.objects.create(
            survey=Survey.objects.get(title='Açıq'), respondent=User.objects.create_user('başqası', password='x'),
        )
        rows = {row['title']: row['completed'] for row in self.client.get(f'{API}/surveys/', **self.auth).json()['data']}
        self.assertEqual(rows, {'Açıq, doldurulub': True, 'Açıq': False, 'Qəbul olunmuş proqram': False})
