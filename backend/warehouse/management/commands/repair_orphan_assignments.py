from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from warehouse.models import DeviceAssignment


class Command(BaseCommand):
    help = (
        'Repair orphan device assignments (product is null) by closing active/partial records. '
        'Runs in dry-run mode unless --apply is provided.'
    )

    def add_arguments(self, parser):
        parser.add_argument(
            '--apply',
            action='store_true',
            help='Apply changes. Without this flag command runs dry-run only.',
        )
        parser.add_argument(
            '--limit',
            type=int,
            default=0,
            help='Limit number of rows to process (0 = no limit).',
        )
        parser.add_argument(
            '--include-closed',
            action='store_true',
            help='Also process already closed orphan rows (returned/damaged) for note normalization.',
        )
        parser.add_argument(
            '--fix-returned-at',
            action='store_true',
            help='When used with --include-closed, set returned_at for returned rows if it is missing.',
        )

    def handle(self, *args, **options):
        apply_changes = bool(options.get('apply'))
        limit = max(int(options.get('limit') or 0), 0)
        include_closed = bool(options.get('include_closed'))
        fix_returned_at = bool(options.get('fix_returned_at'))
        marker = '[AUTO] orphan assignment closed'

        statuses = [
            DeviceAssignment.Status.ACTIVE,
            DeviceAssignment.Status.PARTIAL,
        ]
        if include_closed:
            statuses.extend([DeviceAssignment.Status.RETURNED, DeviceAssignment.Status.DAMAGED])

        qs = DeviceAssignment.objects.filter(product__isnull=True, status__in=statuses).order_by('id')
        if limit > 0:
            qs = qs[:limit]

        rows = list(qs)
        total = len(rows)
        active_like_total = sum(
            1
            for row in rows
            if row.status in {DeviceAssignment.Status.ACTIVE, DeviceAssignment.Status.PARTIAL}
        )
        closed_total = total - active_like_total
        self.stdout.write(f'Orphan assignments selected: {total}')
        self.stdout.write(f'  active/partial: {active_like_total}')
        self.stdout.write(f'  closed (returned/damaged): {closed_total}')
        if not total:
            return

        if fix_returned_at and not include_closed:
            self.stdout.write('Ignoring --fix-returned-at because --include-closed was not provided.')

        if not apply_changes:
            sample_ids = ', '.join(str(row.id) for row in rows[:20])
            if sample_ids:
                self.stdout.write(f'Sample IDs: {sample_ids}')
            self.stdout.write('Dry-run mode. Use --apply to persist changes.')
            return

        now = timezone.now()
        updated = 0
        with transaction.atomic():
            for assignment in rows:
                original_status = assignment.status
                fields = []
                if original_status in {DeviceAssignment.Status.ACTIVE, DeviceAssignment.Status.PARTIAL}:
                    assignment.status = DeviceAssignment.Status.RETURNED
                    fields.append('status')
                if not assignment.returned_at:
                    if original_status in {DeviceAssignment.Status.ACTIVE, DeviceAssignment.Status.PARTIAL}:
                        assignment.returned_at = now
                        fields.append('returned_at')
                    elif include_closed and fix_returned_at and original_status == DeviceAssignment.Status.RETURNED:
                        assignment.returned_at = now
                        fields.append('returned_at')
                base_note = (assignment.note or '').strip()
                if marker not in base_note:
                    assignment.note = f'{base_note} | {marker}'.strip(' |')
                    fields.append('note')
                if fields:
                    assignment.save(update_fields=fields)
                    updated += 1
        self.stdout.write(self.style.SUCCESS(f'Updated assignments: {updated}'))
