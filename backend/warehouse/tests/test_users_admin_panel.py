from django.contrib.auth.models import Group, User
from django.test import TestCase

from warehouse.permissions import ROLE_ADMIN, ROLE_OPERATOR, ROLE_STUDENT


class UsersAdminPanelTests(TestCase):
    def setUp(self):
        self.admin_group, _ = Group.objects.get_or_create(name=ROLE_ADMIN)
        self.operator_group, _ = Group.objects.get_or_create(name=ROLE_OPERATOR)
        self.student_group, _ = Group.objects.get_or_create(name=ROLE_STUDENT)

        self.admin_user = User.objects.create_user(
            username='users_admin',
            password='secret123',
            email='users_admin@example.com',
        )
        self.admin_user.groups.add(self.admin_group)

        self.target_user = User.objects.create_user(
            username='target_user',
            password='secret123',
            email='target_user@example.com',
            is_staff=False,
        )
        self.target_user.groups.add(self.student_group)

        self.operator_user = User.objects.create_user(
            username='users_operator',
            password='secret123',
            email='users_operator@example.com',
        )
        self.operator_user.groups.add(self.operator_group)

    def test_admin_can_open_users_panel(self):
        self.client.force_login(self.admin_user)
        response = self.client.get('/users/')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'İstifadəçilər')
        self.assertContains(response, self.target_user.username)

    def test_admin_can_promote_user_to_admin_with_full_admin_flags(self):
        self.client.force_login(self.admin_user)
        response = self.client.post(
            '/users/',
            data={
                'action': 'update_user_role',
                'user_id': self.target_user.id,
                'role': ROLE_ADMIN,
            },
        )
        self.assertEqual(response.status_code, 302)

        self.target_user.refresh_from_db()
        self.assertTrue(self.target_user.groups.filter(name=ROLE_ADMIN).exists())
        self.assertTrue(self.target_user.is_staff)
        self.assertFalse(self.target_user.groups.filter(name=ROLE_STUDENT).exists())

    def test_non_admin_cannot_open_users_panel(self):
        self.client.force_login(self.operator_user)
        response = self.client.get('/users/')
        self.assertEqual(response.status_code, 403)

    def test_admin_can_filter_users_by_role_and_search(self):
        self.client.force_login(self.admin_user)

        role_filtered = self.client.get('/users/?role=Operator')
        self.assertEqual(role_filtered.status_code, 200)
        self.assertContains(role_filtered, self.operator_user.username)
        self.assertNotContains(role_filtered, self.target_user.username)

        search_filtered = self.client.get('/users/?q=target_user')
        self.assertEqual(search_filtered.status_code, 200)
        self.assertContains(search_filtered, self.target_user.username)
        self.assertNotContains(search_filtered, self.operator_user.username)
