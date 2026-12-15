from django.contrib.auth.models import Group, User
from django.test import TestCase
from django.urls import reverse

from warehouse.models import RegistrationRequest


class TtoDashboardTests(TestCase):
    """Startup & TTO office dashboard: staff only, numbers come from the DB."""

    def _login_with_role(self, role_name, username):
        group, _ = Group.objects.get_or_create(name=role_name)
        user = User.objects.create_user(username=username, password='pass1234')
        user.groups.add(group)
        self.client.login(username=username, password='pass1234')
        return user

    def test_anonymous_is_redirected_to_login(self):
        response = self.client.get(reverse('tto_dashboard'))
        self.assertEqual(response.status_code, 302)
        self.assertIn('/login', response['Location'])

    def test_student_role_is_forbidden(self):
        self._login_with_role('Tələbə', 'tto_student')
        response = self.client.get(reverse('tto_dashboard'))
        self.assertIn(response.status_code, (302, 403))
        if response.status_code == 302:
            self.assertNotIn(reverse('tto_dashboard'), response['Location'])

    def test_operator_sees_dashboard_with_live_counts(self):
        RegistrationRequest.objects.create(
            first_name='Aysel',
            last_name='Məmmədova',
            email='aysel.tto@example.com',
            student_card_number='TTO-0001',
        )
        self._login_with_role('Operator', 'tto_operator')
        response = self.client.get(reverse('tto_dashboard'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['kpi']['pending_registrations'], 1)
        self.assertContains(response, 'category-chart-data')
        self.assertContains(response, 'trend-chart-data')
        # every pending count opens the inbox tab that resolves it
        self.assertContains(response, 'href="/applications/?tab=registration&amp;status=pending"')
        self.assertContains(response, 'href="/applications/?tab=electronic"')

    def test_range_parameter_is_validated(self):
        self._login_with_role('Operator', 'tto_operator_range')
        for value, expected in (('30', 30), ('365', 365), ('bogus', 90)):
            with self.subTest(range=value):
                response = self.client.get(reverse('tto_dashboard'), {'range': value})
                self.assertEqual(response.status_code, 200)
                self.assertEqual(int(response.context['range_days']), expected)
