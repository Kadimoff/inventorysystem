from io import StringIO

from django.contrib.auth.models import User
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings

from warehouse.models import (
    Idea,
    Notification,
    ProductRequest,
    RegistrationRequest,
    Student,
    StudentApplication,
    TeamRequest,
)


def student(username, email):
    user = User.objects.create_user(username, email=email, password='x')
    profile = Student.objects.create(
        user=user, full_name=username, student_card_number=f'ST-{username}', email=email,
        account_status=Student.AccountStatus.APPROVED,
    )
    return user, profile


@override_settings(DEBUG=True)
class PurgeE2EDataTests(TestCase):
    def setUp(self):
        self.qa_user, self.qa = student('qa-approved', 'qa.approved@example.com')
        self.real_user, self.real = student('gadim', 'owner@example.org')
        self.signup_user, self.signup = student('qa-reg', 'qa.reg.1797379164060@example.com')
        RegistrationRequest.objects.create(
            first_name='Yeni', last_name='Audit', email=self.signup_user.email,
            student_card_number='ST-qa-reg', created_user=self.signup_user, student=self.signup,
        )

        self.e2e_app = StudentApplication.objects.create(student=self.qa, title='E2E müraciət 1797377419652')
        self.seed_app = StudentApplication.objects.create(student=self.qa, title='QA patent müraciəti')
        self.real_app = StudentApplication.objects.create(student=self.real, title='E2E sözü ilə başlayan real müraciət')
        Notification.objects.create(
            message='x', recipient=self.qa_user, notification_type='student_application',
            action_url=f'/portal/applications/{self.e2e_app.pk}',
        )
        self.seed_notice = Notification.objects.create(
            message='seed', recipient=self.qa_user, notification_type='qa',
        )
        ProductRequest.objects.create(requested_by=self.qa_user, note='Functional QA resource request')
        self.real_request = ProductRequest.objects.create(requested_by=self.real_user, note='Functional QA resource request')
        TeamRequest.objects.create(name='QA Request 1797377399147', requested_by=self.qa_user)
        self.real_team_request = TeamRequest.objects.create(name='QA Request 1797377399147', requested_by=self.real_user)
        Idea.objects.create(title='QA Idea 1797377399147', owner=self.qa)
        self.seed_idea = Idea.objects.create(title='QA Public Idea', owner=self.qa)

    def _run(self, *args):
        out = StringIO()
        call_command('purge_e2e_data', *args, stdout=out)
        return out.getvalue()

    def test_dry_run_reports_and_deletes_nothing(self):
        before = (StudentApplication.objects.count(), User.objects.count(), Notification.objects.count())
        out = self._run()
        self.assertIn('Dry run', out)
        self.assertEqual((StudentApplication.objects.count(), User.objects.count(), Notification.objects.count()), before)

    def test_apply_removes_only_e2e_rows(self):
        self._run('--apply')
        self.assertFalse(StudentApplication.objects.filter(pk=self.e2e_app.pk).exists())
        self.assertFalse(User.objects.filter(pk=self.signup_user.pk).exists())
        self.assertFalse(RegistrationRequest.objects.exists())
        self.assertEqual(ProductRequest.objects.get().pk, self.real_request.pk)
        self.assertEqual(TeamRequest.objects.get().pk, self.real_team_request.pk)
        self.assertEqual(Idea.objects.get().pk, self.seed_idea.pk)
        # the QA seed fixtures and every real user's rows stay
        self.assertEqual(
            set(StudentApplication.objects.values_list('pk', flat=True)), {self.seed_app.pk, self.real_app.pk},
        )
        self.assertEqual(list(Notification.objects.values_list('pk', flat=True)), [self.seed_notice.pk])
        self.assertTrue(User.objects.filter(pk__in=[self.qa_user.pk, self.real_user.pk]).count() == 2)

    @override_settings(DEBUG=False)
    def test_refuses_without_debug(self):
        with self.assertRaises(CommandError):
            self._run('--apply')
        self.assertTrue(StudentApplication.objects.filter(pk=self.e2e_app.pk).exists())
