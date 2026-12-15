import json
from io import BytesIO

from django.contrib.auth.models import Group, User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from PIL import Image

from warehouse.models import MediaAsset
from warehouse.permissions import ROLE_ADMIN, ROLE_STUDENT


def _make_png(name='media.png', size=(640, 360), color=(10, 130, 210)):
    image = Image.new('RGB', size, color)
    output = BytesIO()
    image.save(output, format='PNG')
    output.seek(0)
    return SimpleUploadedFile(name, output.read(), content_type='image/png')


class ApiMediaCmsTests(TestCase):
    def setUp(self):
        student_group, _ = Group.objects.get_or_create(name=ROLE_STUDENT)
        admin_group, _ = Group.objects.get_or_create(name=ROLE_ADMIN)

        self.student_user = User.objects.create_user(
            username='media_student',
            password='secret123',
            email='media_student@example.com',
        )
        self.student_user.groups.add(student_group)

        self.admin_user = User.objects.create_user(
            username='media_admin',
            password='secret123',
            email='media_admin@example.com',
        )
        self.admin_user.groups.add(admin_group)
        self.admin_user.is_superuser = True
        self.admin_user.is_staff = True
        self.admin_user.save(update_fields=['is_superuser', 'is_staff'])

    def test_student_cannot_access_cms_media(self):
        self.client.force_login(self.student_user)
        response = self.client.get('/api/v1/cms/media/')
        self.assertEqual(response.status_code, 403)
        self.assertFalse(response.json()['ok'])

    def test_admin_can_create_patch_and_delete_media(self):
        self.client.force_login(self.admin_user)
        create_response = self.client.post(
            '/api/v1/cms/media/',
            data={
                'title': 'Header image',
                'alt_text': 'Startup event image',
                'caption': 'Main stage',
                'media_type': 'image',
                'is_active': '1',
                'file': _make_png(),
            },
        )
        self.assertEqual(create_response.status_code, 201)
        create_body = create_response.json()
        self.assertTrue(create_body['ok'])
        asset_id = create_body['item']['id']
        self.assertTrue(create_body['item']['file_url'])

        patch_response = self.client.patch(
            f'/api/v1/cms/media/{asset_id}/',
            data=json.dumps({'title': 'Header image v2', 'is_active': False}),
            content_type='application/json',
        )
        self.assertEqual(patch_response.status_code, 200)
        patch_body = patch_response.json()
        self.assertEqual(patch_body['item']['title'], 'Header image v2')
        self.assertFalse(patch_body['item']['is_active'])

        public_response = self.client.get('/api/v1/media/?limit=10&offset=0')
        self.assertEqual(public_response.status_code, 200)
        public_body = public_response.json()
        self.assertEqual(public_body['meta']['total'], 0)

        delete_response = self.client.delete(f'/api/v1/cms/media/{asset_id}/')
        self.assertEqual(delete_response.status_code, 200)
        self.assertFalse(MediaAsset.objects.filter(pk=asset_id).exists())
