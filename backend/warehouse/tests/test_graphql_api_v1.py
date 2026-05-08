import json
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import Group, User
from django.test import TestCase
from django.utils import timezone

from warehouse.models import (
    ApiRequestLog,
    DeviceAssignment,
    InventoryBalance,
    Location,
    Notification,
    Product,
    StockMovement,
    Student,
    Team,
    TeamRequest,
)


class GraphqlApiV1Tests(TestCase):
    def setUp(self):
        self.location = Location.objects.create(name='Əsas Anbar')
        self.team = Team.objects.create(name='Team GraphQL')
        self.product = Product.objects.create(
            sku='GQL-1',
            name='GraphQL Product',
            unit='ədəd',
            price=Decimal('15.00'),
        )
        InventoryBalance.objects.create(
            product=self.product,
            location=self.location,
            quantity=Decimal('8'),
        )
        self.assignment = DeviceAssignment.objects.create(
            team=self.team,
            product=self.product,
            product_name=self.product.name,
            sku=self.product.sku,
            location=self.location,
            quantity=Decimal('2'),
            status=DeviceAssignment.Status.ACTIVE,
        )
        self.notification = Notification.objects.create(
            message='GraphQL notification',
            level=Notification.Level.INFO,
            product=self.product,
            is_read=False,
        )

    def _auth(self, role='Operator', username='gql_operator'):
        group, _ = Group.objects.get_or_create(name=role)
        user = User.objects.create_user(username=username, password='pass1234')
        user.groups.add(group)
        self.client.login(username=username, password='pass1234')
        return user

    def _graphql(self, query, variables=None):
        payload = {'query': query}
        if variables is not None:
            payload['variables'] = variables
        return self.client.post(
            '/api/v1/graphql/',
            data=json.dumps(payload),
            content_type='application/json',
        )

    def test_graphql_products_query_for_student_role(self):
        self._auth(role='Tələbə', username='gql_student')
        resp = self._graphql(
            """
            query Products($limit: Int!, $offset: Int!) {
              products(limit: $limit, offset: $offset) {
                meta { version framework total limit offset }
                items { id sku name }
              }
            }
            """,
            {'limit': 10, 'offset': 0},
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertNotIn('errors', body)
        data = body['data']['products']
        self.assertEqual(data['meta']['version'], 'v1')
        self.assertEqual(data['meta']['framework'], 'graphql')
        self.assertGreaterEqual(data['meta']['total'], 1)
        self.assertEqual(data['items'][0]['sku'], 'GQL-1')

    def test_graphql_capabilities_for_student(self):
        self._auth(role='Tələbə', username='gql_student_caps')
        resp = self._graphql(
            """
            query Caps {
              capabilities {
                roles { isAdmin isOperator isStudent }
                apiPermissions { key allowed }
                webSections { key allowed }
              }
            }
            """
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertNotIn('errors', body)
        caps = body['data']['capabilities']
        self.assertTrue(caps['roles']['isStudent'])
        self.assertFalse(caps['roles']['isOperator'])

        api_map = {row['key']: row['allowed'] for row in caps['apiPermissions']}
        self.assertTrue(api_map['api.products.read'])
        self.assertFalse(api_map['api.movements.write'])
        self.assertFalse(api_map['api.audit.read'])

    def test_graphql_create_movement_idempotent(self):
        self._auth(role='Operator', username='gql_operator')
        query = """
            mutation Move($input: MovementCreateInput!) {
              createMovement(input: $input) {
                ok
                httpStatus
                meta { version framework requestId }
                item { movementId productId location movementType quantity balanceAfter }
                error { code message }
              }
            }
        """
        variables = {
            'input': {
                'requestId': 'gql-req-1',
                'productId': self.product.id,
                'location': 'Əsas Anbar',
                'movementType': 'OUT',
                'quantity': '3',
                'note': 'graphql test',
            }
        }

        r1 = self._graphql(query, variables)
        self.assertEqual(r1.status_code, 200)
        b1 = r1.json()
        self.assertNotIn('errors', b1)
        self.assertTrue(b1['data']['createMovement']['ok'])
        self.assertEqual(
            InventoryBalance.objects.get(product=self.product, location=self.location).quantity,
            Decimal('5'),
        )

        r2 = self._graphql(query, variables)
        self.assertEqual(r2.status_code, 200)
        b2 = r2.json()
        self.assertNotIn('errors', b2)
        self.assertTrue(b2['data']['createMovement']['ok'])
        self.assertEqual(
            InventoryBalance.objects.get(product=self.product, location=self.location).quantity,
            Decimal('5'),
        )
        self.assertEqual(
            StockMovement.objects.filter(product=self.product, note='graphql test').count(),
            1,
        )

    def test_graphql_create_movement_denied_for_student(self):
        self._auth(role='Tələbə', username='gql_student_mutation')
        resp = self._graphql(
            """
            mutation Move($input: MovementCreateInput!) {
              createMovement(input: $input) {
                ok
                httpStatus
                error { code message }
              }
            }
            """,
            {
                'input': {
                    'requestId': 'gql-req-2',
                    'productId': self.product.id,
                    'location': 'Əsas Anbar',
                    'movementType': 'OUT',
                    'quantity': '1',
                }
            },
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertNotIn('errors', body)
        self.assertFalse(body['data']['createMovement']['ok'])
        self.assertEqual(body['data']['createMovement']['httpStatus'], 403)
        self.assertEqual(body['data']['createMovement']['error']['code'], 'permission_denied')

    def test_graphql_teams_and_handover_queries(self):
        self._auth(role='Tələbə', username='gql_student_lists')
        teams_resp = self._graphql(
            """
            query Teams {
              teams(limit: 10, offset: 0) {
                meta { total }
                items { id name isActive }
              }
            }
            """
        )
        self.assertEqual(teams_resp.status_code, 200)
        teams_body = teams_resp.json()
        self.assertNotIn('errors', teams_body)
        self.assertGreaterEqual(teams_body['data']['teams']['meta']['total'], 1)

        handover_resp = self._graphql(
            """
            query Handover {
              handoverAssignments(status: "ACTIVE", limit: 10, offset: 0) {
                meta { total }
                items { id status teamName productName quantity }
              }
            }
            """
        )
        self.assertEqual(handover_resp.status_code, 200)
        handover_body = handover_resp.json()
        self.assertNotIn('errors', handover_body)
        self.assertGreaterEqual(handover_body['data']['handoverAssignments']['meta']['total'], 1)
        self.assertEqual(handover_body['data']['handoverAssignments']['items'][0]['status'], 'active')

    def test_graphql_create_team_mutation_for_admin(self):
        self._auth(role='Admin', username='gql_admin_create_team')
        resp = self._graphql(
            """
            mutation CreateTeam($input: TeamCreateInput!) {
              createTeam(input: $input) {
                ok
                httpStatus
                item { id name startupNames description studentNames }
                error { code message }
              }
            }
            """,
            {
                'input': {
                    'name': 'Koliyyy',
                    'startupNames': 'Tesy',
                    'studentNames': ['Qədim', 'Nərgiz'],
                }
            },
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertNotIn('errors', body)
        data = body['data']['createTeam']
        self.assertTrue(data['ok'])
        self.assertEqual(data['httpStatus'], 201)
        self.assertEqual(data['item']['name'], 'Koliyyy')
        self.assertEqual(data['item']['startupNames'], 'Tesy')
        self.assertEqual(data['item']['studentNames'], ['Qədim', 'Nərgiz'])
        team = Team.objects.get(name='Koliyyy')
        self.assertEqual(team.startup_names, 'Tesy')
        self.assertEqual(
            list(Student.objects.filter(team=team).values_list('full_name', flat=True).order_by('full_name')),
            ['Nərgiz', 'Qədim'],
        )

    def test_graphql_create_team_mutation_denied_for_operator(self):
        self._auth(role='Operator', username='gql_operator_create_team')
        resp = self._graphql(
            """
            mutation CreateTeam($input: TeamCreateInput!) {
              createTeam(input: $input) {
                ok
                httpStatus
                item { id }
                error { code message }
              }
            }
            """,
            {
                'input': {
                    'name': 'Koliyyy',
                    'startupNames': 'Tesy',
                    'studentNames': ['Qədim', 'Nərgiz'],
                }
            },
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertNotIn('errors', body)
        self.assertFalse(body['data']['createTeam']['ok'])
        self.assertEqual(body['data']['createTeam']['httpStatus'], 403)
        self.assertEqual(body['data']['createTeam']['error']['code'], 'permission_denied')

    def test_graphql_create_team_request_for_student(self):
        self._auth(role='Tələbə', username='gql_student_team_request')
        resp = self._graphql(
            """
            mutation CreateTeamRequest($input: TeamRequestCreateInput!) {
              createTeamRequest(input: $input) {
                ok
                httpStatus
                item { id name startupNames studentNames status }
                error { code message }
              }
            }
            """,
            {
                'input': {
                    'name': 'Koliyyy',
                    'startupNames': 'Tesy',
                    'studentNames': ['Qədim', 'Nərgiz'],
                }
            },
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertNotIn('errors', body)
        payload = body['data']['createTeamRequest']
        self.assertTrue(payload['ok'])
        self.assertEqual(payload['httpStatus'], 201)
        self.assertEqual(payload['item']['status'], 'pending')
        self.assertFalse(Team.objects.filter(name='Koliyyy').exists())
        self.assertTrue(TeamRequest.objects.filter(name='Koliyyy', status=TeamRequest.Status.PENDING).exists())

    def test_graphql_review_team_request_approve_for_admin(self):
        student_user = self._auth(role='Tələbə', username='gql_student_request_owner')
        team_request = TeamRequest.objects.create(
            name='Koliyyy',
            startup_names='Tesy',
            student_names=['Qədim', 'Nərgiz'],
            requested_by=student_user,
            status=TeamRequest.Status.PENDING,
        )
        self.client.logout()

        self._auth(role='Admin', username='gql_admin_request_review')
        resp = self._graphql(
            """
            mutation ReviewTeamRequest($input: TeamRequestReviewInput!) {
              reviewTeamRequest(input: $input) {
                ok
                httpStatus
                item { id status approvedTeamId approvedTeamName studentNames }
                error { code message }
              }
            }
            """,
            {'input': {'requestId': team_request.id, 'decision': 'APPROVE'}},
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertNotIn('errors', body)
        payload = body['data']['reviewTeamRequest']
        self.assertTrue(payload['ok'])
        self.assertEqual(payload['httpStatus'], 200)
        self.assertEqual(payload['item']['status'], 'approved')
        self.assertEqual(payload['item']['approvedTeamName'], 'Koliyyy')

        team = Team.objects.get(name='Koliyyy')
        self.assertIsNotNone(payload['item']['approvedTeamId'])
        self.assertEqual(payload['item']['approvedTeamId'], team.id)
        self.assertEqual(
            list(Student.objects.filter(team=team).values_list('full_name', flat=True).order_by('full_name')),
            ['Nərgiz', 'Qədim'],
        )

    def test_graphql_notifications_query_and_mark_read(self):
        self._auth(role='Operator', username='gql_operator_notif')
        list_resp = self._graphql(
            """
            query Notifications {
              notifications(unreadOnly: true, limit: 10, offset: 0) {
                meta { total }
                items { id isRead message }
              }
            }
            """
        )
        self.assertEqual(list_resp.status_code, 200)
        list_body = list_resp.json()
        self.assertNotIn('errors', list_body)
        self.assertGreaterEqual(list_body['data']['notifications']['meta']['total'], 1)

        mark_resp = self._graphql(
            """
            mutation Mark($input: NotificationsMarkReadInput!) {
              markNotificationsRead(input: $input) {
                ok
                httpStatus
                count
              }
            }
            """,
            {'input': {'ids': [self.notification.id]}},
        )
        self.assertEqual(mark_resp.status_code, 200)
        mark_body = mark_resp.json()
        self.assertNotIn('errors', mark_body)
        self.assertTrue(mark_body['data']['markNotificationsRead']['ok'])
        self.assertEqual(mark_body['data']['markNotificationsRead']['httpStatus'], 200)
        self.assertEqual(mark_body['data']['markNotificationsRead']['count'], 1)
        self.notification.refresh_from_db()
        self.assertTrue(self.notification.is_read)

    def test_graphql_api_request_logs_query_for_operator(self):
        self._auth(role='Operator', username='gql_operator_audit')
        ApiRequestLog.objects.create(
            framework='graphql',
            endpoint='/api/v1/graphql/',
            method='POST',
            request_id='gql-audit-1',
            status_code=200,
            duration_ms=11,
        )
        resp = self._graphql(
            """
            query ApiRequestLogs {
              apiRequestLogs(requestId: "gql-audit-1", limit: 10, offset: 0) {
                meta { total }
                items { id framework endpoint method requestId statusCode durationMs username }
              }
            }
            """
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertNotIn('errors', body)
        data = body['data']['apiRequestLogs']
        self.assertEqual(data['meta']['total'], 1)
        self.assertEqual(data['items'][0]['requestId'], 'gql-audit-1')

    def test_graphql_api_request_logs_query_filters_and_order(self):
        self._auth(role='Operator', username='gql_operator_audit_filters')
        first = ApiRequestLog.objects.create(
            framework='graphql',
            endpoint='/api/v1/graphql/',
            method='POST',
            request_id='gql-old',
            status_code=200,
            duration_ms=9,
        )
        second = ApiRequestLog.objects.create(
            framework='graphql',
            endpoint='/api/v1/graphql/',
            method='POST',
            request_id='gql-new',
            status_code=201,
            duration_ms=12,
        )
        ApiRequestLog.objects.filter(pk=first.pk).update(created_at=timezone.now() - timedelta(days=1))

        resp = self._graphql(
            """
            query ApiRequestLogs {
              apiRequestLogs(framework: "graphql", order: "asc", limit: 10, offset: 0) {
                items { requestId }
              }
            }
            """
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertNotIn('errors', body)
        self.assertEqual(body['data']['apiRequestLogs']['items'][0]['requestId'], 'gql-old')
        self.assertEqual(body['data']['apiRequestLogs']['items'][1]['requestId'], 'gql-new')
        self.assertEqual(second.request_id, 'gql-new')

    def test_graphql_api_request_logs_denied_for_student(self):
        self._auth(role='Tələbə', username='gql_student_audit')
        resp = self._graphql(
            """
            query ApiRequestLogs {
              apiRequestLogs(limit: 10, offset: 0) {
                meta { total }
                items { id requestId }
              }
            }
            """
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertIn('errors', body)

    def test_graphql_api_request_logs_validation_error_for_invalid_created_from(self):
        self._auth(role='Operator', username='gql_operator_audit_invalid')
        resp = self._graphql(
            """
            query ApiRequestLogs {
              apiRequestLogs(createdFrom: "bad-date", limit: 10, offset: 0) {
                meta { total }
              }
            }
            """
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertIn('errors', body)

    def test_graphql_handover_return_mutation(self):
        self._auth(role='Operator', username='gql_operator_return')
        resp = self._graphql(
            """
            mutation Return($input: HandoverReturnInput!) {
              handoverReturn(input: $input) {
                ok
                httpStatus
                item { assignmentId status quantity returnedQty }
              }
            }
            """,
            {'input': {'assignmentId': self.assignment.id, 'returnQty': '1'}},
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertNotIn('errors', body)
        self.assertTrue(body['data']['handoverReturn']['ok'])
        self.assertEqual(body['data']['handoverReturn']['httpStatus'], 200)
        self.assignment.refresh_from_db()
        self.assertEqual(self.assignment.status, DeviceAssignment.Status.PARTIAL)

    def test_graphql_create_handover_mutation(self):
        self._auth(role='Operator', username='gql_operator_create_handover')
        resp = self._graphql(
            """
            mutation CreateHandover($input: HandoverCreateInput!) {
              createHandover(input: $input) {
                ok
                httpStatus
                items { assignmentId teamId teamName productId productName quantity status }
                error { code message }
              }
            }
            """,
            {
                'input': {
                    'teamId': self.team.id,
                    'location': 'Əsas Anbar',
                    'note': 'GraphQL handover',
                    'items': [
                        {
                            'productId': self.product.id,
                            'quantity': '1',
                            'note': '',
                        }
                    ],
                }
            },
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertNotIn('errors', body)
        self.assertTrue(body['data']['createHandover']['ok'])
        self.assertEqual(body['data']['createHandover']['httpStatus'], 200)
        self.assertEqual(len(body['data']['createHandover']['items']), 1)
        self.assertEqual(
            DeviceAssignment.objects.filter(team=self.team, product=self.product).count(),
            2,
        )
        self.assertEqual(
            InventoryBalance.objects.get(product=self.product, location=self.location).quantity,
            Decimal('7'),
        )

    def test_graphql_create_handover_idempotent_with_request_id(self):
        self._auth(role='Operator', username='gql_operator_create_handover_idem')
        query = """
            mutation CreateHandover($input: HandoverCreateInput!) {
              createHandover(input: $input) {
                ok
                httpStatus
                items { assignmentId teamId teamName productId productName quantity status }
                error { code message }
              }
            }
        """
        variables = {
            'input': {
                'requestId': 'gql-handover-req-1',
                'teamId': self.team.id,
                'location': 'Əsas Anbar',
                'items': [
                    {
                        'productId': self.product.id,
                        'quantity': '1',
                    }
                ],
            }
        }
        r1 = self._graphql(query, variables)
        r2 = self._graphql(query, variables)

        self.assertEqual(r1.status_code, 200)
        self.assertEqual(r2.status_code, 200)
        b1 = r1.json()
        b2 = r2.json()
        self.assertNotIn('errors', b1)
        self.assertNotIn('errors', b2)
        self.assertTrue(b1['data']['createHandover']['ok'])
        self.assertTrue(b2['data']['createHandover']['ok'])
        self.assertEqual(
            b1['data']['createHandover']['items'][0]['assignmentId'],
            b2['data']['createHandover']['items'][0]['assignmentId'],
        )
        self.assertEqual(
            DeviceAssignment.objects.filter(team=self.team, product=self.product).count(),
            2,
        )
        self.assertEqual(
            InventoryBalance.objects.get(product=self.product, location=self.location).quantity,
            Decimal('7'),
        )

    def test_graphql_create_handover_idempotency_conflict_for_different_payload(self):
        self._auth(role='Operator', username='gql_operator_create_handover_conflict')
        query = """
            mutation CreateHandover($input: HandoverCreateInput!) {
              createHandover(input: $input) {
                ok
                httpStatus
                error { code message }
              }
            }
        """
        first = {
            'input': {
                'requestId': 'gql-handover-req-conflict',
                'teamId': self.team.id,
                'items': [{'productId': self.product.id, 'quantity': '1'}],
            }
        }
        second = {
            'input': {
                'requestId': 'gql-handover-req-conflict',
                'teamId': self.team.id,
                'items': [{'productId': self.product.id, 'quantity': '2'}],
            }
        }
        r1 = self._graphql(query, first)
        self.assertEqual(r1.status_code, 200)
        b1 = r1.json()
        self.assertNotIn('errors', b1)
        self.assertTrue(b1['data']['createHandover']['ok'])

        r2 = self._graphql(query, second)
        self.assertEqual(r2.status_code, 200)
        b2 = r2.json()
        self.assertNotIn('errors', b2)
        self.assertFalse(b2['data']['createHandover']['ok'])
        self.assertEqual(b2['data']['createHandover']['httpStatus'], 409)
        self.assertEqual(b2['data']['createHandover']['error']['code'], 'idempotency_conflict')

    def test_graphql_create_handover_denied_for_student(self):
        self._auth(role='Tələbə', username='gql_student_create_handover')
        resp = self._graphql(
            """
            mutation CreateHandover($input: HandoverCreateInput!) {
              createHandover(input: $input) {
                ok
                httpStatus
                items { assignmentId }
                error { code message }
              }
            }
            """,
            {
                'input': {
                    'teamId': self.team.id,
                    'items': [
                        {
                            'productId': self.product.id,
                            'quantity': '1',
                        }
                    ],
                }
            },
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertNotIn('errors', body)
        self.assertFalse(body['data']['createHandover']['ok'])
        self.assertEqual(body['data']['createHandover']['httpStatus'], 403)
