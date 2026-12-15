from django.contrib.auth.models import Group, User
from django.test import TestCase


class RemovedLegacyApiRoutesTests(TestCase):
    """REST v1, DRF and GraphQL surfaces were removed; API v2 is the only API."""

    def _login_with_role(self, role_name, username):
        group, _ = Group.objects.get_or_create(name=role_name)
        user = User.objects.create_user(username=username, password='pass1234')
        user.groups.add(group)
        self.client.login(username=username, password='pass1234')
        return user

    def test_removed_routes_return_404(self):
        self._login_with_role('Tələbə', 'student_removed_routes')
        removed_paths = (
            '/messages/',
            '/community/profiles/',
            '/backend-guide/',
            '/api/v1/',
            '/api/v1/bootstrap/',
            '/api/v1/health/',
            '/api/v1/products/',
            '/api/v1/news/',
            '/api/v1/public/register/',
            '/api/v1/audit/request-logs/',
            '/api/v1/drf/health/',
            '/api/v1/drf/products/',
            '/api/v1/graphql/',
            '/api/v1/matrix/session/',
            '/api/v1/community/profiles/',
            '/api/v1/yh/feed',
            '/api/v1/submissions/',
            '/api/v1/moderation/queue/',
            '/api/v1/public/quick-register/',
        )
        for path in removed_paths:
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 404)

    def test_removed_graphql_endpoint_rejects_post(self):
        response = self.client.post(
            '/api/v1/graphql/',
            data='{"query": "{ __typename }"}',
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 404)

    def test_v2_health_is_live(self):
        response = self.client.get('/api/v2/health/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['data']['status'], 'ok')
