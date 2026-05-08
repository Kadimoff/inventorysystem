from decimal import Decimal
from io import StringIO

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase

from warehouse.models import DeviceAssignment, Location, Team


class RepairOrphanAssignmentsCommandTests(TestCase):
    def setUp(self):
        self.team = Team.objects.create(name='Orphan Team')
        self.location = Location.objects.create(name='Əsas Anbar')
        self.user = User.objects.create_user(username='orphan_user', password='pass1234')
        self.assignment = DeviceAssignment.objects.create(
            team=self.team,
            product=None,
            product_name='Deleted Product',
            sku='DEL-1',
            location=self.location,
            quantity=Decimal('1'),
            created_by=self.user,
            status=DeviceAssignment.Status.ACTIVE,
            note='',
        )
        self.closed_assignment = DeviceAssignment.objects.create(
            team=self.team,
            product=None,
            product_name='Deleted Product Closed',
            sku='DEL-2',
            location=self.location,
            quantity=Decimal('1'),
            created_by=self.user,
            status=DeviceAssignment.Status.RETURNED,
            note='legacy row',
        )

    def test_dry_run_does_not_change_assignment(self):
        out = StringIO()
        call_command('repair_orphan_assignments', stdout=out)
        self.assignment.refresh_from_db()
        self.assertEqual(self.assignment.status, DeviceAssignment.Status.ACTIVE)
        self.assertIsNone(self.assignment.returned_at)
        self.assertIn('Dry-run mode', out.getvalue())

    def test_apply_updates_orphan_assignment(self):
        out = StringIO()
        call_command('repair_orphan_assignments', '--apply', stdout=out)
        self.assignment.refresh_from_db()
        self.assertEqual(self.assignment.status, DeviceAssignment.Status.RETURNED)
        self.assertIsNotNone(self.assignment.returned_at)
        self.assertIn('[AUTO] orphan assignment closed', self.assignment.note or '')
        self.assertIn('Updated assignments: 1', out.getvalue())

    def test_closed_rows_not_processed_without_include_closed(self):
        out = StringIO()
        call_command('repair_orphan_assignments', '--apply', stdout=out)
        self.closed_assignment.refresh_from_db()
        self.assertEqual(self.closed_assignment.note, 'legacy row')
        self.assertIn('closed (returned/damaged): 0', out.getvalue())

    def test_include_closed_updates_note_for_closed_rows(self):
        out = StringIO()
        call_command('repair_orphan_assignments', '--include-closed', '--apply', stdout=out)
        self.closed_assignment.refresh_from_db()
        self.assertIn('[AUTO] orphan assignment closed', self.closed_assignment.note)
        self.assertIn('closed (returned/damaged): 1', out.getvalue())

    def test_fix_returned_at_updates_closed_returned_rows(self):
        out = StringIO()
        call_command(
            'repair_orphan_assignments',
            '--include-closed',
            '--fix-returned-at',
            '--apply',
            stdout=out,
        )
        self.closed_assignment.refresh_from_db()
        self.assertIsNotNone(self.closed_assignment.returned_at)
        self.assertIn('Updated assignments: 2', out.getvalue())
