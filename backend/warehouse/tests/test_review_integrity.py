"""Regression tests for the overnight code review of the e-application flow.

1. a stale operator page cannot undo a student's resubmission;
2. the operator review re-checks the transition on the locked row;
3. a student's edit writes only the student's own columns;
4. a draft the student discarded (withdrew) stays private to the student;
5. a registration note typed while it stays pending is kept.
"""
from unittest import mock

from django.contrib.auth.models import Group, User
from django.test import TestCase, override_settings
from django.utils import timezone

from warehouse import api_v2
from warehouse import registrations as registration_service
from warehouse import student_applications as service
from warehouse.models import Notification, RegistrationRequest, StudentApplication
from warehouse.permissions import ROLE_OPERATOR

from .test_student_applications import PrivateStorageMixin, bearer, make_student


def _operator(username='op-integrity'):
    user = User.objects.create_user(username, password='x', first_name='Ora', last_name='Operator')
    user.groups.add(Group.objects.get_or_create(name=ROLE_OPERATOR)[0])
    return user


class StaleReviewPageTests(PrivateStorageMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.operator = _operator()
        self.student = make_student('stale')
        self.row = StudentApplication.objects.create(
            student=self.student, title='Prototip', description='x', category='prototype_lab',
            status=StudentApplication.Status.SUBMITTED, submitted_at=timezone.now(),
        )
        service.staff_review(self.row, actor=self.operator, status='needs_info', response_note='Sxem əlavə edin.')
        self.client.force_login(self.operator)

    def test_saving_a_page_rendered_before_the_resubmission_is_refused(self):
        page = self.client.get(f'/applications/{self.row.pk}/')
        version = page.context['review_version']
        # the student answers and resubmits while the operator's page is open
        service.student_submit(StudentApplication.objects.get(pk=self.row.pk), actor=self.student.user)
        notices_before = Notification.objects.filter(recipient=self.student.user).count()

        response = self.client.post(f'/applications/{self.row.pk}/review/', {
            'version': version, 'status': 'needs_info', 'response_note': 'Sxem əlavə edin.', 'priority': 'high',
        })

        self.assertRedirects(response, f'/applications/{self.row.pk}/?status=conflict', fetch_redirect_response=False)
        self.row.refresh_from_db()
        self.assertEqual(self.row.status, StudentApplication.Status.SUBMITTED)
        self.assertEqual(self.row.priority, StudentApplication.Priority.NORMAL)
        self.assertEqual(Notification.objects.filter(recipient=self.student.user).count(), notices_before)

    def test_a_current_page_saves(self):
        page = self.client.get(f'/applications/{self.row.pk}/')
        response = self.client.post(f'/applications/{self.row.pk}/review/', {
            'version': page.context['review_version'], 'status': 'needs_info', 'priority': 'high',
            'response_note': 'Sxem əlavə edin.',
        })
        self.assertRedirects(response, f'/applications/{self.row.pk}/?status=updated', fetch_redirect_response=False)
        self.row.refresh_from_db()
        self.assertEqual(self.row.priority, StudentApplication.Priority.HIGH)

    def test_review_form_carries_the_version(self):
        page = self.client.get(f'/applications/{self.row.pk}/')
        self.assertContains(page, 'name="version"')


class LockedTransitionTests(TestCase):
    def setUp(self):
        self.operator = _operator('op-locked')
        self.student = make_student('locked')

    def test_review_from_a_stale_instance_checks_the_current_status(self):
        row = StudentApplication.objects.create(
            student=self.student, title='T', description='D', category='mentorship',
            status=StudentApplication.Status.SUBMITTED, submitted_at=timezone.now(),
        )
        stale = StudentApplication.objects.get(pk=row.pk)  # operator read: submitted
        service.student_withdraw(StudentApplication.objects.get(pk=row.pk), actor=self.student.user)

        with self.assertRaises(service.ApplicationTransitionError):
            service.staff_review(stale, actor=self.operator, status='approved')
        row.refresh_from_db()
        self.assertEqual(row.status, StudentApplication.Status.WITHDRAWN)
        self.assertIsNotNone(row.closed_at)

    def test_caller_instance_follows_the_saved_row(self):
        row = StudentApplication.objects.create(
            student=self.student, title='T', description='D', category='mentorship',
            status=StudentApplication.Status.SUBMITTED, submitted_at=timezone.now(),
        )
        service.staff_review(row, actor=self.operator, status='in_review', assigned_to=self.operator)
        self.assertEqual(row.status, StudentApplication.Status.IN_REVIEW)
        self.assertEqual(row.assigned_to, self.operator)
        self.assertEqual(service.review_version(row), service.review_version(StudentApplication.objects.get(pk=row.pk)))


@override_settings(API_RATE_LIMIT_PER_MINUTE=0, API_RATE_LIMIT_ADMIN_PER_MINUTE=0)
class StudentEditWritesOwnFieldsTests(PrivateStorageMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.operator = _operator('op-edit')
        self.student = make_student('editor')
        self.row = StudentApplication.objects.create(
            student=self.student, title='Köhnə', description='x', category='other',
            status=StudentApplication.Status.SUBMITTED, submitted_at=timezone.now(),
        )
        service.staff_review(self.row, actor=self.operator, status='needs_info', response_note='Büdcə?')

    def test_edit_does_not_write_back_office_columns(self):
        original = api_v2._apply_student_application_fields

        def office_decides_meanwhile(row, *args, **kwargs):
            # an office write that landed while the edit was being validated
            StudentApplication.objects.filter(pk=row.pk).update(
                response_note='Ofisin cavabı', internal_note='Daxili', priority='high',
            )
            return original(row, *args, **kwargs)

        with mock.patch.object(api_v2, '_apply_student_application_fields', side_effect=office_decides_meanwhile):
            response = self.client.patch(
                f'/api/v2/me/applications/{self.row.pk}/', {'title': 'Yeni başlıq'},
                content_type='application/json', **bearer(self.student.user),
            )
        self.assertEqual(response.status_code, 200, response.content)
        self.row.refresh_from_db()
        self.assertEqual(self.row.title, 'Yeni başlıq')
        self.assertEqual(self.row.response_note, 'Ofisin cavabı')
        self.assertEqual(self.row.internal_note, 'Daxili')
        self.assertEqual(self.row.priority, 'high')

    def test_edit_is_refused_once_the_locked_row_is_no_longer_editable(self):
        service.staff_review(self.row, actor=self.operator, status='approved')
        response = self.client.patch(
            f'/api/v2/me/applications/{self.row.pk}/', {'title': 'Gec'},
            content_type='application/json', **bearer(self.student.user),
        )
        self.assertEqual(response.status_code, 409)
        self.row.refresh_from_db()
        self.assertEqual(self.row.status, StudentApplication.Status.APPROVED)


class DiscardedDraftPrivacyTests(PrivateStorageMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.operator = _operator('op-draft')
        self.student = make_student('drafter')
        self.discarded = StudentApplication.objects.create(
            student=self.student, title='Atılmış qaralama', description='gizli', category='other',
        )
        service.student_withdraw(self.discarded, actor=self.student.user)
        self.withdrawn_after_submit = StudentApplication.objects.create(
            student=self.student, title='Göndərilib geri çəkilən', description='x', category='other',
            status=StudentApplication.Status.SUBMITTED, submitted_at=timezone.now(),
        )
        service.student_withdraw(self.withdrawn_after_submit, actor=self.student.user)
        self.client.force_login(self.operator)

    def test_discarded_draft_is_not_in_the_inbox_or_detail(self):
        inbox = self.client.get('/applications/?tab=electronic')
        self.assertNotContains(inbox, 'Atılmış qaralama')
        self.assertContains(inbox, 'Göndərilib geri çəkilən')
        self.assertEqual(self.client.get(f'/applications/{self.discarded.pk}/').status_code, 404)
        self.assertEqual(self.client.get(f'/applications/{self.discarded.pk}/attachment/').status_code, 404)
        self.assertEqual(self.client.get(f'/applications/{self.withdrawn_after_submit.pk}/').status_code, 200)

    def test_discarded_draft_is_not_in_the_csv_export(self):
        export = self.client.get('/applications/export/csv/')
        body = b''.join(export.streaming_content) if export.streaming else export.content
        self.assertNotIn('Atılmış qaralama'.encode(), body)


class PendingRegistrationNoteTests(TestCase):
    def test_note_on_a_pending_registration_is_kept_without_a_notice(self):
        rr = RegistrationRequest.objects.create(
            first_name='Aysel', last_name='Məmmədova', email='aysel.note@example.com',
            student_card_number='NOTE-1',
        )
        changed = registration_service.review_registration(
            rr, status=RegistrationRequest.Status.PENDING, actor=None, note='Tələbə bileti şəkli lazımdır',
        )
        self.assertTrue(changed)
        rr.refresh_from_db()
        self.assertEqual(rr.review_note, 'Tələbə bileti şəkli lazımdır')
        self.assertEqual(rr.status, RegistrationRequest.Status.PENDING)
