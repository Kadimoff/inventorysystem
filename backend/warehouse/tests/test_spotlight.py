from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from warehouse.models import AuditLog, HomeSpotlight


@override_settings(API_RATE_LIMIT_PER_MINUTE=0)
class SpotlightAdminTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.admin = User.objects.create_superuser('root-spot', 'root@example.com', 'x-pass-123')
        self.client.force_login(self.admin)

    def _post(self, url, **overrides):
        data = {'eyebrow': 'TEKNOFEST', 'title': 'TEKNOFEST-ə hazırlaş', 'summary': 'Qısa',
                'content': '', 'link_label': 'Rezerv et', 'link_url': '/rezervasiya', 'is_active': 'on'}
        data.update(overrides)
        return self.client.post(url, data)

    def test_create_shows_it_on_the_home_page_and_hides_the_others(self):
        old = HomeSpotlight.objects.create(title='Köhnə', is_active=True)
        response = self._post('/content-admin/spotlight/new/')
        self.assertRedirects(response, '/content-admin/?tab=spotlight&status=created', fetch_redirect_response=False)
        new = HomeSpotlight.objects.get(title='TEKNOFEST-ə hazırlaş')
        old.refresh_from_db()
        self.assertTrue(new.is_active)
        self.assertFalse(old.is_active)
        self.assertEqual(new.updated_by, self.admin)
        self.assertTrue(AuditLog.objects.filter(action='spotlight.create').exists())
        data = self.client.get('/api/v2/public/bootstrap/').json()['data']['spotlight']
        self.assertEqual((data['eyebrow'], data['link_label'], data['link_url']), ('TEKNOFEST', 'Rezerv et', '/rezervasiya'))

    def test_edit_and_list(self):
        item = HomeSpotlight.objects.create(title='Köhnə başlıq')
        response = self._post(f'/content-admin/spotlight/{item.pk}/edit/', title='Yeni başlıq')
        self.assertEqual(response.status_code, 302)
        item.refresh_from_db()
        self.assertEqual(item.title, 'Yeni başlıq')
        page = self.client.get('/content-admin/?tab=spotlight&status=updated')
        self.assertContains(page, 'Yeni başlıq')
        self.assertContains(page, f'/content-admin/spotlight/{item.pk}/edit/')
        self.assertContains(page, 'Spotlight yeniləndi.')

    def test_unsafe_links_are_refused(self):
        for url in ('javascript:alert(1)', '//evil.example', 'http://plain.example', 'https://'):
            response = self._post('/content-admin/spotlight/new/', link_url=url)
            self.assertEqual(response.status_code, 200, url)
            self.assertIn('link_url', response.context['form'].errors, url)
        self.assertEqual(self._post('/content-admin/spotlight/new/', link_url='https://teknofest.org').status_code, 302)
        self.assertEqual(HomeSpotlight.objects.count(), 1)

    def test_label_needs_a_link(self):
        response = self._post('/content-admin/spotlight/new/', link_url='')
        self.assertIn('link_url', response.context['form'].errors)

    def test_delete(self):
        item = HomeSpotlight.objects.create(title='Silinəcək')
        response = self.client.post(f'/content-admin/spotlight/{item.pk}/delete/')
        self.assertEqual(response.status_code, 302)
        self.assertFalse(HomeSpotlight.objects.exists())
        self.assertIsNone(self.client.get('/api/v2/public/bootstrap/').json()['data']['spotlight'])

    def test_staff_without_superuser_is_refused(self):
        User = get_user_model()
        staff = User.objects.create_user('staff-spot', 'staff@example.com', 'x-pass-123', is_staff=True)
        self.client.force_login(staff)
        self.assertEqual(self.client.get('/content-admin/spotlight/new/').status_code, 403)
        self.assertEqual(self._post('/content-admin/spotlight/new/').status_code, 403)
        self.assertFalse(HomeSpotlight.objects.exists())
