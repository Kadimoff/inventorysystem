from django.core.management.base import BaseCommand
from django.utils import timezone

from warehouse.models import Student
from warehouse.profile_matching import compute_student_embedding


class Command(BaseCommand):
    help = 'Rebuild profile embeddings for students.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--all',
            action='store_true',
            help='Include inactive profiles too.',
        )
        parser.add_argument(
            '--limit',
            type=int,
            default=1000,
            help='Maximum students to process in this run (default: 1000).',
        )
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='Preview candidate count without writing changes.',
        )

    def handle(self, *args, **options):
        include_all = bool(options.get('all'))
        limit = max(int(options.get('limit') or 0), 1)
        dry_run = bool(options.get('dry_run'))

        qs = Student.objects.all().order_by('id')
        if not include_all:
            qs = qs.filter(is_active=True)
        candidates = list(qs[:limit])
        self.stdout.write(
            f'profile_embedding_rebuild candidates={len(candidates)} limit={limit} include_all={include_all}'
        )
        if dry_run:
            self.stdout.write('Dry-run mode. No rows updated.')
            return

        updated = 0
        now = timezone.now()
        for student in candidates:
            student.profile_embedding = compute_student_embedding(student)
            student.profile_embedding_updated_at = now
            student.save(update_fields=['profile_embedding', 'profile_embedding_updated_at'])
            updated += 1
        self.stdout.write(self.style.SUCCESS(f'Rebuilt profile embeddings: {updated}'))
