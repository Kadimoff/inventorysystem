"""Stock-integrity regressions for handover return/delete and the QA seed guard.

- handover_return must lock the assignment row and compute from the locked row,
  so two requests that both read the assignment before either commits cannot
  return the same quantity twice.
- handover_delete must put the outstanding (not yet returned) quantity back into
  stock before deleting an active/partial assignment.
- seed_qa_audit must refuse to run unless DEBUG is on or --allow-non-debug is given.
"""
import threading
from decimal import Decimal
from io import StringIO
from unittest import mock

from django.contrib.auth.models import Group, User
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection, connections
from django.test import RequestFactory, TestCase, TransactionTestCase, override_settings

from warehouse import views as warehouse_views
from warehouse.models import (
    AuditLog,
    DeviceAssignment,
    InventoryBalance,
    Location,
    Product,
    StockMovement,
    Team,
)
from warehouse.services import apply_movement, check_inventory_consistency, set_balance

DELETE_RETURN_NOTE = 'Təhvil silindi: qaytarıldı'


class HandoverIntegrityTestBase(TestCase):
    initial_stock = Decimal('10')

    def setUp(self):
        admin_group, _ = Group.objects.get_or_create(name='Admin')
        self.admin = User.objects.create_user(username='handover_integrity_admin', password='pass1234')
        self.admin.groups.add(admin_group)
        self.client.force_login(self.admin)

        self.main_location = Location.objects.create(name='Əsas Anbar')
        self.lab_location = Location.objects.create(name='Lab Anbar')
        self.team = Team.objects.create(name='Integrity Team')
        self.product = Product.objects.create(
            sku='HI-DEV-1',
            name='Integrity Device',
            unit='ədəd',
            price=Decimal('25.00'),
        )
        # Seed stock through the service layer so balances and movements agree.
        set_balance(product=self.product, location=self.main_location, new_quantity=self.initial_stock, user=self.admin)
        set_balance(product=self.product, location=self.lab_location, new_quantity=self.initial_stock, user=self.admin)

    # -- helpers ---------------------------------------------------------
    def _issue(self, quantity, location=None):
        """Create a handover through the real view (writes the OUT movement)."""
        location = location or self.main_location
        payload = {
            'team': str(self.team.id),
            'location': location.name,
            'note': '',
            'form-TOTAL_FORMS': '1',
            'form-INITIAL_FORMS': '0',
            'form-MIN_NUM_FORMS': '0',
            'form-MAX_NUM_FORMS': '1000',
            'form-0-product': str(self.product.id),
            'form-0-quantity': str(quantity),
            'form-0-note': '',
        }
        response = self.client.post('/handover/', data=payload)
        self.assertEqual(response.status_code, 302, 'handover create did not redirect')
        self.assertEqual(response['Location'], '/handover/?status=created')
        return DeviceAssignment.objects.filter(team=self.team, product=self.product).latest('id')

    def _return(self, assignment, quantity=None):
        data = {} if quantity is None else {'return_qty': str(quantity)}
        return self.client.post(f'/handover/{assignment.pk}/return/', data=data)

    def _delete(self, assignment):
        return self.client.post(f'/handover/{assignment.pk}/delete/')

    def _balance(self, location=None):
        location = location or self.main_location
        return InventoryBalance.objects.get(product=self.product, location=location).quantity

    def _in_movements(self, location=None, note=None):
        qs = StockMovement.objects.filter(
            product=self.product,
            location=location or self.main_location,
            movement_type=StockMovement.MovementType.IN,
        )
        if note is not None:
            qs = qs.filter(note=note)
        return qs

    def _assert_books_balance(self):
        self.assertEqual(check_inventory_consistency(product_ids=[self.product.id]), [])


class HandoverReturnRaceTests(HandoverIntegrityTestBase):
    def test_second_full_return_is_noop(self):
        assignment = self._issue(3)
        self.assertEqual(self._balance(), Decimal('7'))

        first = self._return(assignment)
        second = self._return(assignment)

        self.assertEqual(first['Location'], '/handover/?status=returned')
        self.assertEqual(second['Location'], '/handover/?status=returned')
        self.assertEqual(self._in_movements().count(), 1)
        self.assertEqual(self._balance(), self.initial_stock)
        assignment.refresh_from_db()
        self.assertEqual(assignment.status, DeviceAssignment.Status.RETURNED)
        self._assert_books_balance()

    def test_concurrent_full_return_with_stale_read_returns_stock_once(self):
        """Both requests read the assignment (ACTIVE) before either takes the lock."""
        assignment = self._issue(3)
        stale_snapshot = DeviceAssignment.objects.get(pk=assignment.pk)

        first = self._return(assignment)
        # The second request's unlocked read still sees the pre-return row.
        with mock.patch('warehouse.views.get_object_or_404', return_value=stale_snapshot):
            second = self._return(assignment)

        self.assertEqual(first['Location'], '/handover/?status=returned')
        self.assertEqual(second['Location'], '/handover/?status=returned')
        self.assertEqual(self._in_movements().count(), 1)
        self.assertEqual(self._balance(), self.initial_stock)
        self.assertEqual(AuditLog.objects.filter(action='handover.return').count(), 1)
        self._assert_books_balance()

    def test_concurrent_partial_returns_cannot_exceed_outstanding(self):
        assignment = self._issue(3)
        stale_snapshot = DeviceAssignment.objects.get(pk=assignment.pk)

        first = self._return(assignment, 2)
        with mock.patch('warehouse.views.get_object_or_404', return_value=stale_snapshot):
            second = self._return(assignment, 2)

        self.assertEqual(first['Location'], '/handover/?status=returned')
        # Only 1 is outstanding on the locked row, so returning 2 is rejected.
        self.assertEqual(second['Location'], '/handover/?status=return_invalid')
        assignment.refresh_from_db()
        self.assertEqual(assignment.status, DeviceAssignment.Status.PARTIAL)
        self.assertEqual(assignment.quantity, Decimal('1'))
        self.assertEqual(self._balance(), Decimal('9'))
        self.assertEqual(self._in_movements().count(), 1)
        self._assert_books_balance()

    def test_partial_then_full_return_math(self):
        assignment = self._issue(3)
        self.assertEqual(self._balance(), Decimal('7'))

        self.assertEqual(self._return(assignment, 1)['Location'], '/handover/?status=returned')
        assignment.refresh_from_db()
        self.assertEqual(assignment.status, DeviceAssignment.Status.PARTIAL)
        self.assertEqual(assignment.quantity, Decimal('2'))
        self.assertIsNone(assignment.returned_at)
        self.assertEqual(self._balance(), Decimal('8'))

        self.assertEqual(self._return(assignment)['Location'], '/handover/?status=returned')
        assignment.refresh_from_db()
        self.assertEqual(assignment.status, DeviceAssignment.Status.RETURNED)
        self.assertEqual(assignment.quantity, Decimal('2'))
        self.assertIsNotNone(assignment.returned_at)
        self.assertEqual(self._balance(), self.initial_stock)
        self.assertEqual(
            sorted(self._in_movements().values_list('quantity', flat=True)),
            [Decimal('1'), Decimal('2')],
        )
        self._assert_books_balance()

    def test_over_return_is_rejected_without_movement(self):
        assignment = self._issue(3)
        response = self._return(assignment, 4)
        self.assertEqual(response['Location'], '/handover/?status=return_invalid')
        assignment.refresh_from_db()
        self.assertEqual(assignment.status, DeviceAssignment.Status.ACTIVE)
        self.assertEqual(assignment.quantity, Decimal('3'))
        self.assertEqual(self._in_movements().count(), 0)
        self.assertEqual(self._balance(), Decimal('7'))

    def test_return_to_concurrently_deleted_assignment_is_noop(self):
        assignment = self._issue(3)
        stale_snapshot = DeviceAssignment.objects.get(pk=assignment.pk)
        self._delete(assignment)
        self.assertEqual(self._balance(), self.initial_stock)

        with mock.patch('warehouse.views.get_object_or_404', return_value=stale_snapshot):
            response = self._return(assignment)

        self.assertEqual(response['Location'], '/handover/?status=deleted')
        self.assertEqual(self._balance(), self.initial_stock)
        self.assertEqual(self._in_movements().count(), 1)  # only the delete's return
        self._assert_books_balance()


class HandoverReturnThreadedRaceTests(TransactionTestCase):
    """Two real concurrent requests on separate DB connections (PostgreSQL row locks)."""

    def test_parallel_full_returns_add_stock_once(self):
        admin_group, _ = Group.objects.get_or_create(name='Admin')
        admin = User.objects.create_user(username='handover_race_admin', password='pass1234')
        admin.groups.add(admin_group)
        location = Location.objects.create(name='Əsas Anbar')
        team = Team.objects.create(name='Race Team')
        product = Product.objects.create(sku='HI-RACE-1', name='Race Device', unit='ədəd', price=Decimal('1.00'))
        set_balance(product=product, location=location, new_quantity=Decimal('10'), user=admin)
        apply_movement(
            product=product,
            location=location,
            delta=Decimal('3'),
            movement_type=StockMovement.MovementType.OUT,
            user=admin,
            note='Təhvil verildi',
        )
        assignment = DeviceAssignment.objects.create(
            team=team,
            product=product,
            product_name=product.name,
            sku=product.sku,
            location=location,
            quantity=Decimal('3'),
            created_by=admin,
            status=DeviceAssignment.Status.ACTIVE,
        )

        # Both requests finish their unlocked read before either one proceeds.
        barrier = threading.Barrier(2, timeout=15)
        real_get_object_or_404 = warehouse_views.get_object_or_404

        def racing_get_object_or_404(*args, **kwargs):
            obj = real_get_object_or_404(*args, **kwargs)
            barrier.wait()
            return obj

        results = []
        errors = []

        def worker():
            try:
                request = RequestFactory().post(f'/handover/{assignment.pk}/return/', data={})
                request.user = User.objects.get(pk=admin.pk)
                response = warehouse_views.handover_return(request, assignment.pk)
                results.append(response['Location'])
            except Exception as exc:  # pragma: no cover - surfaced by the assertion below
                errors.append(repr(exc))
            finally:
                connections.close_all()

        with mock.patch('warehouse.views.get_object_or_404', side_effect=racing_get_object_or_404):
            threads = [threading.Thread(target=worker) for _ in range(2)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=30)

        self.assertEqual(errors, [])
        self.assertEqual(results, ['/handover/?status=returned', '/handover/?status=returned'])
        in_movements = StockMovement.objects.filter(product=product, movement_type=StockMovement.MovementType.IN)
        self.assertEqual(in_movements.count(), 1)
        self.assertEqual(InventoryBalance.objects.get(product=product, location=location).quantity, Decimal('10'))
        self.assertEqual(check_inventory_consistency(product_ids=[product.id]), [])


class HandoverDeleteStockTests(HandoverIntegrityTestBase):
    def test_get_shows_confirmation_without_changes(self):
        assignment = self._issue(3)
        response = self.client.get(f'/handover/{assignment.pk}/delete/')
        self.assertEqual(response.status_code, 200)
        self.assertTrue(DeviceAssignment.objects.filter(pk=assignment.pk).exists())
        self.assertEqual(self._balance(), Decimal('7'))

    def test_delete_active_restores_balance_exactly(self):
        assignment = self._issue(3, location=self.lab_location)
        self.assertEqual(self._balance(self.lab_location), Decimal('7'))

        response = self._delete(assignment)

        self.assertEqual(response['Location'], '/handover/?status=deleted')
        self.assertFalse(DeviceAssignment.objects.filter(pk=assignment.pk).exists())
        # Stock goes back to the location it was issued from, not the main store.
        self.assertEqual(self._balance(self.lab_location), self.initial_stock)
        self.assertEqual(self._balance(self.main_location), self.initial_stock)
        movements = self._in_movements(location=self.lab_location, note=DELETE_RETURN_NOTE)
        self.assertEqual(list(movements.values_list('quantity', flat=True)), [Decimal('3')])
        self.assertEqual(movements.get().created_by, self.admin)

        log = AuditLog.objects.get(action='handover.delete')
        changes = log.changes['changes']
        self.assertEqual(changes['status'], DeviceAssignment.Status.ACTIVE)
        self.assertEqual(changes['stock_returned'], '3.000')
        self.assertEqual(changes['stock_location'], self.lab_location.name)
        self._assert_books_balance()

    def test_delete_partial_returns_only_remainder(self):
        assignment = self._issue(5)
        self.assertEqual(self._balance(), Decimal('5'))
        self._return(assignment, 2)
        assignment.refresh_from_db()
        self.assertEqual(assignment.status, DeviceAssignment.Status.PARTIAL)
        self.assertEqual(self._balance(), Decimal('7'))

        self._delete(assignment)

        self.assertFalse(DeviceAssignment.objects.filter(pk=assignment.pk).exists())
        self.assertEqual(self._balance(), self.initial_stock)
        delete_movements = self._in_movements(note=DELETE_RETURN_NOTE)
        self.assertEqual(list(delete_movements.values_list('quantity', flat=True)), [Decimal('3')])
        changes = AuditLog.objects.get(action='handover.delete').changes['changes']
        self.assertEqual(changes['stock_returned'], '3.000')
        self._assert_books_balance()

    def test_delete_returned_writes_no_movement(self):
        assignment = self._issue(3)
        self._return(assignment)
        self.assertEqual(self._balance(), self.initial_stock)
        movement_count = StockMovement.objects.count()

        self._delete(assignment)

        self.assertFalse(DeviceAssignment.objects.filter(pk=assignment.pk).exists())
        self.assertEqual(StockMovement.objects.count(), movement_count)
        self.assertEqual(self._balance(), self.initial_stock)
        changes = AuditLog.objects.get(action='handover.delete').changes['changes']
        self.assertEqual(changes['status'], DeviceAssignment.Status.RETURNED)
        self.assertEqual(changes['stock_returned'], '0')
        self._assert_books_balance()

    def test_delete_damaged_writes_no_movement(self):
        assignment = self._issue(2)
        DeviceAssignment.objects.filter(pk=assignment.pk).update(status=DeviceAssignment.Status.DAMAGED)
        movement_count = StockMovement.objects.count()

        self._delete(assignment)

        self.assertFalse(DeviceAssignment.objects.filter(pk=assignment.pk).exists())
        self.assertEqual(StockMovement.objects.count(), movement_count)
        self.assertEqual(self._balance(), Decimal('8'))

    def test_delete_active_with_missing_product_deletes_and_logs(self):
        assignment = DeviceAssignment.objects.create(
            team=self.team,
            product=None,
            product_name='Silinmiş məhsul',
            sku='GONE-1',
            location=self.main_location,
            quantity=Decimal('2'),
            created_by=self.admin,
            status=DeviceAssignment.Status.ACTIVE,
        )
        movement_count = StockMovement.objects.count()

        response = self._delete(assignment)

        self.assertEqual(response['Location'], '/handover/?status=deleted')
        self.assertFalse(DeviceAssignment.objects.filter(pk=assignment.pk).exists())
        self.assertEqual(StockMovement.objects.count(), movement_count)
        changes = AuditLog.objects.get(action='handover.delete').changes['changes']
        self.assertEqual(changes['stock_returned'], '0')
        self.assertEqual(changes['stock_return_skipped'], 'missing_product')

    def test_delete_after_concurrent_full_return_does_not_double_return(self):
        assignment = self._issue(3)
        stale_snapshot = DeviceAssignment.objects.get(pk=assignment.pk)
        self._return(assignment)
        self.assertEqual(self._balance(), self.initial_stock)

        # The delete request read the row while it was still ACTIVE.
        with mock.patch('warehouse.views.get_object_or_404', return_value=stale_snapshot):
            self._delete(assignment)

        self.assertFalse(DeviceAssignment.objects.filter(pk=assignment.pk).exists())
        self.assertEqual(self._balance(), self.initial_stock)
        self.assertEqual(self._in_movements(note=DELETE_RETURN_NOTE).count(), 0)
        self._assert_books_balance()

    def test_delete_requires_admin(self):
        assignment = self._issue(3)
        operator_group, _ = Group.objects.get_or_create(name='Operator')
        operator = User.objects.create_user(username='handover_integrity_operator', password='pass1234')
        operator.groups.add(operator_group)
        self.client.force_login(operator)

        response = self._delete(assignment)

        self.assertEqual(response.status_code, 403)
        self.assertTrue(DeviceAssignment.objects.filter(pk=assignment.pk).exists())
        self.assertEqual(self._balance(), Decimal('7'))


class SeedQaAuditGuardTests(TestCase):
    def _run(self, *args):
        out = StringIO()
        call_command('seed_qa_audit', *args, stdout=out)
        return out.getvalue()

    @override_settings(DEBUG=False)
    def test_refuses_without_debug_or_flag(self):
        with self.assertRaises(CommandError) as ctx:
            self._run()
        message = str(ctx.exception)
        self.assertIn('--allow-non-debug', message)
        self.assertIn(connection.settings_dict['NAME'], message)
        self.assertFalse(User.objects.filter(username='qa-root').exists())

    @override_settings(DEBUG=False)
    def test_runs_with_allow_non_debug_flag(self):
        output = self._run('--allow-non-debug')
        self.assertIn(f"NAME={connection.settings_dict['NAME']}", output)
        self.assertIn('QA audit fixtures are ready.', output)
        self.assertTrue(User.objects.filter(username='qa-root', is_superuser=True).exists())

    @override_settings(DEBUG=True)
    def test_runs_when_debug_enabled_and_never_prints_db_password(self):
        sentinel = 'sentinel-db-secret-7f3a91'
        # The test connection is already open, so swapping the stored password
        # only affects what the command could read and print.
        with mock.patch.dict(connection.settings_dict, {'PASSWORD': sentinel}):
            output = self._run()
        self.assertIn(f"NAME={connection.settings_dict['NAME']}", output)
        self.assertIn('HOST=', output)
        self.assertIn('PORT=', output)
        self.assertNotIn(sentinel, output)
        self.assertTrue(User.objects.filter(username='qa-root').exists())

    @override_settings(DEBUG=False)
    def test_refusal_message_never_contains_db_password(self):
        sentinel = 'sentinel-db-secret-7f3a91'
        with mock.patch.dict(connection.settings_dict, {'PASSWORD': sentinel}):
            with self.assertRaises(CommandError) as ctx:
                self._run()
        self.assertNotIn(sentinel, str(ctx.exception))
