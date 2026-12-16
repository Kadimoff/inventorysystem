"""Product request review goes through ``warehouse.product_requests`` from every screen (T-16).

Before: the ``/teams/`` copy never notified the student and the ``/ideas/`` bulk
action used ``queryset.update()`` (no notices, no per-row audit).
"""

from decimal import Decimal

from django.contrib.auth.models import Group, User
from django.test import TestCase

from warehouse.models import AuditLog, InventoryBalance, Location, Notification, Product, ProductRequest, ProductRequestItem


class ProductRequestReviewTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user('pr-admin', password='x')
        self.admin.groups.add(Group.objects.get_or_create(name='Admin')[0])
        student_group = Group.objects.get_or_create(name='Tələbə')[0]
        self.students = []
        for name in ('aysel', 'murad'):
            user = User.objects.create_user(name, password='x')
            user.groups.add(student_group)
            self.students.append(user)
        self.row = ProductRequest.objects.create(requested_by=self.students[0])
        self.client.force_login(self.admin)

    def _notices(self, user=None):
        return Notification.objects.filter(recipient=user or self.students[0], notification_type='product_request')

    def _single(self, page, status, note='', pk=None):
        return self.client.post(f'/{page}/', {
            'action': 'update_product_request_status',
            'product_request_id': pk if pk is not None else self.row.pk,
            'product_request_status': status,
            'product_request_review_note': note,
        })

    def test_teams_page_change_now_tells_the_student(self):
        response = self._single('teams', ProductRequest.Status.APPROVED, 'Anbardan götürün')
        self.assertIn('/teams/?status=product_request_updated', response.url)
        notice = self._notices().get()
        self.assertIn('Təsdiqləndi', notice.message)
        self.assertIn('Anbardan götürün', notice.message)
        self.assertEqual(notice.action_url, '/portal/resources')

    def test_resave_without_change_does_not_notify_twice(self):
        self._single('ideas', ProductRequest.Status.REJECTED, 'Stok yoxdur')
        self._single('ideas', ProductRequest.Status.REJECTED, 'Stok yoxdur')
        self.assertEqual(self._notices().count(), 1)
        self.assertEqual(AuditLog.objects.filter(action='product.request.status_update').count(), 2)

    def test_back_to_pending_clears_the_review(self):
        self._single('ideas', ProductRequest.Status.APPROVED, 'Oldu')
        self._single('ideas', ProductRequest.Status.PENDING, 'nəzərə alınmır')
        self.row.refresh_from_db()
        self.assertEqual(self.row.status, ProductRequest.Status.PENDING)
        self.assertIsNone(self.row.reviewed_by)
        self.assertIsNone(self.row.reviewed_at)
        self.assertEqual(self.row.review_note, '')
        self.assertEqual(self._notices().count(), 2)

    def test_bad_ids_and_statuses_redirect_instead_of_failing(self):
        for pk in ('abc', '999999'):
            self.assertIn('status=product_request_missing', self._single('ideas', 'approved', pk=pk).url, pk)
            self.assertIn('status=product_request_missing', self._single('teams', 'approved', pk=pk).url, pk)
        self.assertIn('status=product_request_status_invalid', self._single('ideas', 'shipped').url)
        self.row.refresh_from_db()
        self.assertEqual(self.row.status, ProductRequest.Status.PENDING)

    def test_bulk_status_tells_each_student_and_audits_each_row(self):
        second = ProductRequest.objects.create(requested_by=self.students[1])
        response = self.client.post('/ideas/', {
            'action': 'bulk_product_requests',
            'bulk_product_action': 'status',
            'bulk_product_status': ProductRequest.Status.APPROVED,
            'bulk_product_review_note': 'Toplu təsdiq',
            'product_request_ids': [str(self.row.pk), str(second.pk)],
        })
        self.assertIn('/ideas/?status=product_request_bulk_updated', response.url)
        for row, user in ((self.row, self.students[0]), (second, self.students[1])):
            row.refresh_from_db()
            self.assertEqual(row.status, ProductRequest.Status.APPROVED)
            self.assertEqual(row.reviewed_by, self.admin)
            self.assertEqual(row.review_note, 'Toplu təsdiq')
            self.assertEqual(self._notices(user).count(), 1)
        self.assertEqual(AuditLog.objects.filter(action='product.request.status_update').count(), 2)
        bulk = AuditLog.objects.get(action='product.request.bulk_status_update')
        self.assertEqual(bulk.changes['changes']['updated_count'], 2)

    def test_approval_does_not_move_stock(self):
        location = Location.objects.create(name='Əsas Anbar')
        product = Product.objects.create(sku='PR-1', name='Arduino', unit='ədəd', price=Decimal('5'))
        balance = InventoryBalance.objects.create(product=product, location=location, quantity=Decimal('10'))
        ProductRequestItem.objects.create(request=self.row, product=product, product_name=product.name, sku='PR-1', quantity=3)
        self._single('ideas', ProductRequest.Status.APPROVED)
        balance.refresh_from_db()
        self.assertEqual(balance.quantity, Decimal('10'))
