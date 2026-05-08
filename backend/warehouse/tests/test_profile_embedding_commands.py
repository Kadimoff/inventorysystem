from io import StringIO

from django.core.management import call_command
from django.test import TestCase

from warehouse.models import Student


class ProfileEmbeddingCommandsTests(TestCase):
    def setUp(self):
        self.student_1 = Student.objects.create(
            full_name='Profile One',
            faculty='IT',
            bio='Backend engineer',
            is_active=True,
        )
        self.student_2 = Student.objects.create(
            full_name='Profile Two',
            faculty='Design',
            bio='Product designer',
            is_active=True,
        )

    def test_backfill_profile_embeddings_dry_run(self):
        out = StringIO()
        call_command('backfill_profile_embeddings', '--limit', '10', '--dry-run', stdout=out)
        self.student_1.refresh_from_db()
        self.assertEqual(self.student_1.profile_embedding, [])
        self.assertIn('Dry-run mode. No rows updated.', out.getvalue())

    def test_backfill_profile_embeddings_apply(self):
        out = StringIO()
        call_command('backfill_profile_embeddings', '--limit', '10', stdout=out)
        self.student_1.refresh_from_db()
        self.student_2.refresh_from_db()
        self.assertTrue(bool(self.student_1.profile_embedding))
        self.assertTrue(bool(self.student_2.profile_embedding))
        self.assertIn('Updated profile embeddings: 2', out.getvalue())

    def test_rebuild_profile_embeddings_apply(self):
        self.student_1.profile_embedding = [0.1, 0.2]
        self.student_1.save(update_fields=['profile_embedding'])
        out = StringIO()
        call_command('rebuild_profile_embeddings', '--limit', '10', stdout=out)
        self.student_1.refresh_from_db()
        self.assertGreater(len(self.student_1.profile_embedding), 2)
        self.assertIn('Rebuilt profile embeddings: 2', out.getvalue())

    def test_audit_profile_visibility_outputs_stats(self):
        self.student_1.profile_visibility = Student.ProfileVisibility.PUBLIC
        self.student_1.is_verified_profile = True
        self.student_1.save(update_fields=['profile_visibility', 'is_verified_profile'])
        out = StringIO()
        call_command('audit_profile_visibility', stdout=out)
        output = out.getvalue()
        self.assertIn('profiles total=2', output)
        self.assertIn('visibility[public]=1', output)
        self.assertIn('verified=1', output)
