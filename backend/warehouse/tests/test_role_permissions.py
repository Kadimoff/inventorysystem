from decimal import Decimal

from django.contrib.auth.models import Group, User
from django.test import TestCase

from warehouse.models import InventoryBalance, Location, Product
from warehouse.permissions import (
    DEFAULT_ROLE_PERMISSIONS,
    MANAGEABLE_ROLES,
    manageable_permission_definitions,
    permission_field_name,
)


class RolePermissionTests(TestCase):
    def setUp(self):
        self.location = Location.objects.create(name='Əsas Anbar')
        self.product = Product.objects.create(
            sku='PERM-1',
            name='Permission Product',
            unit='ədəd',
            price=Decimal('9.99'),
        )
        InventoryBalance.objects.create(
            product=self.product,
            location=self.location,
            quantity=Decimal('3'),
        )
        self.admin_group, _ = Group.objects.get_or_create(name='Admin')
        self.student_group, _ = Group.objects.get_or_create(name='Tələbə')
        self.operator_group, _ = Group.objects.get_or_create(name='Operator')

    def _create_user(self, username, group):
        user = User.objects.create_user(username=username, password='pass1234')
        user.groups.add(group)
        return user

    def _default_permission_payload(self):
        payload = {'action': 'save_role_permissions'}
        for role_name in MANAGEABLE_ROLES:
            role_defaults = DEFAULT_ROLE_PERMISSIONS.get(role_name, {})
            for definition in manageable_permission_definitions():
                key = definition['key']
                if role_defaults.get(key, False):
                    payload[permission_field_name(role_name, key)] = '1'
        return payload

    def test_admin_can_update_permissions_and_student_access_changes(self):
        admin = self._create_user('admin_perm', self.admin_group)
        student = self._create_user('student_perm', self.student_group)

        self.client.force_login(student)
        self.assertEqual(self.client.get('/products/').status_code, 200)
        self.client.logout()

        self.client.force_login(admin)
        payload = self._default_permission_payload()
        payload.pop(permission_field_name('Tələbə', 'web.products'), None)
        self.assertEqual(self.client.post('/settings/', data=payload).status_code, 302)
        self.client.logout()

        self.client.force_login(student)
        self.assertEqual(self.client.get('/products/').status_code, 403)

    def test_admin_has_full_access_independent_of_saved_rules(self):
        admin = self._create_user('admin_full', self.admin_group)
        self.client.force_login(admin)
        settings_response = self.client.get('/settings/')
        self.assertEqual(settings_response.status_code, 200)
        self.assertContains(settings_response, 'API Operations')
        self.assertEqual(self.client.get('/audit/').status_code, 200)

    def test_permission_matrix_is_web_only(self):
        keys = {definition['key'] for definition in manageable_permission_definitions()}
        self.assertTrue(keys)
        self.assertTrue(all(key.startswith('web.') for key in keys))
        for role_defaults in DEFAULT_ROLE_PERMISSIONS.values():
            self.assertFalse([key for key in role_defaults if not key.startswith('web.')])

    def test_admin_can_revoke_operator_web_section_access(self):
        admin = self._create_user('admin_perm_ops', self.admin_group)
        operator = self._create_user('operator_perm_ops', self.operator_group)

        self.client.force_login(operator)
        self.assertEqual(self.client.get('/suppliers/').status_code, 200)
        self.client.logout()

        self.client.force_login(admin)
        payload = self._default_permission_payload()
        payload.pop(permission_field_name('Operator', 'web.suppliers'), None)
        self.assertEqual(self.client.post('/settings/', data=payload).status_code, 302)
        self.client.logout()

        self.client.force_login(operator)
        self.assertEqual(self.client.get('/suppliers/').status_code, 403)
