import json

from django.contrib.auth.models import Group, User
from django.test import TestCase

from warehouse.models import (
    CommunityChannel,
    CommunityPost,
    CommunityReport,
    ModerationActionLog,
    ModerationQueueItem,
    StudentSubmission,
)
from warehouse.permissions import ROLE_ADMIN, ROLE_STUDENT


class SubmissionModerationApiTests(TestCase):
    def setUp(self):
        self.student_group, _ = Group.objects.get_or_create(name=ROLE_STUDENT)
        self.admin_group, _ = Group.objects.get_or_create(name=ROLE_ADMIN)

        self.student_user = User.objects.create_user(
            username='submission_student',
            password='secret123',
            email='submission_student@example.com',
        )
        self.student_user.groups.add(self.student_group)

        self.other_student_user = User.objects.create_user(
            username='submission_other',
            password='secret123',
            email='submission_other@example.com',
        )
        self.other_student_user.groups.add(self.student_group)

        self.admin_user = User.objects.create_user(
            username='submission_admin',
            password='secret123',
            email='submission_admin@example.com',
        )
        self.admin_user.groups.add(self.admin_group)

    def test_student_can_create_submission_and_queue_item_is_created(self):
        self.client.force_login(self.student_user)
        response = self.client.post(
            '/api/v1/submissions/',
            data=json.dumps(
                {
                    'submission_type': 'news',
                    'title': 'Yeni xəbər draftı',
                    'summary': 'Qısa mətn',
                    'content': 'Ətraflı məzmun',
                    'category_name': 'Startup',
                }
            ),
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 201)
        body = response.json()
        self.assertTrue(body['ok'])
        self.assertEqual(body['item']['status'], StudentSubmission.Status.PENDING)
        submission_id = body['item']['id']

        queue_item = ModerationQueueItem.objects.filter(
            target_type=ModerationQueueItem.TargetType.STUDENT_SUBMISSION,
            target_id=submission_id,
        ).first()
        self.assertIsNotNone(queue_item)
        self.assertEqual(queue_item.status, ModerationQueueItem.Status.PENDING)
        self.assertTrue(ModerationActionLog.objects.filter(queue_item=queue_item, action='submit').exists())

    def test_admin_can_approve_submission_from_queue(self):
        submission = StudentSubmission.objects.create(
            submitted_by=self.student_user,
            submission_type=StudentSubmission.SubmissionType.EVENT,
            title='Event draft',
            summary='summary',
            content='content',
            status=StudentSubmission.Status.PENDING,
        )
        queue_item = ModerationQueueItem.objects.create(
            target_type=ModerationQueueItem.TargetType.STUDENT_SUBMISSION,
            target_id=submission.id,
            status=ModerationQueueItem.Status.PENDING,
            priority=60,
            reported_by=self.student_user,
        )

        self.client.force_login(self.admin_user)
        action_response = self.client.post(
            f'/api/v1/moderation/queue/{queue_item.id}/action/',
            data=json.dumps({'action': 'approve', 'reason_text': 'Uyğundur'}),
            content_type='application/json',
        )
        self.assertEqual(action_response.status_code, 200)
        queue_item.refresh_from_db()
        submission.refresh_from_db()
        self.assertEqual(queue_item.status, ModerationQueueItem.Status.APPROVED)
        self.assertEqual(submission.status, StudentSubmission.Status.APPROVED)
        self.assertEqual(submission.moderated_by_id, self.admin_user.id)
        self.assertTrue(
            ModerationActionLog.objects.filter(
                queue_item=queue_item,
                action='approve',
                to_status=ModerationQueueItem.Status.APPROVED,
            ).exists()
        )

    def test_student_can_report_post_and_duplicate_report_is_blocked(self):
        channel = CommunityChannel.objects.create(name='test-room', slug='test-room')
        post = CommunityPost.objects.create(
            author=self.other_student_user,
            channel=channel,
            content='Problemli post',
        )

        self.client.force_login(self.student_user)
        first_response = self.client.post(
            '/api/v1/community/reports/',
            data=json.dumps({'post_id': post.id, 'category': 'spam', 'reason_text': 'spam post'}),
            content_type='application/json',
        )
        self.assertEqual(first_response.status_code, 201)
        self.assertEqual(CommunityReport.objects.filter(post=post, reporter=self.student_user).count(), 1)
        self.assertTrue(
            ModerationQueueItem.objects.filter(
                target_type=ModerationQueueItem.TargetType.COMMUNITY_REPORT,
                target_id=CommunityReport.objects.get(post=post, reporter=self.student_user).id,
            ).exists()
        )

        duplicate_response = self.client.post(
            '/api/v1/community/reports/',
            data=json.dumps({'post_id': post.id, 'category': 'spam'}),
            content_type='application/json',
        )
        self.assertEqual(duplicate_response.status_code, 409)
