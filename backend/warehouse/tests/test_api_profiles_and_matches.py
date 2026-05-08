import json
from unittest.mock import patch

from django.contrib.auth.models import Group, User
from django.test import TestCase

from warehouse.models import MatrixDirectConversation, Skill, Student, StudentSkill
from warehouse.permissions import ROLE_STUDENT


class CommunityProfilesAndMatchesApiTests(TestCase):
    def setUp(self):
        self.student_group, _ = Group.objects.get_or_create(name=ROLE_STUDENT)

        self.user = User.objects.create_user(
            username='profile_owner',
            password='secret123',
            email='owner@example.com',
            first_name='Owner',
            last_name='User',
        )
        self.user.groups.add(self.student_group)
        self.student = Student.objects.create(
            user=self.user,
            full_name='Owner User',
            email='owner@example.com',
            faculty='IT',
            is_active=True,
        )

        self.other_user = User.objects.create_user(
            username='candidate_user',
            password='secret123',
            email='candidate@example.com',
        )
        self.other_user.groups.add(self.student_group)
        self.other_student = Student.objects.create(
            user=self.other_user,
            full_name='Candidate User',
            email='candidate@example.com',
            faculty='IT',
            looking_for_role='backend',
            availability_status=Student.AvailabilityStatus.OPEN,
            interest_tags='ai,data',
            is_active=True,
        )

        self.third_user = User.objects.create_user(
            username='private_user',
            password='secret123',
            email='private@example.com',
        )
        self.third_user.groups.add(self.student_group)
        self.private_student = Student.objects.create(
            user=self.third_user,
            full_name='Private User',
            email='private@example.com',
            profile_visibility=Student.ProfileVisibility.PRIVATE,
            is_active=True,
        )

        python_skill = Skill.objects.create(name='Python')
        StudentSkill.objects.create(student=self.student, skill=python_skill, level=StudentSkill.Level.ADVANCED)
        StudentSkill.objects.create(student=self.other_student, skill=python_skill, level=StudentSkill.Level.INTERMEDIATE)

    def test_profile_me_get_returns_extended_payload(self):
        self.client.force_login(self.user)
        resp = self.client.get('/api/v1/community/profiles/me/')
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertTrue(body['ok'])
        self.assertEqual(body['item']['id'], self.student.id)
        self.assertIn('links', body['item'])
        self.assertIn('interest_tags', body['item'])
        self.assertIn('profile_visibility', body['item'])

    def test_profile_me_patch_updates_fields(self):
        self.client.force_login(self.user)
        resp = self.client.patch(
            '/api/v1/community/profiles/me/',
            data=json.dumps(
                {
                    'bio': 'Backend engineer',
                    'location': 'Baku',
                    'looking_for_role': 'backend',
                    'availability_status': 'open',
                    'interest_tags': 'ai, ml, data',
                    'profile_visibility': 'community',
                    'github_url': 'https://github.com/example',
                }
            ),
            content_type='application/json',
        )
        self.assertEqual(resp.status_code, 200)
        self.student.refresh_from_db()
        self.assertEqual(self.student.bio, 'Backend engineer')
        self.assertEqual(self.student.location, 'Baku')
        self.assertEqual(self.student.looking_for_role, 'backend')
        self.assertEqual(self.student.interest_tags, 'ai,ml,data')
        self.assertEqual(self.student.github_url, 'https://github.com/example')
        self.assertTrue(bool(self.student.profile_embedding))
        self.assertIsNotNone(self.student.profile_embedding_updated_at)

    def test_profiles_list_hides_private_profiles(self):
        self.client.force_login(self.user)
        resp = self.client.get('/api/v1/community/profiles/?limit=20&offset=0')
        self.assertEqual(resp.status_code, 200)
        usernames = {item['username'] for item in resp.json()['items']}
        self.assertIn(self.user.username, usernames)
        self.assertIn(self.other_user.username, usernames)
        self.assertNotIn(self.third_user.username, usernames)

    def test_matches_endpoint_returns_ranked_candidates(self):
        self.student.looking_for_role = 'backend'
        self.student.availability_status = Student.AvailabilityStatus.OPEN
        self.student.interest_tags = 'ai'
        self.student.save(update_fields=['looking_for_role', 'availability_status', 'interest_tags'])

        self.client.force_login(self.user)
        resp = self.client.get('/api/v1/community/matches/?limit=10')
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertTrue(body['ok'])
        self.assertGreaterEqual(body['meta']['total'], 1)
        first = body['items'][0]
        self.assertEqual(first['username'], self.other_user.username)
        self.assertGreater(first['match_score'], 0)
        self.assertTrue(first['match_reasons'])

    @patch('warehouse.api_v1.is_matrix_enabled', return_value=True)
    @patch('warehouse.api_v1.invite_room_member', return_value={'ok': True})
    @patch('warehouse.api_v1.create_room', return_value={'room_id': '!dm_room:localhost'})
    @patch('warehouse.api_v1.ensure_matrix_user', return_value='@candidate_user:localhost')
    def test_matrix_dm_start_creates_conversation(
        self,
        mock_ensure_matrix_user,
        mock_create_room,
        mock_invite_room_member,
        mock_is_matrix_enabled,
    ):
        self.client.force_login(self.user)
        resp = self.client.post(
            '/api/v1/matrix/dm/start/',
            data=json.dumps({'target_user_id': self.other_user.id}),
            content_type='application/json',
        )
        self.assertEqual(resp.status_code, 201)
        body = resp.json()
        self.assertTrue(body['ok'])
        self.assertTrue(body['meta']['created'])
        self.assertEqual(body['item']['room_id'], '!dm_room:localhost')
        self.assertTrue(
            MatrixDirectConversation.objects.filter(
                matrix_room_id='!dm_room:localhost',
            ).exists()
        )
        mock_is_matrix_enabled.assert_called_once()
        mock_ensure_matrix_user.assert_called_once_with(self.other_user)
        mock_create_room.assert_called_once()
        mock_invite_room_member.assert_called_once()

    @patch('warehouse.api_v1.is_matrix_enabled', return_value=True)
    @patch('warehouse.api_v1.create_room')
    def test_matrix_dm_start_reuses_existing_pair(self, mock_create_room, _mock_is_matrix_enabled):
        MatrixDirectConversation.objects.create(
            user_low=self.user,
            user_high=self.other_user,
            matrix_room_id='!existing_dm:localhost',
            created_by=self.user,
        )
        self.client.force_login(self.user)
        resp = self.client.post(
            '/api/v1/matrix/dm/start/',
            data=json.dumps({'target_user_id': self.other_user.id}),
            content_type='application/json',
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body['item']['room_id'], '!existing_dm:localhost')
        self.assertFalse(body['meta']['created'])
        mock_create_room.assert_not_called()
