from decimal import Decimal

from django.contrib.auth.models import Group, User
from django.test import TestCase

from warehouse.models import (
    InventoryBalance,
    Location,
    Product,
    ProductRequest,
    ProductRequestItem,
    RegistrationRequest,
    TeamRequest,
)


class ProductRequestsIdeasViewTests(TestCase):
    def setUp(self):
        self.location = Location.objects.create(name='Əsas Anbar')
        self.product = Product.objects.create(
            sku='TEAM-REQ-1',
            name='View Product',
            unit='ədəd',
            price=Decimal('10.00'),
        )
        InventoryBalance.objects.create(product=self.product, location=self.location, quantity=Decimal('25'))
        self.admin_group, _ = Group.objects.get_or_create(name='Admin')
        self.student_group, _ = Group.objects.get_or_create(name='Tələbə')

    def _user(self, username, group):
        user = User.objects.create_user(username=username, password='pass1234')
        user.groups.add(group)
        return user

    def test_admin_sees_request_sections_on_ideas_page(self):
        requester = self._user('requester_ideas_view', self.student_group)
        admin = self._user('admin_ideas_view', self.admin_group)
        TeamRequest.objects.create(
            name='g5',
            startup_names='ollama',
            student_names=['heyder a', 'kif'],
            requested_by=requester,
            status=TeamRequest.Status.PENDING,
        )
        product_request = ProductRequest.objects.create(requested_by=requester, status=ProductRequest.Status.PENDING)
        ProductRequestItem.objects.create(
            request=product_request,
            product=self.product,
            product_name=self.product.name,
            sku=self.product.sku,
            quantity=3,
        )

        self.client.force_login(admin)
        resp = self.client.get('/ideas/')
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Sorğular')
        self.assertContains(resp, 'Komanda Sorğuları')
        self.assertContains(resp, 'Məhsul Sorğuları')
        self.assertContains(resp, 'Qeydiyyat Sorğuları')
        self.assertContains(resp, 'Bax')
        self.assertContains(resp, 'SKU: TEAM-REQ-1')
        self.assertContains(resp, 'Say: 3')
        self.assertContains(resp, 'Yadda saxla')

    def test_admin_can_update_product_request_status_from_ideas_page(self):
        requester = self._user('requester_ideas_status_update', self.student_group)
        admin = self._user('admin_ideas_status_update', self.admin_group)
        request_obj = ProductRequest.objects.create(requested_by=requester, status=ProductRequest.Status.PENDING)

        self.client.force_login(admin)
        resp = self.client.post(
            '/ideas/',
            data={
                'action': 'update_product_request_status',
                'product_request_id': request_obj.id,
                'product_request_status': ProductRequest.Status.APPROVED,
                'product_request_review_note': 'Uyğun hesab edildi',
            },
        )
        self.assertEqual(resp.status_code, 302)
        self.assertIn('/ideas/?status=product_request_updated', resp.url)

        request_obj.refresh_from_db()
        self.assertEqual(request_obj.status, ProductRequest.Status.APPROVED)
        self.assertEqual(request_obj.review_note, 'Uyğun hesab edildi')
        self.assertEqual(request_obj.reviewed_by, admin)
        self.assertIsNotNone(request_obj.reviewed_at)

    def test_teams_page_no_longer_shows_request_sections(self):
        admin = self._user('admin_teams_without_requests', self.admin_group)
        self.client.force_login(admin)
        resp = self.client.get('/teams/')
        self.assertEqual(resp.status_code, 200)
        self.assertNotContains(resp, 'Komanda Sorğuları')
        self.assertNotContains(resp, 'Məhsul Sorğuları')

    def test_non_admin_does_not_see_request_sections_on_ideas_page(self):
        student = self._user('student_ideas_view', self.student_group)
        self.client.force_login(student)
        resp = self.client.get('/ideas/')
        self.assertEqual(resp.status_code, 200)
        self.assertNotContains(resp, 'Komanda Sorğuları')
        self.assertNotContains(resp, 'Məhsul Sorğuları')
        self.assertNotContains(resp, 'Qeydiyyat Sorğuları')

    def test_admin_can_bulk_delete_product_requests(self):
        requester = self._user('requester_bulk_delete', self.student_group)
        admin = self._user('admin_bulk_delete', self.admin_group)
        first = ProductRequest.objects.create(requested_by=requester, status=ProductRequest.Status.PENDING)
        second = ProductRequest.objects.create(requested_by=requester, status=ProductRequest.Status.PENDING)

        self.client.force_login(admin)
        resp = self.client.post(
            '/ideas/',
            data={
                'action': 'bulk_product_requests',
                'bulk_product_action': 'delete',
                'product_request_ids': [str(first.id), str(second.id)],
            },
        )
        self.assertEqual(resp.status_code, 302)
        self.assertIn('/ideas/?status=product_request_bulk_deleted', resp.url)
        self.assertFalse(ProductRequest.objects.filter(id__in=[first.id, second.id]).exists())

    def test_admin_can_bulk_update_registration_request_status(self):
        admin = self._user('admin_bulk_reg_status', self.admin_group)
        first = RegistrationRequest.objects.create(
            first_name='Aysel',
            last_name='N.',
            father_name='Ata',
            student_card_number='REG-100',
            status=RegistrationRequest.Status.PENDING,
        )
        second = RegistrationRequest.objects.create(
            first_name='Murad',
            last_name='Q.',
            father_name='Ata',
            student_card_number='REG-101',
            status=RegistrationRequest.Status.PENDING,
        )

        self.client.force_login(admin)
        resp = self.client.post(
            '/ideas/',
            data={
                'action': 'bulk_registration_requests',
                'bulk_registration_action': 'status',
                'bulk_registration_status': RegistrationRequest.Status.APPROVED,
                'bulk_registration_review_note': 'Toplu təsdiq',
                'registration_request_ids': [str(first.id), str(second.id)],
            },
        )
        self.assertEqual(resp.status_code, 302)
        self.assertIn('/ideas/?status=registration_request_bulk_updated', resp.url)

        first.refresh_from_db()
        second.refresh_from_db()
        self.assertEqual(first.status, RegistrationRequest.Status.APPROVED)
        self.assertEqual(second.status, RegistrationRequest.Status.APPROVED)
        self.assertEqual(first.reviewed_by_id, admin.id)
        self.assertEqual(second.review_note, 'Toplu təsdiq')
