import shutil
import tempfile
from unittest import mock

from django.contrib.auth.models import Group, User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework_simplejwt.tokens import RefreshToken

from warehouse import student_applications as service
from warehouse.models import (
    AuditLog,
    Notification,
    ProductRequest,
    ProgramApplication,
    IncubationProgram,
    RegistrationRequest,
    Student,
    StudentApplication,
    StudentApplicationEvent,
    Team,
    TeamMembership,
    TeamRequest,
)
from warehouse.permissions import DEFAULT_ROLE_PERMISSIONS, ROLE_OPERATOR, ROLE_STUDENT


PDF_BYTES = b'%PDF-1.4\n% test\n'
PNG_BYTES = b'\x89PNG\r\n\x1a\n' + b'\x00' * 32

CONTRACT_KEYS = {
    'id', 'reference', 'category', 'category_label', 'title', 'description', 'expected_outcome', 'team',
    'contact_email', 'contact_phone', 'attachment_name', 'status', 'status_label', 'response_note',
    'submitted_at', 'reviewed_at', 'closed_at', 'created_at', 'updated_at', 'timeline',
    'can_edit', 'can_submit', 'can_withdraw', 'reservation',
}
CONTRACT_CATEGORIES = [
    'startup_support', 'incubation', 'ip_patent', 'tech_transfer', 'prototype_lab',
    'mentorship', 'funding', 'event_participation', 'document_request', 'other',
]


class PrivateStorageMixin:
    def setUp(self):
        super().setUp()
        self._private_dir = tempfile.mkdtemp(prefix='student-apps-')
        storage = StudentApplication._meta.get_field('attachment').storage
        patcher = mock.patch.object(storage, 'location', self._private_dir)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(shutil.rmtree, self._private_dir, ignore_errors=True)


def make_student(username, *, status=Student.AccountStatus.APPROVED, **extra):
    user = User.objects.create_user(username=username, email=f'{username}@example.com', password='Pass-12345!x')
    group, _ = Group.objects.get_or_create(name=ROLE_STUDENT)
    user.groups.add(group)
    defaults = {
        'full_name': f'{username.title()} Tələbə',
        'email': user.email,
        'phone': '+994501112233',
        'faculty': 'İT fakültəsi',
        'specialty': 'Kompüter elmləri',
        'group_number': '651a',
        'student_card_number': f'CARD-{username}',
        'account_status': status,
    }
    defaults.update(extra)
    student = Student.objects.create(user=user, **defaults)
    return student


def bearer(user):
    return {'HTTP_AUTHORIZATION': f'Bearer {RefreshToken.for_user(user).access_token}'}


@override_settings(API_RATE_LIMIT_PER_MINUTE=0, API_RATE_LIMIT_ADMIN_PER_MINUTE=0)
class StudentApplicationApiTests(PrivateStorageMixin, TestCase):
    url = '/api/v2/me/applications/'

    def setUp(self):
        super().setUp()
        self.student = make_student('aysel')
        self.headers = bearer(self.student.user)
        self.other = make_student('nicat')
        self.other_headers = bearer(self.other.user)
        self.pending = make_student('pending', status=Student.AccountStatus.PENDING)
        self.team = Team.objects.create(name='Orbit')
        TeamMembership.objects.create(student=self.student, team=self.team, is_active=True)
        self.foreign_team = Team.objects.create(name='Foreign')

    def _create(self, headers=None, **payload):
        data = {'category': 'ip_patent', 'title': 'Patent dəstəyi', 'description': 'Təsvir', **payload}
        return self.client.post(self.url, data, content_type='application/json', **(headers or self.headers))

    # ── reference + categories ──

    def test_reference_is_sequential_per_year(self):
        year = timezone.localdate().year
        first = self._create().json()['data']
        second = self._create().json()['data']
        self.assertEqual(first['reference'], f'MRC-{year}-00001')
        self.assertEqual(second['reference'], f'MRC-{year}-00002')
        self.assertEqual(StudentApplication.allocate_reference(year=2031), 'MRC-2031-00001')
        self.assertEqual(StudentApplication.allocate_reference(year=2031), 'MRC-2031-00002')
        self.assertEqual(self._create().json()['data']['reference'], f'MRC-{year}-00003')

    def test_reference_is_assigned_on_model_save(self):
        row = StudentApplication.objects.create(student=self.student, title='Birbaşa', category='other')
        self.assertRegex(row.reference, r'^MRC-\d{4}-\d{5}$')
        row.title = 'Yeniləndi'
        row.save()
        row.refresh_from_db()
        self.assertRegex(row.reference, r'^MRC-\d{4}-00001$')

    def test_categories_endpoint_is_public_and_matches_contract(self):
        response = self.client.get('/api/v2/application-categories/')
        self.assertEqual(response.status_code, 200, response.content)
        rows = response.json()['data']
        self.assertEqual([row['value'] for row in rows], CONTRACT_CATEGORIES)
        for row in rows:
            self.assertEqual(set(row), {'value', 'label', 'description'})
            self.assertTrue(row['label'])
            self.assertTrue(row['description'])
        self.assertEqual(rows[2]['label'], 'Əqli mülkiyyət / patent')

    # ── permissions ──

    def test_anonymous_is_rejected_everywhere(self):
        row = StudentApplication.objects.create(student=self.student, title='X', category='other')
        for method, path in [
            ('get', self.url), ('post', self.url), ('get', f'{self.url}{row.pk}/'),
            ('patch', f'{self.url}{row.pk}/'), ('post', f'{self.url}{row.pk}/submit/'),
            ('post', f'{self.url}{row.pk}/withdraw/'), ('get', f'{self.url}{row.pk}/attachment/'),
        ]:
            with self.subTest(method=method, path=path):
                response = getattr(self.client, method)(path, {}, content_type='application/json')
                self.assertEqual(response.status_code, 401)

    def test_pending_student_is_forbidden(self):
        headers = bearer(self.pending.user)
        listed = self.client.get(self.url, **headers)
        self.assertEqual(listed.status_code, 403)
        self.assertEqual(listed.json()['error']['code'], 'account_not_approved')
        created = self._create(headers=headers)
        self.assertEqual(created.status_code, 403)
        self.assertFalse(StudentApplication.objects.exists())

    def test_staff_user_without_student_profile_is_forbidden(self):
        admin = User.objects.create_superuser('root-apps', 'root-apps@example.com', 'Root-Pass-123!')
        response = self.client.get(self.url, **bearer(admin))
        self.assertEqual(response.status_code, 403)

    def test_other_students_record_is_not_found(self):
        row = StudentApplication.objects.create(
            student=self.other, title='Başqasının', category='other', description='x',
            attachment=SimpleUploadedFile('a.pdf', PDF_BYTES), attachment_name='a.pdf',
        )
        base = f'{self.url}{row.pk}/'
        self.assertEqual(self.client.get(base, **self.headers).status_code, 404)
        self.assertEqual(self.client.patch(base, {'title': 'Hack'}, content_type='application/json', **self.headers).status_code, 404)
        self.assertEqual(self.client.post(f'{base}submit/', **self.headers).status_code, 404)
        self.assertEqual(self.client.post(f'{base}withdraw/', **self.headers).status_code, 404)
        self.assertEqual(self.client.get(f'{base}attachment/', **self.headers).status_code, 404)
        row.refresh_from_db()
        self.assertEqual(row.title, 'Başqasının')
        self.assertEqual(row.status, StudentApplication.Status.DRAFT)

    # ── create / list / detail ──

    def test_create_draft_matches_contract_and_prefills_contacts(self):
        response = self._create(expected_outcome='Patent', team_id=self.team.id)
        self.assertEqual(response.status_code, 201, response.content)
        data = response.json()['data']
        self.assertEqual(set(data), CONTRACT_KEYS)
        self.assertEqual(data['status'], 'draft')
        self.assertEqual(data['status_label'], 'Qaralama')
        self.assertEqual(data['category_label'], 'Əqli mülkiyyət / patent')
        self.assertEqual(data['team'], {'id': self.team.id, 'name': 'Orbit'})
        self.assertEqual(data['contact_email'], self.student.email)
        self.assertEqual(data['contact_phone'], self.student.phone)
        self.assertEqual(data['attachment_name'], '')
        self.assertIsNone(data['submitted_at'])
        self.assertTrue(data['can_edit'] and data['can_submit'] and data['can_withdraw'])
        self.assertEqual([row['status'] for row in data['timeline']], ['draft'])
        self.assertFalse(Notification.objects.filter(recipient=self.student.user).exists())
        self.assertTrue(AuditLog.objects.filter(action='student_application.create').exists())

    def test_create_with_submit_flag_submits_and_notifies(self):
        response = self._create(submit=True, contact_email='Other@Example.com', contact_phone='+994 55 000 00 00')
        self.assertEqual(response.status_code, 201, response.content)
        data = response.json()['data']
        self.assertEqual(data['status'], 'submitted')
        self.assertIsNotNone(data['submitted_at'])
        self.assertEqual(data['contact_email'], 'other@example.com')
        self.assertEqual(data['contact_phone'], '+994 55 000 00 00')
        self.assertFalse(data['can_edit'])
        self.assertTrue(data['can_withdraw'])
        note = Notification.objects.get(recipient=self.student.user)
        self.assertEqual(note.notification_type, 'student_application')
        self.assertIn(data['reference'], note.message)
        self.assertEqual(note.action_url, f'/portal/applications/{data["id"]}')

    def test_create_validation_errors(self):
        cases = [
            ({'title': ''}, 'validation_error', 'title'),
            ({'category': 'unknown'}, 'validation_error', 'category'),
            ({'team_id': self.foreign_team.id}, 'invalid_team', 'team_id'),
            ({'contact_email': 'bad-email'}, 'validation_error', 'contact_email'),
            ({'contact_phone': 'call me'}, 'validation_error', 'contact_phone'),
            ({'title': 'x' * 201}, 'validation_error', 'title'),
            ({'description': '', 'submit': True}, 'application_incomplete', 'description'),
        ]
        for payload, code, field in cases:
            with self.subTest(payload=payload):
                response = self._create(**payload)
                self.assertEqual(response.status_code, 400, response.content)
                body = response.json()['error']
                self.assertEqual(body['code'], code)
                self.assertIn(field, body['fields'])
        self.assertFalse(StudentApplication.objects.exists())

    def test_list_returns_only_own_records_with_filters_and_pagination(self):
        own_draft = self._create().json()['data']
        own_submitted = self._create(submit=True).json()['data']
        self._create(headers=self.other_headers, submit=True)
        listed = self.client.get(self.url, **self.headers)
        self.assertEqual(listed.status_code, 200)
        body = listed.json()
        self.assertEqual({row['id'] for row in body['data']}, {own_draft['id'], own_submitted['id']})
        self.assertEqual(body['meta']['total'], 2)
        filtered = self.client.get(f'{self.url}?status=submitted', **self.headers).json()
        self.assertEqual([row['id'] for row in filtered['data']], [own_submitted['id']])
        multi = self.client.get(f'{self.url}?status=submitted,draft&limit=1&offset=1', **self.headers).json()
        self.assertEqual(len(multi['data']), 1)
        self.assertEqual(multi['meta'], {'limit': 1, 'offset': 1, 'total': 2})
        self.assertEqual(self.client.get(f'{self.url}?status=bogus', **self.headers).status_code, 400)
        self.assertEqual(self.client.get(f'{self.url}?limit=abc', **self.headers).status_code, 400)

    def test_detail_hides_internal_events(self):
        row = StudentApplication.objects.get(pk=self._create(submit=True).json()['data']['id'])
        operator = User.objects.create_user('op-detail', password='x')
        service.staff_review(row, actor=operator, priority='high', internal_note='Yalnız daxili')
        data = self.client.get(f'{self.url}{row.pk}/', **self.headers).json()['data']
        self.assertEqual([event['status'] for event in data['timeline']], ['submitted'])
        self.assertNotIn('Yalnız daxili', str(data))
        self.assertNotIn('priority', data)
        self.assertNotIn('internal_note', data)

    # ── PATCH + transitions ──

    def test_patch_allowed_only_in_draft_and_needs_info(self):
        app_id = self._create().json()['data']['id']
        detail = f'{self.url}{app_id}/'
        patched = self.client.patch(detail, {'title': 'Yeni başlıq', 'team_id': None}, content_type='application/json', **self.headers)
        self.assertEqual(patched.status_code, 200, patched.content)
        self.assertEqual(patched.json()['data']['title'], 'Yeni başlıq')
        self.assertEqual(self.client.post(f'{detail}submit/', **self.headers).status_code, 200)
        blocked = self.client.patch(detail, {'title': 'Gec'}, content_type='application/json', **self.headers)
        self.assertEqual(blocked.status_code, 409)
        self.assertEqual(blocked.json()['error']['code'], 'not_editable')

        row = StudentApplication.objects.get(pk=app_id)
        operator = User.objects.create_user('op-needs', password='x')
        service.staff_review(row, actor=operator, status='needs_info', response_note='Büdcə planını əlavə edin.')
        data = self.client.get(detail, **self.headers).json()['data']
        self.assertEqual(data['status'], 'needs_info')
        self.assertEqual(data['response_note'], 'Büdcə planını əlavə edin.')
        self.assertTrue(data['can_edit'] and data['can_submit'])
        again = self.client.patch(detail, {'description': 'Büdcə əlavə olundu'}, content_type='application/json', **self.headers)
        self.assertEqual(again.status_code, 200, again.content)
        resubmitted = self.client.post(f'{detail}submit/', **self.headers)
        self.assertEqual(resubmitted.status_code, 200)
        self.assertEqual(resubmitted.json()['data']['status'], 'submitted')
        self.assertEqual(
            [event['status'] for event in resubmitted.json()['data']['timeline']],
            ['draft', 'submitted', 'needs_info', 'submitted'],
        )

    def test_submit_and_withdraw_transitions(self):
        app_id = self._create(description='').json()['data']['id']
        detail = f'{self.url}{app_id}/'
        incomplete = self.client.post(f'{detail}submit/', **self.headers)
        self.assertEqual(incomplete.status_code, 400)
        self.assertEqual(incomplete.json()['error']['code'], 'application_incomplete')
        self.client.patch(detail, {'description': 'Tam təsvir'}, content_type='application/json', **self.headers)
        submitted = self.client.post(f'{detail}submit/', **self.headers)
        self.assertEqual(submitted.status_code, 200)
        self.assertEqual(submitted.json()['data']['status'], 'submitted')
        self.assertEqual(self.client.post(f'{detail}submit/', **self.headers).status_code, 409)
        withdrawn = self.client.post(f'{detail}withdraw/', {'note': 'Fikrimi dəyişdim'}, content_type='application/json', **self.headers)
        self.assertEqual(withdrawn.status_code, 200)
        data = withdrawn.json()['data']
        self.assertEqual(data['status'], 'withdrawn')
        self.assertIsNotNone(data['closed_at'])
        self.assertFalse(data['can_edit'] or data['can_submit'] or data['can_withdraw'])
        self.assertEqual(data['timeline'][-1]['note'], 'Fikrimi dəyişdim')
        again = self.client.post(f'{detail}withdraw/', **self.headers)
        self.assertEqual(again.status_code, 409)
        self.assertEqual(again.json()['error']['code'], 'invalid_transition')
        self.assertEqual(Notification.objects.filter(recipient=self.student.user, notification_type='student_application').count(), 2)
        self.assertTrue(AuditLog.objects.filter(action='student_application.withdraw').exists())

    def test_withdraw_not_allowed_after_decision(self):
        row = StudentApplication.objects.get(pk=self._create(submit=True).json()['data']['id'])
        operator = User.objects.create_user('op-decide', password='x')
        service.staff_review(row, actor=operator, status='approved')
        response = self.client.post(f'{self.url}{row.pk}/withdraw/', **self.headers)
        self.assertEqual(response.status_code, 409)

    # ── attachments ──

    def test_attachment_validation(self):
        cases = [
            (SimpleUploadedFile('virus.exe', b'MZ' + b'\x00' * 20), 'dəstəklənmir'),
            (SimpleUploadedFile('fake.pdf', PNG_BYTES), 'uyğun deyil'),
            (SimpleUploadedFile('fake.docx', PDF_BYTES), 'uyğun deyil'),
            (SimpleUploadedFile('big.pdf', PDF_BYTES + b'0' * (15 * 1024 * 1024)), '15 MB'),
        ]
        for upload, message in cases:
            with self.subTest(name=upload.name):
                response = self.client.post(
                    self.url, {'category': 'other', 'title': 'Fayl', 'attachment': upload}, **self.headers,
                )
                self.assertEqual(response.status_code, 400, response.content)
                self.assertEqual(response.json()['error']['code'], 'invalid_upload')
                self.assertIn(message, response.json()['error']['fields']['attachment'][0])
        self.assertFalse(StudentApplication.objects.exists())
        for name, content in [('plan.pdf', PDF_BYTES), ('photo.PNG', PNG_BYTES), ('deck.pptx', b'PK\x03\x04rest'),
                              ('old.doc', b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1rest'), ('img.jpg', b'\xff\xd8\xff\xe0rest')]:
            with self.subTest(valid=name):
                self.assertIsNone(service.validate_attachment(SimpleUploadedFile(name, content)))

    def test_multipart_create_and_owner_only_download(self):
        response = self.client.post(
            self.url,
            {'category': 'funding', 'title': 'Qrant', 'description': 'x', 'submit': 'true',
             'attachment': SimpleUploadedFile('Biznes plan.pdf', PDF_BYTES, content_type='application/pdf')},
            **self.headers,
        )
        self.assertEqual(response.status_code, 201, response.content)
        data = response.json()['data']
        self.assertEqual(data['status'], 'submitted')
        self.assertEqual(data['attachment_name'], 'Biznes_plan.pdf')
        row = StudentApplication.objects.get(pk=data['id'])
        self.assertNotIn('Biznes', row.attachment.name)
        download = self.client.get(f'{self.url}{row.pk}/attachment/', **self.headers)
        self.assertEqual(download.status_code, 200)
        self.assertEqual(b''.join(download.streaming_content), PDF_BYTES)
        self.assertIn('attachment;', download['Content-Disposition'])
        self.assertEqual(self.client.get(f'{self.url}{row.pk}/attachment/', **self.other_headers).status_code, 404)
        self.assertEqual(self.client.get(f'{self.url}{row.pk}/attachment/').status_code, 401)

    def test_patch_replaces_and_removes_attachment(self):
        from django.test.client import MULTIPART_CONTENT, encode_multipart, BOUNDARY
        app_id = self._create().json()['data']['id']
        detail = f'{self.url}{app_id}/'
        body = encode_multipart(BOUNDARY, {'attachment': SimpleUploadedFile('v1.pdf', PDF_BYTES)})
        first = self.client.patch(detail, body, content_type=MULTIPART_CONTENT, **self.headers)
        self.assertEqual(first.status_code, 200, first.content)
        self.assertEqual(first.json()['data']['attachment_name'], 'v1.pdf')
        storage = StudentApplication._meta.get_field('attachment').storage
        old_name = StudentApplication.objects.get(pk=app_id).attachment.name
        body = encode_multipart(BOUNDARY, {'attachment': SimpleUploadedFile('v2.png', PNG_BYTES)})
        second = self.client.patch(detail, body, content_type=MULTIPART_CONTENT, **self.headers)
        self.assertEqual(second.json()['data']['attachment_name'], 'v2.png')
        self.assertFalse(storage.exists(old_name))
        removed = self.client.patch(detail, {'remove_attachment': True}, content_type='application/json', **self.headers)
        self.assertEqual(removed.json()['data']['attachment_name'], '')
        self.assertEqual(self.client.get(f'{detail}attachment/', **self.headers).status_code, 404)


@override_settings(API_RATE_LIMIT_PER_MINUTE=0, API_RATE_LIMIT_ADMIN_PER_MINUTE=0)
class StudentApplicationServiceTests(TestCase):
    def setUp(self):
        self.student = make_student('servis')
        self.operator = User.objects.create_user('op-service', password='x', first_name='Orxan', last_name='Operator')
        self.row = StudentApplication.objects.create(
            student=self.student, title='T', description='D', category='mentorship',
            status=StudentApplication.Status.SUBMITTED, submitted_at=timezone.now(),
        )

    def test_staff_transition_map_is_enforced(self):
        with self.assertRaises(service.ApplicationTransitionError):
            service.staff_review(self.row, actor=self.operator, status='completed')
        with self.assertRaises(service.ApplicationTransitionError):
            service.staff_review(self.row, actor=self.operator, status='draft')
        self.row.refresh_from_db()
        self.assertEqual(self.row.status, 'submitted')
        service.staff_review(self.row, actor=self.operator, status='approved')
        service.staff_review(self.row, actor=self.operator, status='completed')
        self.row.refresh_from_db()
        self.assertEqual(self.row.status, 'completed')
        self.assertIsNotNone(self.row.closed_at)
        self.assertIsNotNone(self.row.reviewed_at)
        with self.assertRaises(service.ApplicationTransitionError):
            service.staff_review(self.row, actor=self.operator, status='in_review')

    def test_every_status_change_notifies_student(self):
        service.staff_review(self.row, actor=self.operator, status='in_review')
        service.staff_review(self.row, actor=self.operator, status='rejected', response_note='Uyğun deyil')
        service.staff_review(self.row, actor=self.operator, status='in_review')
        notes = list(Notification.objects.filter(recipient=self.student.user).order_by('id'))
        self.assertEqual(len(notes), 3)
        # each notice names its status and reference, so the list is scannable
        self.assertNotEqual(notes[0].title, notes[1].title)
        self.assertEqual(notes[0].title, notes[2].title)  # same status, same title
        self.assertTrue(all(note.title.endswith(self.row.reference) for note in notes))
        self.assertIn('baxılır', notes[0].message)
        self.assertIn('rədd edildi', notes[1].message)
        self.assertIn('Uyğun deyil', notes[1].message)
        self.row.refresh_from_db()
        self.assertIsNone(self.row.closed_at)
        self.assertEqual(AuditLog.objects.filter(action='student_application.review').count(), 3)

    def test_note_only_change_creates_visible_event_and_notification(self):
        changed = service.staff_review(self.row, actor=self.operator, response_note='Sabah zəng edəcəyik.')
        self.assertEqual(changed, ['response_note'])
        event = StudentApplicationEvent.objects.get(application=self.row)
        self.assertTrue(event.visible_to_student)
        self.assertEqual(event.note, 'Sabah zəng edəcəyik.')
        self.assertEqual(Notification.objects.filter(recipient=self.student.user).count(), 1)
        self.assertEqual(service.staff_review(self.row, actor=self.operator, response_note='Sabah zəng edəcəyik.'), [])

    def test_internal_changes_are_hidden_and_do_not_notify(self):
        service.staff_review(self.row, actor=self.operator, priority='high', assigned_to=self.operator, internal_note='Daxili')
        event = StudentApplicationEvent.objects.get(application=self.row)
        self.assertFalse(event.visible_to_student)
        self.assertIn('Orxan Operator', event.note)
        self.assertFalse(Notification.objects.exists())


@override_settings(API_RATE_LIMIT_PER_MINUTE=0)
class ApplicationsInboxTests(PrivateStorageMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.operator = User.objects.create_user('operator-inbox', password='x', first_name='Ora', last_name='Operator')
        self.operator.groups.add(Group.objects.get_or_create(name=ROLE_OPERATOR)[0])
        self.legacy_student = User.objects.create_user('legacy-student', password='x')
        self.legacy_student.groups.add(Group.objects.get_or_create(name=ROLE_STUDENT)[0])
        self.student = make_student('inbox', faculty='Energetika', group_number='QR-77', phone='+994551234567')
        self.submitted = StudentApplication.objects.create(
            student=self.student, title='Patent ərizəsi', description='Ətraflı', category='ip_patent',
            status='submitted', submitted_at=timezone.now(), contact_email='contact@example.com',
            contact_phone='+994551234567',
            attachment=SimpleUploadedFile('sened.pdf', PDF_BYTES), attachment_name='sened.pdf',
        )
        self.approved = StudentApplication.objects.create(
            student=self.student, title='Mentor tələbi', description='x', category='mentorship', status='approved',
        )
        self.draft = StudentApplication.objects.create(
            student=self.student, title='Gizli qaralama', description='x', category='other',
        )

    def test_section_defaults(self):
        self.assertTrue(DEFAULT_ROLE_PERMISSIONS[ROLE_OPERATOR]['web.applications'])
        self.assertFalse(DEFAULT_ROLE_PERMISSIONS[ROLE_STUDENT]['web.applications'])
        self.assertTrue(DEFAULT_ROLE_PERMISSIONS[ROLE_OPERATOR]['web.announcements_admin'])
        self.assertFalse(DEFAULT_ROLE_PERMISSIONS[ROLE_STUDENT]['web.announcements_admin'])

    def test_operator_sees_inbox_without_drafts_and_nav_badge(self):
        self.client.force_login(self.operator)
        response = self.client.get('/applications/')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.submitted.reference)
        self.assertContains(response, self.approved.reference)
        self.assertNotContains(response, 'Gizli qaralama')
        self.assertContains(response, 'href="/applications/"')
        self.assertEqual(response.context['applications_pending_count'], 1)
        self.assertContains(response, 'title="Gözləyən müraciətlər">1</span>', html=False)

    def test_inbox_filters_and_status_counts(self):
        self.client.force_login(self.operator)
        by_status = self.client.get('/applications/?status=approved')
        self.assertContains(by_status, self.approved.reference)
        self.assertNotContains(by_status, self.submitted.reference)
        counts = {row['value']: row['count'] for row in by_status.context['status_counts']}
        self.assertEqual(counts['submitted'], 1)
        self.assertEqual(counts['approved'], 1)
        by_category = self.client.get('/applications/?category=mentorship')
        self.assertContains(by_category, self.approved.reference)
        self.assertNotContains(by_category, self.submitted.reference)
        by_email = self.client.get('/applications/?q=contact@example.com')
        self.assertContains(by_email, self.submitted.reference)
        self.assertNotContains(by_email, self.approved.reference)
        by_ref = self.client.get(f'/applications/?q={self.approved.reference}')
        self.assertEqual([row['id'] for row in by_ref.context['rows']], [self.approved.id])

    def test_every_application_kind_has_a_tab(self):
        program = IncubationProgram.objects.create(name='Proqram A', status='active')
        ProgramApplication.objects.create(program=program, student=self.student, status='pending')
        RegistrationRequest.objects.create(
            first_name='Rəna', last_name='Qeydiyyat', email='rena@example.com', student_card_number='R-1', phone='+994501234567',
        )
        ProductRequest.objects.create(requested_by=self.student.user, status='pending')
        TeamRequest.objects.create(name='Yeni Komanda', requested_by=self.student.user)
        self.client.force_login(self.operator)
        expectations = {
            'program': ('Proqram A', f'/programs/{program.id}/'),
            'registration': ('rena@example.com', '/ideas/'),
            'product': ('Məhsul sorğusu', '/teams/'),
            'team': ('Yeni Komanda', '/teams/'),
        }
        for tab, (text, link) in expectations.items():
            with self.subTest(tab=tab):
                response = self.client.get(f'/applications/?tab={tab}')
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, text)
                self.assertContains(response, f'href="{link}"')
                self.assertEqual(self.client.get(f'/applications/?tab={tab}&status=pending&q=zzz-none').status_code, 200)
        response = self.client.get('/applications/')
        self.assertEqual(response.context['pending'], {'electronic': 1, 'reservation': 0, 'program': 1, 'registration': 1, 'product': 1, 'team': 1})

    def test_access_control(self):
        paths = [
            '/applications/', f'/applications/{self.submitted.pk}/', '/applications/export/csv/',
            f'/applications/{self.submitted.pk}/attachment/',
        ]
        for path in paths:
            with self.subTest(anonymous=path):
                self.client.logout()
                response = self.client.get(path)
                self.assertEqual(response.status_code, 302)
            with self.subTest(legacy_student=path):
                self.client.force_login(self.legacy_student)
                self.assertEqual(self.client.get(path).status_code, 403)
            with self.subTest(portal_student=path):
                self.client.force_login(self.student.user)
                self.assertEqual(self.client.get(path).status_code, 403)
            with self.subTest(operator=path):
                self.client.force_login(self.operator)
                self.assertEqual(self.client.get(path).status_code, 200)
        for user in (self.legacy_student, self.student.user):
            self.client.force_login(user)
            response = self.client.post(f'/applications/{self.submitted.pk}/review/', {'status': 'approved'})
            self.assertEqual(response.status_code, 403)
        self.submitted.refresh_from_db()
        self.assertEqual(self.submitted.status, 'submitted')

    def test_detail_shows_contact_info_and_hides_drafts(self):
        self.client.force_login(self.operator)
        self.assertEqual(self.client.get(f'/applications/{self.draft.pk}/').status_code, 404)
        response = self.client.get(f'/applications/{self.submitted.pk}/')
        self.assertEqual(response.status_code, 200)
        for text in ('contact@example.com', '+994551234567', 'Energetika', 'QR-77', 'sened.pdf', 'Patent ərizəsi'):
            self.assertContains(response, text)
        options = [value for value, _ in response.context['status_options']]
        self.assertEqual(options, ['submitted', 'in_review', 'needs_info', 'approved', 'rejected'])

    def test_review_post_updates_application(self):
        self.client.force_login(self.operator)
        response = self.client.post(f'/applications/{self.submitted.pk}/review/', {
            'status': 'in_review',
            'response_note': 'Müraciətinizə baxırıq.',
            'priority': 'high',
            'assigned_to': str(self.operator.pk),
            'internal_note': 'Hüquq şöbəsinə yönləndir.',
        })
        self.assertRedirects(response, f'/applications/{self.submitted.pk}/?status=updated', fetch_redirect_response=False)
        self.submitted.refresh_from_db()
        self.assertEqual(self.submitted.status, 'in_review')
        self.assertEqual(self.submitted.priority, 'high')
        self.assertEqual(self.submitted.assigned_to, self.operator)
        self.assertEqual(self.submitted.response_note, 'Müraciətinizə baxırıq.')
        self.assertEqual(self.submitted.internal_note, 'Hüquq şöbəsinə yönləndir.')
        self.assertIsNotNone(self.submitted.reviewed_at)
        events = list(self.submitted.events.order_by('id'))
        self.assertEqual([(e.status_to, e.visible_to_student) for e in events], [('in_review', True), ('in_review', False)])
        self.assertEqual(events[0].note, 'Müraciətinizə baxırıq.')
        self.assertEqual(events[0].actor, self.operator)
        notification = Notification.objects.get(recipient=self.student.user)
        self.assertIn('Müraciətinizə baxırıq.', notification.message)
        log = AuditLog.objects.get(action='student_application.review')
        self.assertEqual(log.created_by, self.operator)
        self.assertEqual(log.changes['changes']['status'], {'from': 'submitted', 'to': 'in_review'})
        page = self.client.get(f'/applications/{self.submitted.pk}/?status=updated')
        self.assertContains(page, 'Müraciət yeniləndi.')
        self.assertContains(page, 'Hüquq şöbəsinə yönləndir.')

    def test_review_rejects_invalid_transition_and_unknown_assignee(self):
        self.client.force_login(self.operator)
        response = self.client.post(f'/applications/{self.submitted.pk}/review/', {'status': 'completed'})
        self.assertEqual(response.status_code, 302)
        self.assertIn('status=invalid_transition', response['Location'])
        response = self.client.post(f'/applications/{self.submitted.pk}/review/', {'assigned_to': str(self.legacy_student.pk)})
        self.assertIn('status=invalid_assignee', response['Location'])
        self.submitted.refresh_from_db()
        self.assertEqual(self.submitted.status, 'submitted')
        self.assertIsNone(self.submitted.assigned_to)
        self.assertEqual(self.client.get(f'/applications/{self.submitted.pk}/review/').status_code, 405)

    def test_operator_attachment_download(self):
        self.client.force_login(self.operator)
        response = self.client.get(f'/applications/{self.submitted.pk}/attachment/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(b''.join(response.streaming_content), PDF_BYTES)
        self.assertIn('sened.pdf', response['Content-Disposition'])
        self.assertEqual(self.client.get(f'/applications/{self.approved.pk}/attachment/').status_code, 404)

    def test_csv_export_respects_filters(self):
        self.client.force_login(self.operator)
        response = self.client.get('/applications/export/csv/?status=submitted')
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response['Content-Type'].startswith('text/csv'))
        content = response.content
        self.assertTrue(content.startswith(b'\xef\xbb\xbf'))
        text = content.decode('utf-8-sig')
        self.assertIn('Referans,Kateqoriya,Başlıq', text)
        self.assertIn(self.submitted.reference, text)
        self.assertIn('+994551234567', text)
        self.assertNotIn(self.approved.reference, text)
        self.assertNotIn('Gizli qaralama', text)
        self.assertRegex(response['Content-Disposition'], r'attachment; filename="muracietler-\d{8}\.csv"')


@override_settings(
    EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
    FRONTEND_PUBLIC_URL='https://hub.example.test',
    DEFAULT_FROM_EMAIL='hub@example.test',
)
class StudentApplicationEmailTests(TestCase):
    def setUp(self):
        self.student = make_student('poct')
        self.student.user.email = 'poct.student@example.test'
        self.student.user.save(update_fields=['email'])
        self.operator = User.objects.create_user('op-mail', password='x')
        self.row = StudentApplication.objects.create(
            student=self.student, title='T', description='D', category='mentorship',
            status=StudentApplication.Status.SUBMITTED, submitted_at=timezone.now(),
        )

    def test_status_change_emails_student_after_commit(self):
        from django.core import mail

        with self.captureOnCommitCallbacks(execute=True) as callbacks:
            service.staff_review(self.row, actor=self.operator, status='in_review')
            service.staff_review(self.row, actor=self.operator, status='needs_info', response_note='Büdcə planı lazımdır.')
            self.assertEqual(len(mail.outbox), 0)  # nothing leaves before commit
        self.assertEqual(len(callbacks), 2)
        self.assertEqual(len(mail.outbox), 2)
        message = mail.outbox[1]
        self.assertEqual(message.to, ['poct.student@example.test'])
        self.assertEqual(message.from_email, 'hub@example.test')
        self.assertIn(self.row.reference, message.subject)
        self.assertIn('Büdcə planı lazımdır.', message.body)
        self.assertIn(f'https://hub.example.test/portal/applications/{self.row.pk}', message.body)

    def test_internal_only_change_sends_no_email(self):
        from django.core import mail

        with self.captureOnCommitCallbacks(execute=True):
            service.staff_review(self.row, actor=self.operator, priority='high', internal_note='Daxili')
        self.assertEqual(mail.outbox, [])

    def test_missing_address_or_switch_off_sends_nothing(self):
        from django.core import mail

        self.student.user.email = ''
        self.student.user.save(update_fields=['email'])
        with self.captureOnCommitCallbacks(execute=True):
            service.staff_review(self.row, actor=self.operator, status='in_review')
        self.assertEqual(mail.outbox, [])
        self.assertEqual(Notification.objects.filter(recipient=self.student.user).count(), 1)

        self.student.user.email = 'poct.student@example.test'
        self.student.user.save(update_fields=['email'])
        with override_settings(STUDENT_APPLICATION_EMAILS=False), self.captureOnCommitCallbacks(execute=True):
            service.staff_review(self.row, actor=self.operator, status='approved')
        self.assertEqual(mail.outbox, [])

    def test_mail_failure_does_not_break_review(self):
        with mock.patch('warehouse.student_applications.send_mail', side_effect=OSError('smtp down')):
            # callbacks run when the capture block exits, so the log assertion wraps it
            with self.assertLogs('warehouse.student_applications', 'WARNING'), self.captureOnCommitCallbacks(execute=True):
                service.staff_review(self.row, actor=self.operator, status='in_review')
        self.row.refresh_from_db()
        self.assertEqual(self.row.status, StudentApplication.Status.IN_REVIEW)
