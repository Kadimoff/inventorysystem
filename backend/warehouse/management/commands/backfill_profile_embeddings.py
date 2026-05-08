from django.core.management.base import BaseCommand
from django.db.models import Q
from django.utils import timezone

from warehouse.models import Student
from warehouse.profile_matching import compute_student_embedding


class Command(BaseCommand):
    help = 'Backfill missing profile embeddings for students.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--limit',
            type=int,
            default=500,
            help='Maximum students to process in this run (default: 500).',
        )
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='Preview candidate count without writing changes.',
        )

    def handle(self, *args, **options):
        limit = max(int(options.get('limit') or 0), 1)
        dry_run = bool(options.get('dry_run'))

        qs = (
            Student.objects
            .filter(is_active=True)
            .filter(Q(profile_embedding=[]) | Q(profile_embedding__isnull=True))
            .order_by('id')
        )
        candidates = list(qs[:limit])
        self.stdout.write(f'profile_embedding_backfill candidates={len(candidates)} limit={limit}')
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

        self.stdout.write(self.style.SUCCESS(f'Updated profile embeddings: {updated}'))
