import json
from unittest.mock import patch

from django.contrib.auth.models import Group, User
from django.contrib.auth.hashers import check_password
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db.utils import OperationalError
from django.test import TestCase

from warehouse.models import (
    CommunityChannel,
    CommunityDirectMessage,
    CommunityMentionNotification,
    CommunityPost,
    HomeSpotlight,
    Skill,
    Student,
    StudentSkill,
    Team,
)
from warehouse.permissions import ROLE_ADMIN, ROLE_STUDENT


class CommunityApiTests(TestCase):
    def setUp(self):
        self.student_group, _ = Group.objects.get_or_create(name=ROLE_STUDENT)
        self.admin_group, _ = Group.objects.get_or_create(name=ROLE_ADMIN)
        self.user = User.objects.create_user(
            username='community_user',
            password='secret123',
            email='community@example.com',
            first_name='Leyla',
            last_name='Q.',
        )
        self.user.groups.add(self.student_group)
        self.student = Student.objects.create(
            full_name='Leyla Qasımova',
            email='community@example.com',
            faculty='IT',
            is_active=True,
        )
        self.skill = Skill.objects.create(name='Python')
        StudentSkill.objects.create(student=self.student, skill=self.skill, level=StudentSkill.Level.ADVANCED)

        self.other_user = User.objects.create_user(
            username='community_other',
            password='secret123',
            email='other@example.com',
        )
        self.other_user.groups.add(self.student_group)
        self.other_student = Student.objects.create(
            full_name='Nigar Əliyeva',
            email='other@example.com',
            is_active=True,
        )
        self.admin_user = User.objects.create_user(
            username='community_admin',
            password='secret123',
            email='admin@example.com',
        )
        self.admin_user.groups.add(self.admin_group)
        self.super_admin_user = User.objects.create_superuser(
            username='community_super_admin',
            password='secret123',
            email='superadmin@example.com',
        )

    def test_students_endpoint_returns_profiles_with_skills(self):
        self.client.force_login(self.user)
        resp = self.client.get('/api/v1/community/students/?limit=20&offset=0')
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertTrue(body['ok'])
        self.assertGreaterEqual(body['meta']['total'], 2)
        first_row = body['items'][0]
        self.assertIn('full_name', first_row)
        self.assertIn('skills', first_row)

    def test_forum_post_create_and_list(self):
        self.client.force_login(self.user)
        channel_resp = self.client.post(
            '/api/v1/community/channels/',
            data=json.dumps({'name': 'help-room', 'description': 'Qrup kömək otağı'}),
            content_type='application/json',
        )
        self.assertEqual(channel_resp.status_code, 201)
        channel_id = channel_resp.json()['item']['id']

        create_resp = self.client.post(
            '/api/v1/community/forum-posts/',
            data=json.dumps({'content': 'Salam komanda!', 'channel_id': channel_id, 'topic_key': 'ai'}),
            content_type='application/json',
        )
        self.assertEqual(create_resp.status_code, 201)
        item = create_resp.json()['item']
        self.assertEqual(item['content'], 'Salam komanda!')
        self.assertEqual(item['topic_key'], 'ai')
        self.assertEqual(item['author']['username'], self.user.username)

        reply_resp = self.client.post(
            '/api/v1/community/forum-posts/',
            data=json.dumps({'content': 'Xoş gördük', 'parent_id': item['id'], 'channel_id': channel_id}),
            content_type='application/json',
        )
        self.assertEqual(reply_resp.status_code, 201)
        self.assertEqual(CommunityPost.objects.count(), 2)

        list_resp = self.client.get(f'/api/v1/community/forum-posts/?limit=20&offset=0&channel_id={channel_id}')
        self.assertEqual(list_resp.status_code, 200)
        rows = list_resp.json()['items']
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['content'], 'Salam komanda!')
        self.assertEqual(len(rows[0]['replies']), 1)
        self.assertEqual(rows[0]['topic_key'], 'ai')

    def test_forum_topics_endpoint_and_topic_filter(self):
        self.client.force_login(self.user)
        channel_resp = self.client.post(
            '/api/v1/community/channels/',
            data=json.dumps({'name': 'topic-room'}),
            content_type='application/json',
        )
        self.assertEqual(channel_resp.status_code, 201)
        channel_id = channel_resp.json()['item']['id']
        self.client.post(
            '/api/v1/community/forum-posts/',
            data=json.dumps({'content': 'AI workshop', 'channel_id': channel_id, 'topic_key': 'ai'}),
            content_type='application/json',
        )
        self.client.post(
            '/api/v1/community/forum-posts/',
            data=json.dumps({'content': 'Frontend tips', 'channel_id': channel_id, 'topic_key': 'frontend'}),
            content_type='application/json',
        )

        topics_resp = self.client.get(f'/api/v1/community/topics/?channel_id={channel_id}')
        self.assertEqual(topics_resp.status_code, 200)
        topics = {item['key']: item['count'] for item in topics_resp.json()['items']}
        self.assertEqual(topics['all'], 2)
        self.assertEqual(topics['ai'], 1)
        self.assertEqual(topics['frontend'], 1)

        filtered_resp = self.client.get(
            f'/api/v1/community/forum-posts/?limit=20&offset=0&channel_id={channel_id}&topic=ai'
        )
        self.assertEqual(filtered_resp.status_code, 200)
        items = filtered_resp.json()['items']
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]['topic_key'], 'ai')

        invalid_resp = self.client.get(
            f'/api/v1/community/forum-posts/?limit=20&offset=0&channel_id={channel_id}&topic=invalid'
        )
        self.assertEqual(invalid_resp.status_code, 400)

    def test_direct_messages_create_and_list(self):
        self.client.force_login(self.user)
        create_resp = self.client.post(
            '/api/v1/community/direct-messages/',
            data=json.dumps({'recipient_user_id': self.other_user.id, 'content': 'Salam Nigar'}),
            content_type='application/json',
        )
        self.assertEqual(create_resp.status_code, 201)
        self.assertEqual(CommunityDirectMessage.objects.count(), 1)

        self.client.force_login(self.other_user)
        list_resp = self.client.get(f'/api/v1/community/direct-messages/?with_user_id={self.user.id}&limit=20&offset=0')
        self.assertEqual(list_resp.status_code, 200)
        body = list_resp.json()
        self.assertTrue(body['ok'])
        self.assertEqual(body['meta']['total'], 1)
        self.assertEqual(body['items'][0]['content'], 'Salam Nigar')

    def test_channels_endpoint_returns_default_general(self):
        self.client.force_login(self.user)
        resp = self.client.get('/api/v1/community/channels/')
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertTrue(body['ok'])
        slugs = {row['slug'] for row in body['items']}
        self.assertIn('general', slugs)

    def test_forum_post_create_with_image_upload(self):
        self.client.force_login(self.user)
        image = SimpleUploadedFile('test.png', b'fake-image-data', content_type='image/png')
        create_resp = self.client.post(
            '/api/v1/community/forum-posts/',
            data={'content': 'Şəkilli post', 'image': image},
        )
        self.assertEqual(create_resp.status_code, 201)
        body = create_resp.json()
        self.assertTrue(body['ok'])
        self.assertIn('image_url', body['item'])

    def test_community_presence_heartbeat_sets_student_online(self):
        self.client.force_login(self.user)
        heartbeat_resp = self.client.post('/api/v1/community/presence/heartbeat/')
        self.assertEqual(heartbeat_resp.status_code, 200)
        self.assertTrue(heartbeat_resp.json()['item']['is_online'])

        students_resp = self.client.get('/api/v1/community/students/?limit=20&offset=0')
        self.assertEqual(students_resp.status_code, 200)
        items = students_resp.json()['items']
        current = next((row for row in items if row['id'] == self.student.id), None)
        self.assertIsNotNone(current)
        self.assertTrue(current['is_online'])

    def test_admin_presence_heartbeat_works_without_student_profile(self):
        self.client.force_login(self.admin_user)
        heartbeat_resp = self.client.post('/api/v1/community/presence/heartbeat/')
        self.assertEqual(heartbeat_resp.status_code, 200)
        body = heartbeat_resp.json()
        self.assertTrue(body['ok'])
        self.assertEqual(body['item']['user_id'], self.admin_user.id)
        self.assertIsNone(body['item']['student_id'])

    def test_home_spotlight_returns_media_text_and_members_with_admin(self):
        spotlight = HomeSpotlight.objects.create(
            title='Platforma Spotlight',
            summary='Qısa mətn',
            content='Bu hissə backenddən gəlir.',
            is_active=True,
            updated_by=self.admin_user,
        )
        self.client.force_login(self.user)
        response = self.client.get('/api/v1/home/spotlight/?limit=20')
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body['ok'])
        self.assertEqual(body['item']['id'], spotlight.id)
        self.assertEqual(body['item']['title'], 'Platforma Spotlight')
        self.assertIn('members', body)
        roles = {row['role'] for row in body['members']}
        self.assertIn('Admin', roles)
        self.assertIn('Tələbə', roles)
        self.assertTrue(any(row['member_type'] == 'admin' for row in body['members']))
        super_admin_row = next((row for row in body['members'] if row.get('user_id') == self.super_admin_user.id), None)
        self.assertIsNotNone(super_admin_row)
        self.assertTrue(super_admin_row.get('is_super_admin'))

    def test_home_spotlight_falls_back_when_model_table_not_ready(self):
        self.client.force_login(self.user)
        with patch('warehouse.api_v1.HomeSpotlight.objects.filter', side_effect=OperationalError('missing table')):
            response = self.client.get('/api/v1/home/spotlight/?limit=20')
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body['ok'])
        self.assertEqual(body['item']['title'], 'ASOIU Startup Hub')

    def test_forum_post_delete_allowed_for_owner_or_admin(self):
        self.client.force_login(self.user)
        create_resp = self.client.post(
            '/api/v1/community/forum-posts/',
            data=json.dumps({'content': 'Silinəcək post'}),
            content_type='application/json',
        )
        self.assertEqual(create_resp.status_code, 201)
        post_id = create_resp.json()['item']['id']

        self.client.force_login(self.other_user)
        denied_resp = self.client.delete(f'/api/v1/community/forum-posts/{post_id}/')
        self.assertEqual(denied_resp.status_code, 403)
        self.assertTrue(CommunityPost.objects.filter(pk=post_id).exists())

        self.client.force_login(self.admin_user)
        admin_delete_resp = self.client.delete(f'/api/v1/community/forum-posts/{post_id}/')
        self.assertEqual(admin_delete_resp.status_code, 200)
        self.assertFalse(CommunityPost.objects.filter(pk=post_id).exists())

    def test_admin_can_patch_and_delete_channel(self):
        self.client.force_login(self.user)
        create_resp = self.client.post(
            '/api/v1/community/channels/',
            data=json.dumps({'name': 'channel-alpha', 'description': 'ilk kanal'}),
            content_type='application/json',
        )
        self.assertEqual(create_resp.status_code, 201)
        channel_id = create_resp.json()['item']['id']

        self.client.force_login(self.admin_user)
        patch_resp = self.client.patch(
            f'/api/v1/community/channels/{channel_id}/',
            data=json.dumps({'name': 'channel-renamed', 'description': 'yeniləndi'}),
            content_type='application/json',
        )
        self.assertEqual(patch_resp.status_code, 200)
        self.assertEqual(patch_resp.json()['item']['name'], 'channel-renamed')
        self.assertTrue(CommunityChannel.objects.filter(pk=channel_id, name='channel-renamed').exists())

        delete_resp = self.client.delete(f'/api/v1/community/channels/{channel_id}/')
        self.assertEqual(delete_resp.status_code, 200)
        self.assertFalse(CommunityChannel.objects.filter(pk=channel_id).exists())

    def test_student_cannot_patch_or_delete_channel(self):
        channel = CommunityChannel.objects.create(name='locked-channel', slug='locked-channel', is_active=True)
        self.client.force_login(self.user)
        patch_resp = self.client.patch(
            f'/api/v1/community/channels/{channel.id}/',
            data=json.dumps({'name': 'hacked'}),
            content_type='application/json',
        )
        self.assertEqual(patch_resp.status_code, 403)

        delete_resp = self.client.delete(f'/api/v1/community/channels/{channel.id}/')
        self.assertEqual(delete_resp.status_code, 403)
        self.assertTrue(CommunityChannel.objects.filter(pk=channel.id).exists())

    def test_forum_mentions_create_notification_and_can_mark_read(self):
        self.client.force_login(self.user)
        create_resp = self.client.post(
            '/api/v1/community/forum-posts/',
            data=json.dumps({'content': 'Salam @community_other və @community_admin!'}),
            content_type='application/json',
        )
        self.assertEqual(create_resp.status_code, 201)
        self.assertEqual(CommunityMentionNotification.objects.count(), 2)
        mention_usernames = {item['username'] for item in create_resp.json()['item']['mentions']}
        self.assertIn('community_other', mention_usernames)
        self.assertIn('community_admin', mention_usernames)

        self.client.force_login(self.other_user)
        mentions_resp = self.client.get('/api/v1/community/mentions/?limit=20&offset=0')
        self.assertEqual(mentions_resp.status_code, 200)
        mentions_body = mentions_resp.json()
        self.assertTrue(mentions_body['ok'])
        self.assertEqual(mentions_body['meta']['unread_total'], 1)
        self.assertEqual(mentions_body['meta']['total'], 1)
        self.assertEqual(mentions_body['items'][0]['author']['username'], self.user.username)

        read_resp = self.client.post('/api/v1/community/mentions/read-all/')
        self.assertEqual(read_resp.status_code, 200)
        self.assertEqual(read_resp.json()['item']['marked_read'], 1)
        unread_count = CommunityMentionNotification.objects.filter(mentioned_user=self.other_user, is_read=False).count()
        self.assertEqual(unread_count, 0)

    def test_locked_channel_requires_access_code_but_admin_bypasses(self):
        self.client.force_login(self.user)
        channel_resp = self.client.post(
            '/api/v1/community/channels/',
            data=json.dumps({'name': 'secure-room', 'access_code': 'abcd1234'}),
            content_type='application/json',
        )
        self.assertEqual(channel_resp.status_code, 201)
        channel = CommunityChannel.objects.get(pk=channel_resp.json()['item']['id'])
        self.assertTrue(bool(channel.access_code_hash))
        self.assertNotEqual(channel.access_code_hash, 'abcd1234')
        self.assertTrue(check_password('abcd1234', channel.access_code_hash))
        self.assertTrue(channel_resp.json()['item']['is_locked'])

        denied_post = self.client.post(
            '/api/v1/community/forum-posts/',
            data=json.dumps({'content': 'kodsuz yazıram', 'channel_id': channel.id}),
            content_type='application/json',
        )
        self.assertEqual(denied_post.status_code, 403)
        self.assertEqual(denied_post.json()['error']['code'], 'channel_access_denied')

        allowed_post = self.client.post(
            '/api/v1/community/forum-posts/',
            data=json.dumps({'content': 'kodla yazıram', 'channel_id': channel.id, 'channel_access_code': 'abcd1234'}),
            content_type='application/json',
        )
        self.assertEqual(allowed_post.status_code, 201)

        denied_list = self.client.get(f'/api/v1/community/forum-posts/?limit=20&offset=0&channel_id={channel.id}')
        self.assertEqual(denied_list.status_code, 403)

        ok_list = self.client.get(
            f'/api/v1/community/forum-posts/?limit=20&offset=0&channel_id={channel.id}&channel_access_code=abcd1234'
        )
        self.assertEqual(ok_list.status_code, 200)
        self.assertEqual(ok_list.json()['meta']['total'], 1)

        self.client.force_login(self.admin_user)
        admin_list = self.client.get(f'/api/v1/community/forum-posts/?limit=20&offset=0&channel_id={channel.id}')
        self.assertEqual(admin_list.status_code, 200)
        admin_topics = self.client.get(f'/api/v1/community/topics/?channel_id={channel.id}')
        self.assertEqual(admin_topics.status_code, 200)

    def test_admin_can_create_community_team(self):
        self.client.force_login(self.user)
        denied_resp = self.client.post(
            '/api/v1/community/teams/',
            data=json.dumps({'name': 'Alpha Team'}),
            content_type='application/json',
        )
        self.assertEqual(denied_resp.status_code, 403)

        self.client.force_login(self.admin_user)
        create_resp = self.client.post(
            '/api/v1/community/teams/',
            data=json.dumps(
                {
                    'name': 'Alpha Team',
                    'description': 'İlk komanda',
                    'startup_names': 'Nova, Orbit',
                    'score_percent': 75,
                }
            ),
            content_type='application/json',
        )
        self.assertEqual(create_resp.status_code, 201)
        self.assertTrue(Team.objects.filter(name='Alpha Team').exists())

        list_resp = self.client.get('/api/v1/community/teams/?limit=20&offset=0')
        self.assertEqual(list_resp.status_code, 200)
        self.assertTrue(any(item['name'] == 'Alpha Team' for item in list_resp.json()['items']))
