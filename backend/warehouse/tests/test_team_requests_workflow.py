from django.contrib.auth.models import Group, User
from django.test import TestCase

from warehouse.models import Student, Team, TeamRequest


class TeamRequestsWorkflowTests(TestCase):
    def setUp(self):
        self.admin_group, _ = Group.objects.get_or_create(name='Admin')
        self.operator_group, _ = Group.objects.get_or_create(name='Operator')
        self.student_group, _ = Group.objects.get_or_create(name='Tələbə')

    def _create_user(self, username, group):
        user = User.objects.create_user(username=username, password='pass1234')
        user.groups.add(group)
        return user

    def test_admin_can_approve_team_request_from_teams_page(self):
        requester = self._create_user('req_student', self.student_group)
        admin = self._create_user('req_admin', self.admin_group)
        team_request = TeamRequest.objects.create(
            name='Koliyyy',
            startup_names='Tesy',
            description='Frontend sorğusu',
            student_names=['Qədim', 'Nərgiz'],
            requested_by=requester,
            status=TeamRequest.Status.PENDING,
        )

        self.client.force_login(admin)
        resp = self.client.post(
            '/teams/',
            data={
                'action': 'approve_request',
                'team_request_id': str(team_request.id),
            },
        )
        self.assertEqual(resp.status_code, 302)
        self.assertIn('/teams/?status=request_approved', resp.url)

        team_request.refresh_from_db()
        team = Team.objects.get(name='Koliyyy')
        self.assertEqual(team_request.status, TeamRequest.Status.APPROVED)
        self.assertEqual(team_request.approved_team_id, team.id)
        self.assertEqual(
            list(Student.objects.filter(team=team).values_list('full_name', flat=True).order_by('full_name')),
            ['Nərgiz', 'Qədim'],
        )

    def test_admin_can_reject_team_request_from_teams_page(self):
        requester = self._create_user('req_student_2', self.student_group)
        admin = self._create_user('req_admin_2', self.admin_group)
        team_request = TeamRequest.objects.create(
            name='Koliyyy Reject',
            startup_names='Tesy',
            requested_by=requester,
            status=TeamRequest.Status.PENDING,
        )

        self.client.force_login(admin)
        resp = self.client.post(
            '/teams/',
            data={
                'action': 'reject_request',
                'team_request_id': str(team_request.id),
                'review_note': 'Məlumat natamamdır',
            },
        )
        self.assertEqual(resp.status_code, 302)
        self.assertIn('/teams/?status=request_rejected', resp.url)
        team_request.refresh_from_db()
        self.assertEqual(team_request.status, TeamRequest.Status.REJECTED)
        self.assertEqual(team_request.review_note, 'Məlumat natamamdır')
        self.assertFalse(Team.objects.filter(name='Koliyyy Reject').exists())

    def test_operator_cannot_review_team_request(self):
        requester = self._create_user('req_student_3', self.student_group)
        operator = self._create_user('req_operator', self.operator_group)
        team_request = TeamRequest.objects.create(
            name='Koliyyy Locked',
            startup_names='Tesy',
            requested_by=requester,
            status=TeamRequest.Status.PENDING,
        )

        self.client.force_login(operator)
        resp = self.client.post(
            '/teams/',
            data={
                'action': 'approve_request',
                'team_request_id': str(team_request.id),
            },
        )
        self.assertEqual(resp.status_code, 403)
        team_request.refresh_from_db()
        self.assertEqual(team_request.status, TeamRequest.Status.PENDING)
