"""Space/equipment reservations (SRS faza 1): form, email code, tracking link, office decisions."""

from datetime import timedelta
from decimal import Decimal

from django.core import mail
from django.test import TestCase, override_settings
from django.utils import timezone

from warehouse import reservations
from warehouse import student_applications as service
from warehouse.models import (
    ApplicationTrackingToken,
    Center,
    InventoryBalance,
    Location,
    Product,
    ReservationDetails,
    StudentApplication,
    WorkArea,
)
from warehouse.tests.test_student_applications import bearer, make_student


Status = StudentApplication.Status


def _local(days, hour):
    moment = timezone.localtime() + timedelta(days=days)
    return moment.replace(hour=hour, minute=0, second=0, microsecond=0).strftime('%Y-%m-%dT%H:%M')


@override_settings(
    API_RATE_LIMIT_PER_MINUTE=0,
    API_RATE_LIMIT_ADMIN_PER_MINUTE=0,
    EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
    FRONTEND_PUBLIC_URL='https://aziinnovation.com',
    DEBUG=True,
)
class ReservationTests(TestCase):
    def setUp(self):
        self.location = Location.objects.get_or_create(name='SABAH.city')[0]
        self.center = Center.objects.get(slug='prototip-lab')
        self.other_center = Center.objects.get(slug='aim')
        self.printer = Product.objects.create(
            sku='T-PRN', name='3D printer', tracking_mode=Product.TrackingMode.DEVICE, training_required=True,
        )
        self.wire = Product.objects.create(sku='T-WIRE', name='Kabel dəsti', unit='dəst')
        self.hidden = Product.objects.create(sku='T-NONE', name='Başqa yerdə')
        InventoryBalance.objects.create(product=self.printer, location=self.location, quantity=Decimal('2'))
        InventoryBalance.objects.create(product=self.wire, location=self.location, quantity=Decimal('10'))
        self.desk = WorkArea.objects.create(center=self.center, name='Komanda masası 1', capacity=6)

    # -- helpers
    def form(self, **overrides):
        data = {
            'center': 'prototip-lab',
            'mode': 'individual',
            'purpose': 'prototype',
            'participant_category': 'student',
            'full_name': 'Qonaq Tələbə',
            'phone': '+994501234567',
            'faculty': 'İT',
            'program': 'Kompüter elmləri',
            'course': 2,
            'group_number': '651a',
            'title': 'Dron prototipi',
            'description': 'Qısa təsvir',
            'objective': 'Məqsəd',
            'expected_outcome': 'İşlək prototip',
            'items': [{'product_id': self.printer.pk, 'quantity': 1}, {'work_area_id': self.desk.pk, 'quantity': 3}],
            'slots': [{'kind': 'preferred', 'start_at': _local(2, 10), 'end_at': _local(2, 12)}],
            'experience': 'basic',
            'support_need': 'briefing',
            'accept_rules': True,
            'accept_privacy': True,
        }
        data.update(overrides)
        return data

    def verified_token(self, email='guest@example.com'):
        response = self.client.post('/api/v2/reservations/email-code/', {'email': email}, content_type='application/json')
        self.assertEqual(response.status_code, 201, response.content)
        body = response.json()['data']
        response = self.client.post(
            '/api/v2/reservations/email-code/verify/',
            {'challenge_id': body['challenge_id'], 'otp': body['debug_otp']},
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()['data']['verification_token']

    def submit_guest(self, **overrides):
        data = self.form(verification_token=self.verified_token(), **overrides)
        with self.captureOnCommitCallbacks(execute=True):  # guest mails go out after commit
            response = self.client.post('/api/v2/reservations/', data, content_type='application/json')
        self.assertEqual(response.status_code, 201, response.content)
        return response.json()['data']

    # -- catalog
    def test_catalog_lists_only_the_centers_stock_by_kind(self):
        data = self.client.get('/api/v2/centers/prototip-lab/resources/').json()['data']
        self.assertEqual([row['name'] for row in data['devices']], ['3D printer'])
        self.assertTrue(data['devices'][0]['training_required'])
        self.assertEqual([row['name'] for row in data['consumables']], ['Kabel dəsti'])
        self.assertEqual([row['name'] for row in data['work_areas']], ['Komanda masası 1'])
        self.assertEqual(self.client.get('/api/v2/centers/nope/resources/').status_code, 404)
        centers = self.client.get('/api/v2/centers/').json()['data']['centers']
        self.assertEqual([row['slug'] for row in centers], ['aim', 'prototip-lab'])

    # -- email code
    def test_email_code_cooldown_and_attempt_limit(self):
        first = self.client.post('/api/v2/reservations/email-code/', {'email': 'a@example.com'}, content_type='application/json')
        self.assertEqual(first.status_code, 201)
        again = self.client.post('/api/v2/reservations/email-code/', {'email': 'a@example.com'}, content_type='application/json')
        self.assertEqual(again.status_code, 429)
        challenge_id = first.json()['data']['challenge_id']
        for _ in range(reservations.otp_max_attempts()):
            wrong = self.client.post('/api/v2/reservations/email-code/verify/', {'challenge_id': challenge_id, 'otp': 'x'}, content_type='application/json')
            self.assertEqual(wrong.json()['error']['code'], 'otp_invalid')
        right = self.client.post(
            '/api/v2/reservations/email-code/verify/',
            {'challenge_id': challenge_id, 'otp': first.json()['data']['debug_otp']},
            content_type='application/json',
        )
        self.assertEqual(right.status_code, 429)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('təsdiq kodu', mail.outbox[0].subject)

    # -- guest flow
    def test_guest_reservation_creates_rows_and_mails_a_tracking_link(self):
        created = self.submit_guest()
        application = StudentApplication.objects.get(pk=created['id'])
        self.assertIsNone(application.student)
        self.assertEqual(application.category, StudentApplication.Category.RESERVATION)
        self.assertEqual(application.status, Status.SUBMITTED)
        details = application.reservation
        self.assertEqual(details.email, 'guest@example.com')
        self.assertIsNotNone(details.email_verified_at)
        self.assertEqual(details.items.count(), 2)
        self.assertEqual(details.slots.count(), 1)
        # only the hash is stored; the raw token from the response opens the application
        self.assertFalse(ApplicationTrackingToken.objects.filter(token_hash=created['tracking_token']).exists())
        tracked = self.client.get(f"/api/v2/track/{created['tracking_token']}/").json()['data']
        self.assertEqual(tracked['reference'], application.reference)
        self.assertEqual(tracked['reservation']['center']['slug'], 'prototip-lab')
        confirmation = [m for m in mail.outbox if application.reference in m.subject]
        self.assertEqual(len(confirmation), 1)
        self.assertIn('https://aziinnovation.com/track/', confirmation[0].body)

    def test_verification_token_is_single_use_and_survives_a_validation_error(self):
        token = self.verified_token()
        bad = self.client.post('/api/v2/reservations/', self.form(verification_token=token, accept_rules=False), content_type='application/json')
        self.assertEqual(bad.status_code, 400)
        self.assertIn('accept_rules', bad.json()['error']['fields'])
        ok = self.client.post('/api/v2/reservations/', self.form(verification_token=token), content_type='application/json')
        self.assertEqual(ok.status_code, 201)
        reused = self.client.post('/api/v2/reservations/', self.form(verification_token=token), content_type='application/json')
        self.assertEqual(reused.status_code, 401)
        self.assertEqual(reused.json()['error']['code'], 'verification_used')

    def test_without_verification_or_account_the_form_is_refused(self):
        response = self.client.post('/api/v2/reservations/', self.form(), content_type='application/json')
        self.assertEqual(response.status_code, 401)
        self.assertFalse(StudentApplication.objects.exists())

    # -- validation (SRS AT-02 and resource rules)
    def test_team_needs_name_and_matching_member_count(self):
        token = self.verified_token()
        response = self.client.post('/api/v2/reservations/', self.form(
            verification_token=token, mode='team', team_name='', team_size=3,
            members=[{'full_name': 'A'}, {'full_name': 'B'}],
        ), content_type='application/json')
        fields = response.json()['error']['fields']
        self.assertIn('team_name', fields)
        self.assertIn('members', fields)
        response = self.client.post('/api/v2/reservations/', self.form(
            verification_token=token, mode='team', team_name='Komanda', team_size=2,
            members=[{'full_name': 'A'}, {'full_name': 'B'}],
        ), content_type='application/json')
        self.assertEqual(response.status_code, 201, response.content)
        details = ReservationDetails.objects.get()
        self.assertEqual(details.members.count(), 2)
        self.assertTrue(details.members.first().is_leader)

    def test_individual_application_drops_team_fields(self):
        created = self.submit_guest(team_name='Unudulmuş ad')
        self.assertEqual(ReservationDetails.objects.get(application_id=created['id']).team_name, '')

    def test_resources_must_belong_to_the_center_and_fit_the_stock(self):
        token = self.verified_token()
        cases = [
            [{'product_id': self.hidden.pk, 'quantity': 1}],
            [{'product_id': self.printer.pk, 'quantity': 3}],
            [{'work_area_id': self.desk.pk, 'quantity': 7}],
            [{'product_id': self.wire.pk, 'work_area_id': self.desk.pk}],
        ]
        for items in cases:
            response = self.client.post('/api/v2/reservations/', self.form(verification_token=token, items=items), content_type='application/json')
            self.assertEqual(response.status_code, 400, items)
            self.assertIn('items.0', response.json()['error']['fields'])
        other = self.client.post('/api/v2/reservations/', self.form(verification_token=token, center='aim'), content_type='application/json')
        self.assertEqual(other.status_code, 400)

    def test_slots_must_be_future_same_day_and_ordered(self):
        token = self.verified_token()
        for slot in (
            {'start_at': _local(-1, 10), 'end_at': _local(-1, 11)},
            {'start_at': _local(2, 12), 'end_at': _local(2, 10)},
            {'start_at': _local(2, 10), 'end_at': _local(3, 10)},
            {'start_at': 'sabah', 'end_at': _local(2, 10)},
        ):
            response = self.client.post('/api/v2/reservations/', self.form(verification_token=token, slots=[slot]), content_type='application/json')
            self.assertEqual(response.status_code, 400, slot)
        none = self.client.post('/api/v2/reservations/', self.form(verification_token=token, slots=[]), content_type='application/json')
        self.assertIn('slots', none.json()['error']['fields'])

    def test_naive_times_are_baku_time(self):
        created = self.submit_guest()
        slot = ReservationDetails.objects.get(application_id=created['id']).slots.get()
        self.assertEqual(timezone.localtime(slot.start_at).hour, 10)
        self.assertEqual(slot.start_at.utcoffset(), timedelta(0))

    # -- account flow
    def test_approved_student_sends_without_email_code(self):
        student = make_student('rezerv')
        response = self.client.post('/api/v2/reservations/', self.form(), content_type='application/json', **bearer(student.user))
        self.assertEqual(response.status_code, 201, response.content)
        self.assertTrue(response.json()['data']['portal'])
        application = StudentApplication.objects.get()
        self.assertEqual(application.student, student)
        self.assertEqual(application.reservation.email, student.email)
        listed = self.client.get('/api/v2/me/applications/', **bearer(student.user)).json()['data']
        self.assertEqual(listed[0]['reservation']['center']['slug'], 'prototip-lab')

    def test_general_form_cannot_create_or_convert_reservations(self):
        student = make_student('generic')
        response = self.client.post(
            '/api/v2/me/applications/', {'category': 'reservation', 'title': 'x'},
            content_type='application/json', **bearer(student.user),
        )
        self.assertEqual(response.status_code, 400)
        self.assertNotIn('reservation', [row['value'] for row in service.category_rows()])

    # -- tracking link
    def test_tracking_link_expires_and_unknown_tokens_are_404(self):
        created = self.submit_guest()
        ApplicationTrackingToken.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.client.get(f"/api/v2/track/{created['tracking_token']}/").status_code, 410)
        self.assertEqual(self.client.get('/api/v2/track/not-a-token/').status_code, 404)

    def test_resend_answers_the_same_and_mails_only_the_owner(self):
        created = self.submit_guest()
        mail.outbox.clear()
        ApplicationTrackingToken.objects.update(created_at=timezone.now() - timedelta(minutes=5))
        with self.captureOnCommitCallbacks(execute=True):
            wrong = self.client.post('/api/v2/track/resend/', {'email': 'x@example.com', 'reference': created['reference']}, content_type='application/json')
            right = self.client.post('/api/v2/track/resend/', {'email': 'guest@example.com', 'reference': created['reference']}, content_type='application/json')
        self.assertEqual((wrong.status_code, right.status_code), (202, 202))
        self.assertEqual(wrong.json(), right.json())
        self.assertEqual([m.to for m in mail.outbox], [['guest@example.com']])

    def test_guest_withdraws_through_the_link(self):
        created = self.submit_guest()
        response = self.client.post(f"/api/v2/track/{created['tracking_token']}/withdraw/", {}, content_type='application/json')
        self.assertEqual(response.json()['data']['status'], Status.WITHDRAWN)
        again = self.client.post(f"/api/v2/track/{created['tracking_token']}/withdraw/", {}, content_type='application/json')
        self.assertEqual(again.status_code, 409)

    # -- office decisions (SRS status table)
    def test_status_table_and_needs_info_round_trip(self):
        created = self.submit_guest()
        application = StudentApplication.objects.get(pk=created['id'])
        self.assertEqual(service.staff_allowed_statuses(application), {Status.IN_REVIEW, Status.CANCELLED})
        with self.assertRaises(service.ApplicationTransitionError):
            service.staff_review(application, actor=None, status=Status.APPROVED)
        service.staff_review(application, actor=None, status=Status.IN_REVIEW)
        service.staff_review(application, actor=None, status=Status.NEEDS_INFO, response_note='Layihə linkini əlavə edin.')
        mail.outbox.clear()
        token = created['tracking_token']
        patched = self.client.patch(f'/api/v2/track/{token}/', {'project_link': 'https://example.com/p'}, content_type='application/json')
        self.assertEqual(patched.status_code, 200, patched.content)
        with self.captureOnCommitCallbacks(execute=True):
            submitted = self.client.post(f'/api/v2/track/{token}/submit/', {}, content_type='application/json').json()['data']
        self.assertEqual(submitted['status'], Status.IN_REVIEW)
        self.assertEqual(submitted['reservation']['project_link'], 'https://example.com/p')
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('/track/', mail.outbox[0].body)

    def test_approval_requires_an_interval_and_tells_the_guest(self):
        created = self.submit_guest()
        application = StudentApplication.objects.get(pk=created['id'])
        service.staff_review(application, actor=None, status=Status.IN_REVIEW)
        with self.assertRaises(service.ApplicationTransitionError):
            service.staff_review(application, actor=None, status=Status.APPROVED)
        start = timezone.now() + timedelta(days=2)
        with self.assertRaises(service.ApplicationTransitionError):
            service.staff_review(application, actor=None, status=Status.APPROVED, approved_interval=(start, start))
        mail.outbox.clear()
        with self.captureOnCommitCallbacks(execute=True):
            service.staff_review(application, actor=None, status=Status.APPROVED, approved_interval=(start, start + timedelta(hours=2)))
        application.reservation.refresh_from_db()
        self.assertEqual(application.reservation.approved_start_at, start)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('Təsdiqlənmiş vaxt', mail.outbox[0].body)
        self.assertEqual(
            service.staff_allowed_statuses(application), {Status.IN_PROGRESS, Status.CANCELLED, Status.NO_SHOW},
        )
        # moving an approved reservation records it and tells the applicant
        mail.outbox.clear()
        later = start + timedelta(days=1)
        with self.captureOnCommitCallbacks(execute=True):
            service.staff_review(application, actor=None, approved_interval=(later, later + timedelta(hours=1)))
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('vaxtı dəyişdi', mail.outbox[0].subject)
        for status in (Status.IN_PROGRESS, Status.COMPLETED):
            service.staff_review(application, actor=None, status=status)
        self.assertEqual(service.staff_allowed_statuses(application), set())
        self.assertIsNotNone(application.closed_at)

    def test_general_applications_keep_their_old_transitions(self):
        student = make_student('kohne')
        application = StudentApplication.objects.create(
            student=student, category=StudentApplication.Category.MENTORSHIP, title='x', status=Status.SUBMITTED,
        )
        self.assertIn(Status.APPROVED, service.staff_allowed_statuses(application))
        self.assertNotIn(Status.CANCELLED, service.staff_allowed_statuses(application))


@override_settings(
    API_RATE_LIMIT_PER_MINUTE=0,
    API_RATE_LIMIT_ADMIN_PER_MINUTE=0,
    EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
    ALLOWED_HOSTS=['testserver', 'office.example.com', 'inventory.example.com'],
    OFFICE_HOSTS=['office.example.com'],
    INVENTORY_HOSTS=['inventory.example.com'],
    INVENTORY_PUBLIC_URL='https://inventory.example.com',
    OFFICE_PUBLIC_URL='https://office.example.com',
)
class OfficeReservationTests(TestCase):
    def setUp(self):
        from django.contrib.auth.models import User
        self.admin = User.objects.create_superuser('boss', 'boss@example.com', 'Pass-12345!x')
        self.client.force_login(self.admin)
        center = Center.objects.get(slug='prototip-lab')
        start = timezone.now() + timedelta(days=3)
        self.application = StudentApplication.objects.create(
            category=StudentApplication.Category.RESERVATION, title='Lazer kəsim', status=Status.SUBMITTED,
            submitted_at=timezone.now(),
        )
        details = ReservationDetails.objects.create(
            application=self.application, center=center, mode='team', purpose='prototype',
            participant_category='other', full_name='Qonaq Müəllim', email='q@example.com', phone='+994501234567',
            affiliation='BMU', team_name='Lazer', team_size=2,
            rules_accepted_at=timezone.now(), privacy_accepted_at=timezone.now(), consent_version='test',
        )
        details.slots.create(kind='preferred', start_at=start, end_at=start + timedelta(hours=2))
        self.general = StudentApplication.objects.create(
            student=make_student('umumi'), category=StudentApplication.Category.MENTORSHIP, title='Mentor', status=Status.SUBMITTED,
        )

    def test_reservation_tab_is_separate_and_filters_by_center(self):
        page = self.client.get('/applications/?tab=reservation').content.decode()
        self.assertIn(self.application.reference, page)
        self.assertNotIn(self.general.reference, page)
        self.assertIn('Prototip Lab · Komanda', page)
        other = self.client.get('/applications/?tab=reservation&category=aim').content.decode()
        self.assertNotIn(self.application.reference, other)
        electronic = self.client.get('/applications/?tab=electronic').content.decode()
        self.assertIn(self.general.reference, electronic)
        self.assertNotIn(self.application.reference, electronic)

    def test_detail_shows_the_guest_and_approval_takes_the_interval(self):
        page = self.client.get(f'/applications/{self.application.pk}/').content.decode()
        for text in ('Müraciətçi', 'Hesabsız', 'Resurslar və vaxt', 'name="approved_date"'):
            self.assertIn(text, page)
        service.staff_review(self.application, actor=self.admin, status=Status.IN_REVIEW)
        self.application.refresh_from_db()
        url = f'/applications/{self.application.pk}/review/'
        refused = self.client.post(url, {'status': 'approved', 'version': service.review_version(self.application)})
        self.assertIn('invalid_transition', refused['Location'])
        day = (timezone.localdate() + timedelta(days=3)).isoformat()
        with self.captureOnCommitCallbacks(execute=True):
            done = self.client.post(url, {
                'status': 'approved', 'version': service.review_version(self.application),
                'approved_date': day, 'approved_start': '10:00', 'approved_end': '12:30',
            })
        self.assertIn('status=updated', done['Location'])
        self.application.refresh_from_db()
        self.assertEqual(self.application.status, Status.APPROVED)
        self.assertEqual(timezone.localtime(self.application.reservation.approved_end_at).strftime('%H:%M'), '12:30')
        self.assertEqual(mail.outbox[-1].to, ['q@example.com'])

    def test_navigation_follows_the_host(self):
        office = self.client.get('/applications/', HTTP_HOST='office.example.com').content.decode()
        self.assertNotIn('href="/operations/"', office)
        self.assertIn('href="/tto/"', office)
        self.assertIn('https://inventory.example.com/', office)
        self.assertRedirects(self.client.get('/', HTTP_HOST='office.example.com'), '/tto/', fetch_redirect_response=False)
        inventory = self.client.get('/applications/', HTTP_HOST='inventory.example.com').content.decode()
        self.assertIn('href="/operations/"', inventory)
        self.assertNotIn('href="/tto/"', inventory)
        both = self.client.get('/applications/').content.decode()
        self.assertIn('href="/operations/"', both)
        self.assertIn('href="/tto/"', both)

    def test_centers_page_edits_the_space_and_its_work_areas(self):
        center = Center.objects.get(slug='aim')
        page = self.client.get('/centers/')
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, 'ADNSU–AİM İnnovasiya Mərkəzi')
        created = self.client.post(f'/centers/{center.pk}/areas/', {
            f'new-{center.pk}-name': 'İclas otağı', f'new-{center.pk}-kind': 'meeting',
            f'new-{center.pk}-capacity': '8', f'new-{center.pk}-is_active': 'on',
        })
        self.assertIn('area_created', created['Location'])
        area = WorkArea.objects.get(center=center, name='İclas otağı')
        duplicate = self.client.post(f'/centers/{center.pk}/areas/', {
            f'new-{center.pk}-name': 'İclas otağı', f'new-{center.pk}-kind': 'meeting', f'new-{center.pk}-capacity': '2',
        })
        self.assertIn('status=invalid', duplicate['Location'])
        self.client.post(f'/centers/{center.pk}/areas/{area.pk}/', {
            f'area-{area.pk}-name': 'İclas otağı', f'area-{area.pk}-kind': 'meeting', f'area-{area.pk}-capacity': '10',
        })
        area.refresh_from_db()
        self.assertEqual((area.capacity, area.is_active), (10, False))
        form = self.client.get(f'/centers/{center.pk}/edit/')
        self.assertContains(form, 'name="working_hours"')
        saved = self.client.post(f'/centers/{center.pk}/edit/', {
            'name': center.name, 'short_name': 'AİM', 'slug': 'ignored', 'location': center.location_id,
            'working_hours': 'B.e.–Cümə 10:00–18:00', 'sort_order': 1, 'is_active': 'on',
        })
        self.assertIn('status=updated', saved['Location'])
        center.refresh_from_db()
        self.assertEqual((center.slug, center.working_hours), ('aim', 'B.e.–Cümə 10:00–18:00'))
