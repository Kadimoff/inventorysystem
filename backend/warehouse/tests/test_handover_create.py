"""Handover creation: the OUT side of the stock books (T-11).

Return and delete are covered in ``test_handover_integrity``; creation had no
tests. The stock write itself lives in ``services.apply_movement`` (locked
balance row); these tests pin what the view promises around it: one
transaction for the whole sheet, the chosen warehouse, whole devices, and who
may push stock below zero.
"""

from decimal import Decimal

from django.contrib.auth.models import Group, User

from warehouse.models import AuditLog, DeviceAssignment, Product, StockMovement
from warehouse.services import set_balance

from .test_handover_integrity import HandoverIntegrityTestBase


class HandoverCreateTests(HandoverIntegrityTestBase):
    def setUp(self):
        super().setUp()
        self.cable = Product.objects.create(sku='HI-CABLE', name='Kabel', unit='m', price=Decimal('1.00'))
        set_balance(product=self.cable, location=self.main_location, new_quantity=Decimal('3'), user=self.admin)

    def _post(self, items, location=None, user=None):
        if user is not None:
            self.client.force_login(user)
        data = {
            'team': str(self.team.id),
            'location': (location or self.main_location).name,
            'note': 'Hakaton üçün',
            'form-TOTAL_FORMS': str(len(items)),
            'form-INITIAL_FORMS': '0',
            'form-MIN_NUM_FORMS': '0',
            'form-MAX_NUM_FORMS': '1000',
        }
        for index, (product, quantity) in enumerate(items):
            data[f'form-{index}-product'] = str(product.id)
            data[f'form-{index}-quantity'] = str(quantity)
            data[f'form-{index}-note'] = ''
        return self.client.post('/handover/', data=data)

    def _out_movements(self, product=None):
        return StockMovement.objects.filter(
            product=product or self.product, movement_type=StockMovement.MovementType.OUT,
        )

    def test_issue_takes_stock_from_the_chosen_warehouse_and_records_it(self):
        response = self._post([(self.product, 4)], location=self.lab_location)
        self.assertEqual(response['Location'], '/handover/?status=created')
        self.assertEqual(self._balance(self.lab_location), Decimal('6'))
        self.assertEqual(self._balance(self.main_location), Decimal('10'))
        movement = self._out_movements().get()
        self.assertEqual((movement.location, movement.quantity), (self.lab_location, Decimal('-4')))
        assignment = DeviceAssignment.objects.get()
        self.assertEqual(assignment.status, DeviceAssignment.Status.ACTIVE)
        self.assertEqual(assignment.quantity, Decimal('4'))
        self.assertEqual(assignment.note, 'Hakaton üçün')
        self.assertEqual(AuditLog.objects.filter(action='handover.create').count(), 1)
        self._assert_books_balance()

    def test_one_short_line_cancels_the_whole_sheet(self):
        # line 1 fits, line 2 asks for more cable than the warehouse holds
        response = self._post([(self.product, 2), (self.cable, 5)])
        self.assertEqual(response.status_code, 200)
        self.assertFalse(DeviceAssignment.objects.exists())
        self.assertFalse(StockMovement.objects.filter(movement_type=StockMovement.MovementType.OUT).exists())
        self.assertEqual(self._balance(), Decimal('10'))
        self.assertFalse(AuditLog.objects.filter(action='handover.create').exists())

    def test_devices_are_issued_whole(self):
        self.product.tracking_mode = Product.TrackingMode.DEVICE
        self.product.save(update_fields=['tracking_mode'])
        response = self._post([(self.product, '1.5')])
        self.assertEqual(response.status_code, 200)
        self.assertFalse(DeviceAssignment.objects.exists())
        self.assertEqual(self._balance(), Decimal('10'))

    def test_only_a_user_allowed_to_force_may_go_below_zero(self):
        operator = User.objects.create_user('handover-operator', password='x')
        operator.groups.add(Group.objects.get_or_create(name='Operator')[0])
        self.assertEqual(self._post([(self.cable, 5)], user=operator).status_code, 200)
        self.assertEqual(self._balance_of(self.cable), Decimal('3'))

        root = User.objects.create_superuser('handover-root', 'root@example.test', 'x')
        self.assertEqual(self._post([(self.cable, 5)], user=root)['Location'], '/handover/?status=created')
        self.assertEqual(self._balance_of(self.cable), Decimal('-2'))

    def test_students_cannot_issue(self):
        student = User.objects.create_user('handover-student', password='x')
        student.groups.add(Group.objects.get_or_create(name='Tələbə')[0])
        self.assertEqual(self._post([(self.product, 1)], user=student).status_code, 403)
        self.assertEqual(self._balance(), Decimal('10'))

    def _balance_of(self, product):
        from warehouse.models import InventoryBalance

        return InventoryBalance.objects.get(product=product, location=self.main_location).quantity
