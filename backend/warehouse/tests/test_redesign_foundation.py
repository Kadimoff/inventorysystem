from decimal import Decimal
from io import StringIO
from unittest.mock import patch

from django.contrib.auth.models import Group, User
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from rest_framework_simplejwt.tokens import AccessToken

from warehouse.models import (
    Category, Idea, IdeaStageHistory, IncubationProgram, InventoryNumberSequence,
    Product, ProgramApplication, Student, StudentRole, Team, TeamMembership,
)
from warehouse.permissions import ROLE_ADMIN, ROLE_STUDENT
from warehouse.services import set_balance
from warehouse.models import Location


class InventoryCodeTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_superuser('root', 'root@example.com', 'pass')
        self.client.force_login(self.user)

    def test_inventory_code_is_monotonic_and_sku_is_untouched(self):
        start = InventoryNumberSequence.objects.get(pk=1).next_value
        first = Product.objects.create(sku='custom-sku', name='Birinci')
        first.delete()
        second = Product.objects.create(sku='another-sku', name='İkinci')
        self.assertEqual(first.inventory_code, f'i-{start:05d}')
        self.assertEqual(second.inventory_code, f'i-{start + 1:05d}')
        self.assertEqual(second.sku, 'another-sku')

    def test_code_route_requires_login_and_qr_contains_canonical_url(self):
        product = Product.objects.create(sku='QR-1', name='QR məhsulu')
        self.client.logout()
        response = self.client.get(f'/products/{product.inventory_code}/')
        self.assertEqual(response.status_code, 302)
        self.client.force_login(self.user)
        with patch('qrcode.make') as make:
            make.return_value.save.side_effect = lambda buffer, format: buffer.write(b'png')
            response = self.client.get(f'/products/{product.pk}/qr/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(make.call_args.args[0], f'http://testserver/products/{product.inventory_code}/')

    def test_api_payload_exposes_inventory_contract(self):
        product = Product.objects.create(sku='API-1', name='API məhsulu', tracking_mode=Product.TrackingMode.DEVICE)
        portal_user = User.objects.create_user('portal_contract', password='pass')
        Student.objects.create(
            user=portal_user, full_name='Portal Tələbə', account_status=Student.AccountStatus.APPROVED,
        )
        response = self.client.get(
            f'/api/v2/products/?q={product.inventory_code}',
            HTTP_AUTHORIZATION=f'Bearer {AccessToken.for_user(portal_user)}',
        )
        self.assertEqual(response.status_code, 200, response.content)
        payload = response.json()['data'][0]
        self.assertEqual(payload['inventory_code'], product.inventory_code)
        self.assertEqual(payload['tracking_mode'], 'device')

    def test_device_stock_rejects_fractional_quantity(self):
        product = Product.objects.create(sku='DEV-1', name='Cihaz', tracking_mode=Product.TrackingMode.DEVICE)
        location = Location.objects.create(name='Test anbar')
        with self.assertRaisesMessage(Exception, 'tam ədəd'):
            set_balance(product=product, location=location, new_quantity=Decimal('1.5'))


class CategoryAndMembershipTests(TestCase):
    def setUp(self):
        group, _ = Group.objects.get_or_create(name=ROLE_ADMIN)
        self.user = User.objects.create_user('admin', password='pass')
        self.user.groups.add(group)
        self.client.force_login(self.user)

    def test_bulk_category_and_safe_delete(self):
        category = Category.objects.create(name='Cihazlar')
        product = Product.objects.create(sku='CAT-1', name='Kateqoriyalı')
        response = self.client.post('/products/bulk/', {'action': 'set_category', 'ids[]': [product.id], 'category': category.id})
        self.assertEqual(response.status_code, 200)
        product.refresh_from_db()
        self.assertEqual(product.category, category)
        blocked = self.client.post(f'/products/categories/{category.id}/', {'action': 'delete'})
        self.assertEqual(blocked.status_code, 409)

    def test_only_one_active_primary_membership(self):
        student = Student.objects.create(full_name='Tələbə')
        one = Team.objects.create(name='Bir')
        two = Team.objects.create(name='İki')
        TeamMembership.objects.create(student=student, team=one, is_primary=True, is_active=True)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                TeamMembership.objects.create(student=student, team=two, is_primary=True, is_active=True)


class StudentProgramIdeaTests(TestCase):
    def setUp(self):
        student_group, _ = Group.objects.get_or_create(name=ROLE_STUDENT)
        admin_group, _ = Group.objects.get_or_create(name=ROLE_ADMIN)
        self.student_user = User.objects.create_user('student', password='pass', email='student@example.com')
        self.student_user.groups.add(student_group)
        self.student = Student.objects.create(user=self.student_user, full_name='Əli Məmmədov', email='student@example.com')
        self.admin = User.objects.create_user('admin2', password='pass')
        self.admin.groups.add(admin_group)

    def test_student_applies_through_the_portal_and_admin_can_review(self):
        program = IncubationProgram.objects.create(name='İnkubasiya', status=IncubationProgram.Status.ACTIVE)
        # Portal accounts are API-only: the server-rendered programme pages (which
        # list every applicant) are closed to them; the portal applies via /api/v2/.
        self.client.force_login(self.student_user)
        response = self.client.post(f'/programs/{program.pk}/apply/', {'motivation': 'Layihəmi inkişaf etdirmək istəyirəm.'})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.client.get(f'/programs/{program.pk}/').status_code, 403)
        self.assertFalse(ProgramApplication.objects.filter(program=program).exists())
        application = ProgramApplication.objects.create(
            program=program, student=self.student, motivation='Layihəmi inkişaf etdirmək istəyirəm.',
        )
        self.client.force_login(self.admin)
        response = self.client.post(
            f'/programs/{program.pk}/applications/{application.pk}/review/',
            {'status': ProgramApplication.Status.APPROVED, 'admin_note': 'Uyğundur'},
        )
        self.assertEqual(response.status_code, 302)
        application.refresh_from_db()
        self.assertEqual(application.status, ProgramApplication.Status.APPROVED)

    def test_idea_stage_change_writes_history(self):
        idea = Idea.objects.create(title='Yeni həll')
        self.client.force_login(self.admin)
        response = self.client.post(f'/ideas/{idea.pk}/stage/', {'status': Idea.Status.PROTOTYPE})
        self.assertEqual(response.status_code, 200)
        idea.refresh_from_db()
        self.assertEqual(idea.status, Idea.Status.PROTOTYPE)
        self.assertTrue(IdeaStageHistory.objects.filter(idea=idea, to_status=Idea.Status.PROTOTYPE).exists())

    def test_student_pdf_privacy(self):
        self.client.force_login(self.student_user)
        own = self.client.get(f'/students/{self.student.pk}/export/pdf/')
        self.assertEqual(own.status_code, 200)
        self.assertEqual(own['Content-Type'], 'application/pdf')
        all_students = self.client.get('/students/export/pdf/')
        self.assertEqual(all_students.status_code, 403)


class RootPurgeAndRelinkTests(TestCase):
    def test_purge_dry_run_then_confirm_preserves_student(self):
        root = User.objects.create_superuser('root', 'root@example.com', 'pass')
        other = User.objects.create_user('other', password='pass')
        student = Student.objects.create(user=other, full_name='Qorunan tələbə')
        output = StringIO()
        call_command('purge_non_root_users', stdout=output)
        self.assertTrue(User.objects.filter(pk=other.pk).exists())
        call_command('purge_non_root_users', confirm_root='root', stdout=output)
        self.assertEqual(list(User.objects.values_list('username', flat=True)), ['root'])
        student.refresh_from_db()
        self.assertIsNone(student.user_id)
