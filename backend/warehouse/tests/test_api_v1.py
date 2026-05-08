import json
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth.models import Group, User
from django.contrib.auth.hashers import make_password
from django.test import TestCase, override_settings

from warehouse.matrix_synapse import MatrixRequestError
from warehouse.models import (
    Category,
    InventoryBalance,
    Location,
    MatrixWorkspaceArchiveEntry,
    MatrixWorkspaceMembership,
    MatrixWorkspaceRoom,
    Product,
    Student,
)


@override_settings(MATRIX_ENABLED=False)
class ApiV1Tests(TestCase):
    def setUp(self):
        self.location = Location.objects.create(name='Əsas Anbar')
        self.category_main = Category.objects.create(name='Elektronika')
        self.category_other = Category.objects.create(name='Mexanika')
        self.product = Product.objects.create(
            sku='SKU-1',
            name='Test Product',
            category=self.category_main,
            unit='ədəd',
            price=Decimal('10.00'),
        )
        self.other_product = Product.objects.create(
            sku='SKU-2',
            name='Drill Kit',
            category=self.category_other,
            unit='ədəd',
            price=Decimal('12.00'),
        )
        InventoryBalance.objects.create(product=self.product, location=self.location, quantity=Decimal('5'))
        InventoryBalance.objects.create(product=self.other_product, location=self.location, quantity=Decimal('7'))

    def _login_with_role(self, role_name, username):
        group, _ = Group.objects.get_or_create(name=role_name)
        user = User.objects.create_user(username=username, password='pass1234')
        user.groups.add(group)
        self.client.login(username=username, password='pass1234')
        return user

    def test_products_endpoint_requires_role_and_returns_payload(self):
        self._login_with_role('Tələbə', 'student1')
        resp = self.client.get('/api/v1/products/?limit=5')
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertTrue(body['ok'])
        self.assertEqual(body['meta']['version'], 'v1')
        self.assertGreaterEqual(body['meta']['total'], 1)
        skus = {item['sku'] for item in body['items']}
        self.assertIn('SKU-1', skus)
        self.assertIn('category_id', body['items'][0])
        self.assertIn('category_name', body['items'][0])

    def test_products_endpoint_supports_search_and_category_filter(self):
        self._login_with_role('Tələbə', 'student_filter_products')

        q_resp = self.client.get('/api/v1/products/?limit=10&q=drill')
        self.assertEqual(q_resp.status_code, 200)
        q_items = q_resp.json()['items']
        self.assertEqual(len(q_items), 1)
        self.assertEqual(q_items[0]['sku'], 'SKU-2')

        c_resp = self.client.get(f'/api/v1/products/?limit=10&category_id={self.category_main.id}')
        self.assertEqual(c_resp.status_code, 200)
        c_items = c_resp.json()['items']
        self.assertEqual(len(c_items), 1)
        self.assertEqual(c_items[0]['sku'], 'SKU-1')

        bad_resp = self.client.get('/api/v1/products/?category_id=bad')
        self.assertEqual(bad_resp.status_code, 400)

    def test_entrypoint_returns_bootstrap_payload(self):
        self._login_with_role('Tələbə', 'student_bootstrap')
        resp = self.client.get('/api/v1/')
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertTrue(body['ok'])
        self.assertEqual(body['meta']['version'], 'v1')
        self.assertEqual(body['meta']['framework'], 'rest')
        self.assertIn('capabilities', body)
        self.assertIn('api_access', body['capabilities'])
        self.assertIn('section_access', body['capabilities'])
        self.assertIn('products', body['endpoints'])
        self.assertIn('matrix_session', body['endpoints'])
        self.assertIn('matrix_bootstrap', body['endpoints'])
        self.assertIn('matrix_workspaces', body['endpoints'])
        self.assertNotIn('matrix_mentor_calls', body['endpoints'])

    def test_matrix_disabled_contracts(self):
        self._login_with_role('Tələbə', 'student_matrix_disabled')

        session_resp = self.client.get('/api/v1/matrix/session/')
        self.assertEqual(session_resp.status_code, 200)
        self.assertFalse(session_resp.json()['item']['enabled'])

        bootstrap_resp = self.client.post('/api/v1/matrix/bootstrap/', data='{}', content_type='application/json')
        self.assertEqual(bootstrap_resp.status_code, 200)
        self.assertFalse(bootstrap_resp.json()['item']['enabled'])

        rooms_resp = self.client.get('/api/v1/matrix/rooms/')
        self.assertEqual(rooms_resp.status_code, 200)
        self.assertEqual(rooms_resp.json()['items'], [])

        messages_get = self.client.get('/api/v1/matrix/rooms/test-room/messages/')
        self.assertEqual(messages_get.status_code, 200)
        self.assertEqual(messages_get.json()['items'], [])

        messages_post = self.client.post(
            '/api/v1/matrix/rooms/test-room/messages/',
            data=json.dumps({'text': 'hello'}),
            content_type='application/json',
        )
        self.assertEqual(messages_post.status_code, 503)

    def test_quick_register_creates_auto_user_and_logs_in(self):
        resp = self.client.post(
            '/api/v1/public/quick-register/',
            data=json.dumps({
                'username': 'quick_user_1',
                'password': 'pass1234',
            }),
            content_type='application/json',
        )
        self.assertEqual(resp.status_code, 201)
        body = resp.json()
        self.assertTrue(body['ok'])
        self.assertEqual(body['item']['username'], 'quick_user_1')

    def test_matrix_messages_page_renders_compact_operator_interface(self):
        self._login_with_role('Tələbə', 'student_messages_page')
        resp = self.client.get('/messages/')
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Matrix Core Chat')
        self.assertContains(resp, 'Workspace Registry')
        self.assertContains(resp, 'Workspace settings')
        self.assertContains(resp, 'Moderation')

    def test_community_profiles_pages_render_and_private_is_hidden(self):
        owner = self._login_with_role('Tələbə', 'student_profiles_page')
        owner.email = 'owner_profiles@example.com'
        owner.save(update_fields=['email'])
        Student.objects.create(
            user=owner,
            full_name='Owner Profiles',
            email='owner_profiles@example.com',
            profile_visibility=Student.ProfileVisibility.COMMUNITY,
            is_active=True,
        )

        peer = User.objects.create_user(username='peer_profiles', password='pass1234', email='peer_profiles@example.com')
        peer.groups.add(Group.objects.get(name='Tələbə'))
        peer_student = Student.objects.create(
            user=peer,
            full_name='Peer Profiles',
            email='peer_profiles@example.com',
            bio='Backend engineer',
            profile_visibility=Student.ProfileVisibility.PUBLIC,
            is_active=True,
        )

        private_user = User.objects.create_user(
            username='private_profiles',
            password='pass1234',
            email='private_profiles@example.com',
        )
        private_user.groups.add(Group.objects.get(name='Tələbə'))
        private_student = Student.objects.create(
            user=private_user,
            full_name='Private Profiles',
            email='private_profiles@example.com',
            profile_visibility=Student.ProfileVisibility.PRIVATE,
            is_active=True,
        )

        list_resp = self.client.get('/community/profiles/')
        self.assertEqual(list_resp.status_code, 200)
        self.assertContains(list_resp, 'İcma Profilləri')
        self.assertContains(list_resp, 'Peer Profiles')
        self.assertNotContains(list_resp, 'Private Profiles')

        detail_resp = self.client.get(f'/community/profiles/{peer_student.id}/')
        self.assertEqual(detail_resp.status_code, 200)
        self.assertContains(detail_resp, 'Peer Profiles')

        private_detail_resp = self.client.get(f'/community/profiles/{private_student.id}/')
        self.assertEqual(private_detail_resp.status_code, 403)

    @override_settings(MATRIX_ENABLED=True)
    def test_community_profile_detail_shows_message_button_when_matrix_enabled(self):
        owner = self._login_with_role('Tələbə', 'student_profile_dm_owner')
        owner.email = 'student_profile_dm_owner@example.com'
        owner.save(update_fields=['email'])
        Student.objects.create(
            user=owner,
            full_name='Owner DM',
            email='student_profile_dm_owner@example.com',
            profile_visibility=Student.ProfileVisibility.COMMUNITY,
            is_active=True,
        )
        target = User.objects.create_user(
            username='student_profile_dm_target',
            password='pass1234',
            email='student_profile_dm_target@example.com',
        )
        target.groups.add(Group.objects.get(name='Tələbə'))
        target_student = Student.objects.create(
            user=target,
            full_name='Target DM',
            email='student_profile_dm_target@example.com',
            profile_visibility=Student.ProfileVisibility.COMMUNITY,
            is_active=True,
        )

        resp = self.client.get(f'/community/profiles/{target_student.id}/')
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Mesaj göndər')


@override_settings(MATRIX_ENABLED=True)
class MatrixCoreApiTests(TestCase):
    def setUp(self):
        self.student_group, _ = Group.objects.get_or_create(name='Tələbə')
        self.owner = User.objects.create_user(username='owner', password='pass1234')
        self.owner.groups.add(self.student_group)
        self.member = User.objects.create_user(username='member', password='pass1234')
        self.member.groups.add(self.student_group)
        self.other = User.objects.create_user(username='other', password='pass1234')
        self.other.groups.add(self.student_group)

    def _login(self, user):
        self.client.logout()
        self.client.login(username=user.username, password='pass1234')

    def _workspace(self, *, name='Core Room', is_private=False, access_code=''):
        workspace = MatrixWorkspaceRoom.objects.create(
            kind=MatrixWorkspaceRoom.Kind.ROOM,
            matrix_room_id=f'!{name.lower().replace(" ", "")}:localhost',
            name=name,
            topic='topic',
            is_private=is_private,
            access_code_hash=make_password(access_code) if access_code else '',
            created_by=self.owner,
            is_active=True,
        )
        MatrixWorkspaceMembership.objects.create(
            workspace=workspace,
            user=self.owner,
            role=MatrixWorkspaceMembership.Role.OWNER,
            is_active=True,
        )
        return workspace

    @patch('warehouse.api_v1.list_joined_rooms', return_value=[])
    @patch('warehouse.api_v1.join_room')
    def test_matrix_rooms_is_read_only_and_does_not_auto_join(self, mock_join_room, mock_list_joined_rooms):
        workspace = self._workspace(name='Public Lobby', is_private=False)
        self._login(self.member)

        resp = self.client.get('/api/v1/matrix/rooms/')
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertTrue(body['ok'])
        self.assertEqual(body['items'][0]['workspace_id'], workspace.id)
        self.assertFalse(body['items'][0]['joined'])
        self.assertTrue(body['items'][0]['can_join_without_password'])
        mock_list_joined_rooms.assert_called_once()
        mock_join_room.assert_not_called()

    @patch('warehouse.api_v1.join_room', return_value={'id': '!public:localhost', 'joined': True})
    def test_public_workspace_explicit_join_creates_membership(self, mock_join_room):
        workspace = self._workspace(name='Public Room', is_private=False)
        self._login(self.member)

        resp = self.client.post(
            f'/api/v1/matrix/workspaces/{workspace.id}/join/',
            data='{}',
            content_type='application/json',
        )
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(
            MatrixWorkspaceMembership.objects.filter(
                workspace=workspace,
                user=self.member,
                is_active=True,
            ).exists()
        )
        mock_join_room.assert_called_once_with(self.member, room_id_or_alias=workspace.matrix_room_id)

    @patch('warehouse.api_v1.join_room', return_value={'id': '!private:localhost', 'joined': True})
    def test_private_workspace_requires_correct_shared_code(self, mock_join_room):
        workspace = self._workspace(name='Private Room', is_private=True, access_code='7788')
        self._login(self.member)

        denied = self.client.post(
            f'/api/v1/matrix/workspaces/{workspace.id}/join/',
            data=json.dumps({'access_code': 'bad'}),
            content_type='application/json',
        )
        self.assertEqual(denied.status_code, 403)
        self.assertFalse(
            MatrixWorkspaceMembership.objects.filter(workspace=workspace, user=self.member, is_active=True).exists()
        )

        accepted = self.client.post(
            f'/api/v1/matrix/workspaces/{workspace.id}/join/',
            data=json.dumps({'access_code': '7788'}),
            content_type='application/json',
        )
        self.assertEqual(accepted.status_code, 200)
        self.assertTrue(
            MatrixWorkspaceMembership.objects.filter(workspace=workspace, user=self.member, is_active=True).exists()
        )
        self.assertEqual(mock_join_room.call_count, 1)

        repeated = self.client.post(
            f'/api/v1/matrix/workspaces/{workspace.id}/join/',
            data='{}',
            content_type='application/json',
        )
        self.assertEqual(repeated.status_code, 200)
        self.assertEqual(mock_join_room.call_count, 2)

    @patch('warehouse.api_v1._invite_user_to_workspace_matrix', return_value=True)
    @patch('warehouse.api_v1.join_room')
    def test_private_workspace_join_retries_after_forbidden(self, mock_join_room, mock_invite_user):
        workspace = self._workspace(name='Retry Private', is_private=True, access_code='7788')
        self._login(self.member)
        mock_join_room.side_effect = [
            MatrixRequestError('Forbidden', status=403, errcode='M_FORBIDDEN', detail='Forbidden'),
            {'room_id': workspace.matrix_room_id},
        ]

        resp = self.client.post(
            f'/api/v1/matrix/workspaces/{workspace.id}/join/',
            data=json.dumps({'access_code': '7788'}),
            content_type='application/json',
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(mock_join_room.call_count, 2)
        self.assertGreaterEqual(mock_invite_user.call_count, 1)
        self.assertTrue(
            MatrixWorkspaceMembership.objects.filter(
                workspace=workspace,
                user=self.member,
                is_active=True,
            ).exists()
        )

    def test_matrix_typing_endpoint_shows_active_typers(self):
        workspace = self._workspace(name='Typing Room', is_private=False)
        MatrixWorkspaceMembership.objects.create(
            workspace=workspace,
            user=self.member,
            role=MatrixWorkspaceMembership.Role.MEMBER,
            is_active=True,
        )

        self._login(self.member)
        typing_resp = self.client.post(
            f'/api/v1/matrix/rooms/{workspace.matrix_room_id}/typing/',
            data=json.dumps({'is_typing': True}),
            content_type='application/json',
        )
        self.assertEqual(typing_resp.status_code, 200)

        self._login(self.owner)
        list_resp = self.client.get(f'/api/v1/matrix/rooms/{workspace.matrix_room_id}/typing/')
        self.assertEqual(list_resp.status_code, 200)
        body = list_resp.json()
        self.assertTrue(body['ok'])
        usernames = {item['username'] for item in body['items']}
        self.assertIn(self.member.username, usernames)

    @patch('warehouse.api_v1.list_room_messages', return_value=[{'id': '$evt1', 'body': 'hello'}])
    def test_private_room_messages_require_membership(self, mock_list_room_messages):
        workspace = self._workspace(name='Secret', is_private=True, access_code='9911')
        self._login(self.member)

        denied = self.client.get(f'/api/v1/matrix/rooms/{workspace.matrix_room_id}/messages/')
        self.assertEqual(denied.status_code, 403)
        mock_list_room_messages.assert_not_called()

        MatrixWorkspaceMembership.objects.create(
            workspace=workspace,
            user=self.member,
            role=MatrixWorkspaceMembership.Role.MEMBER,
            is_active=True,
        )
        allowed = self.client.get(f'/api/v1/matrix/rooms/{workspace.matrix_room_id}/messages/')
        self.assertEqual(allowed.status_code, 200)
        self.assertEqual(len(allowed.json()['items']), 1)

    @patch('warehouse.api_v1.kick_room_member', return_value={'ok': True})
    def test_room_moderation_requires_owner_or_moderator(self, mock_kick_room_member):
        workspace = self._workspace(name='Moderated', is_private=False)
        self._login(self.member)

        denied = self.client.post(
            f'/api/v1/matrix/rooms/{workspace.matrix_room_id}/moderation/kick/',
            data=json.dumps({'username': self.other.username}),
            content_type='application/json',
        )
        self.assertEqual(denied.status_code, 403)
        mock_kick_room_member.assert_not_called()

        MatrixWorkspaceMembership.objects.create(
            workspace=workspace,
            user=self.member,
            role=MatrixWorkspaceMembership.Role.MODERATOR,
            is_active=True,
        )
        allowed = self.client.post(
            f'/api/v1/matrix/rooms/{workspace.matrix_room_id}/moderation/kick/',
            data=json.dumps({'username': self.other.username}),
            content_type='application/json',
        )
        self.assertEqual(allowed.status_code, 201)
        mock_kick_room_member.assert_called_once()

    @patch('warehouse.api_v1.leave_room', return_value={'left': True})
    def test_workspace_leave_deactivates_membership(self, mock_leave_room):
        workspace = self._workspace(name='Leave Me', is_private=False)
        membership = MatrixWorkspaceMembership.objects.create(
            workspace=workspace,
            user=self.member,
            role=MatrixWorkspaceMembership.Role.MEMBER,
            is_active=True,
        )
        self._login(self.member)

        resp = self.client.post(
            f'/api/v1/matrix/workspaces/{workspace.id}/leave/',
            data='{}',
            content_type='application/json',
        )
        self.assertEqual(resp.status_code, 200)
        membership.refresh_from_db()
        self.assertFalse(membership.is_active)
        mock_leave_room.assert_called_once_with(self.member, room_id=workspace.matrix_room_id)

    def test_workspace_close_archives_room(self):
        workspace = self._workspace(name='Archive Me', is_private=True, access_code='4455')
        self._login(self.owner)

        close_resp = self.client.post(
            f'/api/v1/matrix/workspaces/{workspace.id}/close/',
            data=json.dumps({'reason': 'cleanup'}),
            content_type='application/json',
        )
        self.assertEqual(close_resp.status_code, 200)
        workspace.refresh_from_db()
        self.assertFalse(workspace.is_active)
        self.assertTrue(
            MatrixWorkspaceArchiveEntry.objects.filter(
                workspace=workspace,
                matrix_room_id=workspace.matrix_room_id,
                reason='cleanup',
            ).exists()
        )

    @patch('warehouse.api_v1.create_room', return_value={'room_id': '!created:localhost'})
    def test_workspace_create_never_exposes_plain_access_code(self, mock_create_room):
        self._login(self.owner)
        resp = self.client.post(
            '/api/v1/matrix/workspaces/',
            data=json.dumps({
                'name': 'Created Private',
                'kind': 'room',
                'is_private': True,
                'access_code': '5566',
            }),
            content_type='application/json',
        )
        self.assertEqual(resp.status_code, 201)
        body = resp.json()
        self.assertTrue(body['ok'])
        self.assertNotIn('access_code_super_admin', body['item'])
        self.assertTrue(
            MatrixWorkspaceRoom.objects.filter(name='Created Private', access_code_hash__gt='').exists()
        )
        mock_create_room.assert_called_once()
