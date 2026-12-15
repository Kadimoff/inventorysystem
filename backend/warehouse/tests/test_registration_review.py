"""Registration review: one service (``warehouse.registrations``) behind every screen.

Covers the owner's report ("I couldn't approve the registration in admin"):
inline inbox buttons, the student profile endpoint, the ``/ideas/`` actions,
the student edit form and Django admin all approve through the same path, the
linked ``Student.account_status`` follows, and a mail outage never blocks it.
"""

import smtplib
from unittest import mock

from django.contrib.auth.models import Group, User
from django.core import mail
from django.test import TestCase, override_settings

from warehouse import registrations as service
from warehouse.models import AuditLog, Notification, RegistrationRequest, Student
from warehouse.permissions import ROLE_ADMIN, ROLE_OPERATOR, ROLE_STUDENT


PASSWORD = 'Portal-Strong-934!'


def make_registration(username, *, card=None, with_request=True):
    """A portal sign-up as ``api_v2.register_complete`` leaves it: pending student + pending RR."""
    user = User.objects.create_user(username=username, email=f'{username}@example.test', password=PASSWORD)
    user.groups.add(Group.objects.get_or_create(name=ROLE_STUDENT)[0])
    card = card or f'ST-{username}'
    student = Student.objects.create(
        user=user, full_name=f'{username.title()} Tələbə', student_card_number=card,
        email=user.email, account_status=Student.AccountStatus.PENDING,
    )
    rr = None
    if with_request:
        rr = RegistrationRequest.objects.create(
            first_name=username.title(), last_name='Tələbə', email=user.email, student_card_number=card,
            status=RegistrationRequest.Status.PENDING, note='Portal API v2 qeydiyyatı',
            created_user=user, student=student,
        )
    return student, rr


def staff_user(username, role):
    user = User.objects.create_user(username, password='x')
    user.groups.add(Group.objects.get_or_create(name=role)[0])
    return user


@override_settings(
    EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
    FRONTEND_PUBLIC_URL='https://hub.example.test',
    DEFAULT_FROM_EMAIL='hub@example.test',
    API_RATE_LIMIT_PER_MINUTE=0,
    API_RATE_LIMIT_ADMIN_PER_MINUTE=0,
)
class RegistrationReviewBase(TestCase):
    def setUp(self):
        self.root = User.objects.create_superuser('root', 'root@example.test', 'x')
        self.student, self.rr = make_registration('aysel')

    def _login_api(self, identifier):
        return self.client.post(
            '/api/v2/auth/login/', {'identifier': identifier, 'password': PASSWORD}, content_type='application/json',
        )

    def _dashboard_status(self):
        login = self._login_api(self.student.user.email)
        self.assertEqual(login.status_code, 200, login.content)
        token = login.json()['data']['access_token']
        return self.client.get('/api/v2/dashboard/', HTTP_AUTHORIZATION=f'Bearer {token}')

    def _notices(self, user=None):
        return Notification.objects.filter(recipient=user or self.student.user, notification_type='registration_status')


class InboxRegistrationReviewTests(RegistrationReviewBase):
    def _review(self, decision, *, note='', return_query='', user=None, rr=None):
        self.client.force_login(user or self.root)
        rr = rr or self.rr
        return self.client.post(
            f'/applications/registration/{rr.pk}/review/',
            {'decision': decision, 'review_note': note, 'return_query': return_query},
        )

    def test_inbox_renders_review_buttons_for_pending_rows_only(self):
        _, approved_rr = make_registration('murad')
        approved_rr.status = RegistrationRequest.Status.APPROVED
        approved_rr.save(update_fields=['status'])
        self.client.force_login(self.root)
        response = self.client.get('/applications/?tab=registration')
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context['can_review'])
        self.assertContains(response, f'action="/applications/registration/{self.rr.pk}/review/"')
        self.assertNotContains(response, f'action="/applications/registration/{approved_rr.pk}/review/"')
        self.assertContains(response, 'name="csrfmiddlewaretoken"')
        self.assertContains(response, 'name="decision" value="approve"', count=1)
        self.assertContains(response, 'name="decision" value="reject"', count=1)
        self.assertContains(response, f'<label class="ap-sr" for="ap-review-note-{self.rr.pk}">', html=False)
        # The existing review-screen link stays in place.
        self.assertContains(response, 'href="/ideas/"')

    def test_approve_from_inbox_opens_the_portal(self):
        before = self._dashboard_status()
        self.assertEqual(before.status_code, 403)
        self.assertEqual(before.json()['error']['code'], 'account_not_approved')

        with self.captureOnCommitCallbacks(execute=True) as callbacks:
            response = self._review('approve', return_query='tab=team&status=pending&q=ays&page=2&next=https://evil.example')
            self.assertEqual(mail.outbox, [])  # nothing leaves before commit
        self.assertEqual(len(callbacks), 1)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            response.url, '/applications/?tab=registration&status=pending&q=ays&page=2&reviewed=approved',
        )

        self.rr.refresh_from_db()
        self.student.refresh_from_db()
        self.assertEqual(self.rr.status, RegistrationRequest.Status.APPROVED)
        self.assertEqual(self.rr.reviewed_by, self.root)
        self.assertIsNotNone(self.rr.reviewed_at)
        self.assertEqual(self.student.account_status, Student.AccountStatus.APPROVED)

        notice = self._notices().get()
        self.assertEqual(notice.title, 'Hesabınız təsdiqləndi')
        self.assertEqual(notice.action_url, '/portal/dashboard')
        audit = AuditLog.objects.get(action='registration.request.review', object_id=str(self.rr.pk))
        self.assertEqual(audit.created_by, self.root)
        self.assertEqual(audit.changes['changes']['account_status'], {'from': 'pending', 'to': 'approved'})

        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.to, ['aysel@example.test'])
        self.assertIn('Hesabınız təsdiqləndi', message.subject)
        self.assertIn('https://hub.example.test/portal/dashboard', message.body)

        after = self._dashboard_status()
        self.assertEqual(after.status_code, 200, after.content)
        login = self._login_api(self.student.student_card_number)
        self.assertEqual(login.json()['data']['user']['account_status'], Student.AccountStatus.APPROVED)

        page = self.client.get(response.url)
        self.assertContains(page, 'Qeydiyyat təsdiqləndi.')

    def test_reject_with_note(self):
        response = self._review('reject', note='Tələbə bileti oxunmur')
        self.assertEqual(response.url, '/applications/?tab=registration&reviewed=rejected')
        self.rr.refresh_from_db()
        self.student.refresh_from_db()
        self.assertEqual(self.rr.status, RegistrationRequest.Status.REJECTED)
        self.assertEqual(self.rr.review_note, 'Tələbə bileti oxunmur')
        self.assertEqual(self.student.account_status, Student.AccountStatus.REJECTED)
        notice = self._notices().get()
        self.assertEqual(notice.action_url, '/portal/pending')
        self.assertIn('Tələbə bileti oxunmur', notice.message)
        self.assertEqual(self._dashboard_status().status_code, 403)

    def test_repeat_and_invalid_decisions_change_nothing(self):
        self._review('approve')
        again = self._review('approve')
        self.assertTrue(again.url.endswith('reviewed=nochange'))
        self.assertEqual(self._notices().count(), 1)
        self.assertEqual(AuditLog.objects.filter(action='registration.request.review').count(), 1)

        _, other = make_registration('nicat')
        bad = self._review('pending', rr=other)
        self.assertTrue(bad.url.endswith('reviewed=invalid'))
        other.refresh_from_db()
        self.assertEqual(other.status, RegistrationRequest.Status.PENDING)

    def test_only_admins_can_review(self):
        operator = staff_user('operator-rr', ROLE_OPERATOR)
        self.client.force_login(operator)
        inbox = self.client.get('/applications/?tab=registration')
        self.assertEqual(inbox.status_code, 200)  # operators see the inbox ...
        self.assertFalse(inbox.context['can_review'])
        self.assertNotContains(inbox, '/applications/registration/')  # ... without review buttons
        self.assertEqual(self._review('approve', user=operator).status_code, 403)

        self.assertEqual(self._review('approve', user=self.student.user).status_code, 403)

        self.client.logout()
        anonymous = self.client.post(f'/applications/registration/{self.rr.pk}/review/', {'decision': 'approve'})
        self.assertEqual(anonymous.status_code, 302)
        self.assertIn('/login/', anonymous.url)

        self.client.force_login(self.root)
        self.assertEqual(self.client.get(f'/applications/registration/{self.rr.pk}/review/').status_code, 405)

        self.rr.refresh_from_db()
        self.student.refresh_from_db()
        self.assertEqual(self.rr.status, RegistrationRequest.Status.PENDING)
        self.assertEqual(self.student.account_status, Student.AccountStatus.PENDING)

        admin = staff_user('admin-rr', ROLE_ADMIN)
        self.assertEqual(self._review('approve', user=admin).status_code, 302)
        self.student.refresh_from_db()
        self.assertEqual(self.student.account_status, Student.AccountStatus.APPROVED)

    def test_mail_failure_does_not_break_approval(self):
        failure = smtplib.SMTPServerDisconnected('Connection unexpectedly closed')
        with mock.patch('warehouse.registrations.send_mail', side_effect=failure) as send:
            with self.assertLogs('warehouse.registrations', 'WARNING') as logs, \
                    self.captureOnCommitCallbacks(execute=True):
                response = self._review('approve')
        self.assertEqual(send.call_count, 1)
        self.assertIn('registration review email failed', logs.output[0])
        self.assertEqual(response.status_code, 302)
        self.student.refresh_from_db()
        self.assertEqual(self.student.account_status, Student.AccountStatus.APPROVED)
        self.assertEqual(self._notices().count(), 1)


class IdeasRegistrationActionTests(RegistrationReviewBase):
    def setUp(self):
        super().setUp()
        self.second_student, self.second_rr = make_registration('murad')
        self.client.force_login(self.root)

    def _bulk(self, status, note=''):
        return self.client.post('/ideas/', {
            'action': 'bulk_registration_requests',
            'bulk_registration_action': 'status',
            'bulk_registration_status': status,
            'bulk_registration_review_note': note,
            'registration_request_ids': [str(self.rr.pk), str(self.second_rr.pk)],
        })

    def test_bulk_status_syncs_students_notifies_and_audits_each(self):
        response = self._bulk(RegistrationRequest.Status.APPROVED, note='Toplu təsdiq')
        self.assertIn('/ideas/?status=registration_request_bulk_updated', response.url)
        for student, rr in ((self.student, self.rr), (self.second_student, self.second_rr)):
            student.refresh_from_db()
            rr.refresh_from_db()
            self.assertEqual(rr.status, RegistrationRequest.Status.APPROVED)
            self.assertEqual(rr.review_note, 'Toplu təsdiq')
            self.assertEqual(student.account_status, Student.AccountStatus.APPROVED)
            self.assertEqual(self._notices(student.user).get().title, 'Hesabınız təsdiqləndi')
        self.assertEqual(AuditLog.objects.filter(action='registration.request.review').count(), 2)
        bulk_audit = AuditLog.objects.get(action='registration.request.bulk_status_update')
        self.assertEqual(bulk_audit.changes['changes']['updated_count'], 2)

        # Back to pending: review fields cleared, students locked out again.
        self._bulk(RegistrationRequest.Status.PENDING)
        self.rr.refresh_from_db()
        self.second_student.refresh_from_db()
        self.assertEqual(self.rr.status, RegistrationRequest.Status.PENDING)
        self.assertIsNone(self.rr.reviewed_by)
        self.assertEqual(self.rr.review_note, '')
        self.assertEqual(self.second_student.account_status, Student.AccountStatus.PENDING)

    def test_single_status_action_uses_the_service(self):
        response = self.client.post('/ideas/', {
            'action': 'update_registration_request_status',
            'registration_request_id': str(self.rr.pk),
            'registration_request_status': RegistrationRequest.Status.REJECTED,
            'registration_request_review_note': 'Sənəd çatışmır',
        })
        self.assertIn('/ideas/?status=registration_request_updated', response.url)
        self.student.refresh_from_db()
        self.assertEqual(self.student.account_status, Student.AccountStatus.REJECTED)
        self.assertIn('Sənəd çatışmır', self._notices().get().message)


class StudentAccountStatusTests(RegistrationReviewBase):
    def test_detail_shows_status_and_buttons_while_pending(self):
        self.client.force_login(self.root)
        page = self.client.get(f'/students/{self.student.pk}/')
        self.assertContains(page, 'Portal hesabı: Gözləyir')
        self.assertContains(page, f'action="/students/{self.student.pk}/account-status/"')
        self.assertContains(page, 'name="decision" value="approve"')
        self.assertContains(page, 'name="decision" value="reject"')

    def test_approve_from_profile_with_registration_request(self):
        self.client.force_login(self.root)
        response = self.client.post(f'/students/{self.student.pk}/account-status/', {'decision': 'approve'})
        self.assertEqual(response.url, f'/students/{self.student.pk}/?account=approved')
        self.student.refresh_from_db()
        self.rr.refresh_from_db()
        self.assertEqual(self.student.account_status, Student.AccountStatus.APPROVED)
        self.assertEqual(self.rr.status, RegistrationRequest.Status.APPROVED)
        self.assertEqual(self.rr.reviewed_by, self.root)
        self.assertEqual(self._notices().count(), 1)
        self.assertTrue(AuditLog.objects.filter(action='registration.request.review').exists())

        page = self.client.get(response.url)
        self.assertContains(page, 'Portal hesabı: Təsdiqlənib')
        self.assertContains(page, 'Hesab təsdiqləndi.')
        self.assertNotContains(page, '/account-status/')
        self.assertEqual(self._dashboard_status().status_code, 200)

    def test_approve_from_profile_without_registration_request(self):
        student, _ = make_registration('legacy', with_request=False)
        self.client.force_login(self.root)
        response = self.client.post(f'/students/{student.pk}/account-status/', {'decision': 'approve'})
        self.assertEqual(response.url, f'/students/{student.pk}/?account=approved')
        student.refresh_from_db()
        self.assertEqual(student.account_status, Student.AccountStatus.APPROVED)
        self.assertEqual(self._notices(student.user).get().action_url, '/portal/dashboard')
        audit = AuditLog.objects.get(action='student.account_status', object_id=str(student.pk))
        self.assertEqual(audit.changes['changes']['account_status'], {'from': 'pending', 'to': 'approved'})

    def test_two_pending_requests_get_one_notification(self):
        extra = RegistrationRequest.objects.create(
            first_name='Aysel', last_name='Tələbə', student_card_number='ST-aysel',
            created_user=self.student.user, student=self.student,
        )
        changed = service.set_student_account_status(
            self.student, status=Student.AccountStatus.REJECTED, actor=self.root, note='Dublikat',
        )
        self.assertTrue(changed)
        self.assertEqual(
            set(RegistrationRequest.objects.filter(pk__in=[self.rr.pk, extra.pk]).values_list('status', flat=True)),
            {RegistrationRequest.Status.REJECTED},
        )
        self.assertEqual(self._notices().count(), 1)

    def test_non_admins_cannot_change_account_status(self):
        operator = staff_user('operator-st', ROLE_OPERATOR)
        for user in (operator, self.student.user):
            with self.subTest(user=user.username):
                self.client.force_login(user)
                response = self.client.post(f'/students/{self.student.pk}/account-status/', {'decision': 'approve'})
                self.assertEqual(response.status_code, 403)
        self.student.refresh_from_db()
        self.assertEqual(self.student.account_status, Student.AccountStatus.PENDING)

    def test_edit_form_routes_status_change_through_service(self):
        self.client.force_login(self.root)
        form_page = self.client.get(f'/students/{self.student.pk}/edit/')
        self.assertContains(form_page, 'name="account_status"')
        self.assertContains(form_page, 'name="initial-account_status"')
        data = {
            'full_name': self.student.full_name, 'is_active': 'on',
            'account_status': 'approved', 'initial-account_status': 'pending',
        }
        response = self.client.post(f'/students/{self.student.pk}/edit/', data)
        self.assertEqual(response.status_code, 302, getattr(response, 'context', None) and response.context['form'].errors)
        self.student.refresh_from_db()
        self.rr.refresh_from_db()
        self.assertEqual(self.student.account_status, Student.AccountStatus.APPROVED)
        self.assertEqual(self.rr.status, RegistrationRequest.Status.APPROVED)
        self.assertEqual(self._notices().count(), 1)

    def test_stale_edit_form_does_not_undo_an_approval(self):
        self.client.force_login(self.root)
        # Form opened while pending; meanwhile the registration is approved in the inbox.
        service.review_registration(self.rr, status='approved', actor=self.root)
        data = {
            'full_name': 'Yeni Ad', 'is_active': 'on',
            'account_status': 'pending', 'initial-account_status': 'pending',
        }
        response = self.client.post(f'/students/{self.student.pk}/edit/', data)
        self.assertEqual(response.status_code, 302)
        self.student.refresh_from_db()
        self.assertEqual(self.student.full_name, 'Yeni Ad')
        self.assertEqual(self.student.account_status, Student.AccountStatus.APPROVED)


class DjangoAdminRegistrationTests(RegistrationReviewBase):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.root)

    def test_registration_admin_action_approves_and_syncs(self):
        response = self.client.post('/admin/warehouse/registrationrequest/', {
            'action': 'approve_selected', '_selected_action': [str(self.rr.pk)],
        })
        self.assertEqual(response.status_code, 302)
        self.rr.refresh_from_db()
        self.student.refresh_from_db()
        self.assertEqual(self.rr.status, RegistrationRequest.Status.APPROVED)
        self.assertEqual(self.rr.reviewed_by, self.root)
        self.assertEqual(self.student.account_status, Student.AccountStatus.APPROVED)
        self.assertEqual(self._notices().count(), 1)

    def test_student_admin_reject_action(self):
        response = self.client.post('/admin/warehouse/student/', {
            'action': 'reject_selected', '_selected_action': [str(self.student.pk)],
        })
        self.assertEqual(response.status_code, 302)
        self.student.refresh_from_db()
        self.rr.refresh_from_db()
        self.assertEqual(self.student.account_status, Student.AccountStatus.REJECTED)
        self.assertEqual(self.rr.status, RegistrationRequest.Status.REJECTED)

    def test_registration_change_form_status_edit_goes_through_service(self):
        url = f'/admin/warehouse/registrationrequest/{self.rr.pk}/change/'
        self.assertEqual(self.client.get(url).status_code, 200)
        data = {
            'first_name': self.rr.first_name, 'last_name': self.rr.last_name, 'father_name': '',
            'email': self.rr.email, 'student_card_number': self.rr.student_card_number, 'phone': '',
            'faculty': '', 'specialty': '', 'group_number': '', 'status': 'approved', 'note': self.rr.note,
            'review_note': 'Admin paneldən', 'created_user': str(self.student.user.pk), 'student': str(self.student.pk),
        }
        response = self.client.post(url, data)
        self.assertEqual(response.status_code, 302, response.content[:2000])
        self.rr.refresh_from_db()
        self.student.refresh_from_db()
        self.assertEqual(self.rr.status, RegistrationRequest.Status.APPROVED)
        self.assertEqual(self.rr.review_note, 'Admin paneldən')
        self.assertEqual(self.rr.reviewed_by, self.root)
        self.assertEqual(self.student.account_status, Student.AccountStatus.APPROVED)
        self.assertEqual(self._notices().count(), 1)
        self.assertTrue(AuditLog.objects.filter(action='registration.request.review').exists())
