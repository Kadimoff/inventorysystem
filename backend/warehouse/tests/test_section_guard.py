"""The operator section guard fails closed (T-15).

``/programs/`` and ``/surveys/`` had sections in the role matrix but no path
mapping, so turning those sections off in Settings changed nothing; and any
route missing from the map was open to every logged-in role.
"""

from unittest import mock

from django.contrib.auth.models import Group, User
from django.test import TestCase
from django.urls import URLResolver, get_resolver

from warehouse import middleware
from warehouse.models import IncubationProgram
from warehouse.permissions import DEFAULT_ROLE_PERMISSIONS, MANAGEABLE_ROLES, manageable_permission_definitions, permission_field_name

SKIPPED = ('/admin/', '/api/', '/static/', '/media/')


def operator_routes(patterns=None, prefix=''):
    for pattern in patterns if patterns is not None else get_resolver().url_patterns:
        route = prefix + str(pattern.pattern)
        if isinstance(pattern, URLResolver):
            yield from operator_routes(pattern.url_patterns, route)
        else:
            path = '/' + route.lstrip('^').rstrip('$')
            if not path.startswith(SKIPPED):
                yield path


class SectionGuardTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user('guard-admin', password='x')
        self.admin.groups.add(Group.objects.get_or_create(name='Admin')[0])
        self.operator = User.objects.create_user('guard-operator', password='x')
        self.operator.groups.add(Group.objects.get_or_create(name='Operator')[0])
        self.program = IncubationProgram.objects.create(name='Guard Program', status=IncubationProgram.Status.ACTIVE)

    def _revoke_for_operator(self, *sections):
        payload = {'action': 'save_role_permissions'}
        revoked = {f'web.{section}' for section in sections}
        for role_name in MANAGEABLE_ROLES:
            for definition in manageable_permission_definitions():
                key = definition['key']
                if role_name == 'Operator' and key in revoked:
                    continue
                if DEFAULT_ROLE_PERMISSIONS.get(role_name, {}).get(key, False):
                    payload[permission_field_name(role_name, key)] = '1'
        self.client.force_login(self.admin)
        self.assertEqual(self.client.post('/settings/', data=payload).status_code, 302)

    def test_every_operator_route_is_classified(self):
        unclassified = [
            path for path in operator_routes()
            if middleware._section_for_path(path.split('<')[0]) is None
            and not path.startswith(middleware.SELF_GUARDED_PATH_PREFIXES)
        ]
        self.assertEqual(unclassified, [], 'map new routes in warehouse/middleware.py')

    def test_programs_and_surveys_follow_the_role_matrix(self):
        self.client.force_login(self.operator)
        for path in ('/programs/', f'/programs/{self.program.pk}/', '/surveys/'):
            self.assertEqual(self.client.get(path).status_code, 200, path)

        self._revoke_for_operator('programs', 'surveys')
        self.client.force_login(self.operator)
        for path in ('/programs/', f'/programs/{self.program.pk}/', '/surveys/'):
            self.assertEqual(self.client.get(path).status_code, 403, path)

    def test_an_unmapped_route_is_closed_to_all_but_superusers(self):
        without_programs = tuple(row for row in middleware.WEB_SECTION_PATH_PREFIXES if row[0] != '/programs/')
        with mock.patch.object(middleware, 'WEB_SECTION_PATH_PREFIXES', without_programs):
            self.client.force_login(self.operator)
            self.assertEqual(self.client.get('/programs/').status_code, 403)
            self.client.force_login(self.admin)
            self.assertEqual(self.client.get('/programs/').status_code, 403)
            root = User.objects.create_superuser('guard-root', 'root@example.test', 'x')
            self.client.force_login(root)
            self.assertEqual(self.client.get('/programs/').status_code, 200)

    def test_self_guarded_pages_keep_their_own_check(self):
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get('/admin-timer/').status_code, 200)
        self.client.force_login(self.operator)
        self.assertEqual(self.client.get('/admin-timer/').status_code, 403)

    def test_anonymous_still_goes_to_login(self):
        response = self.client.get('/programs/')
        self.assertEqual(response.status_code, 302)
