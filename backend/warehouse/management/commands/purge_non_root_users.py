from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction


class Command(BaseCommand):
    help = 'Exact root superuser istisna olmaqla auth istifadəçilərini silir; default yalnız dry-run edir.'

    def add_arguments(self, parser):
        parser.add_argument('--confirm-root', default='', help='İcra üçün dəqiq qorunan username: root')

    def handle(self, *args, **options):
        User = get_user_model()
        root = User.objects.filter(username='root').first()
        if not root or not root.is_superuser:
            raise CommandError('root adlı superuser tapılmadı; heç nə dəyişdirilmədi.')

        candidates = User.objects.exclude(pk=root.pk).order_by('id')
        usernames = list(candidates.values_list('username', flat=True))
        if options['confirm_root'] != 'root':
            self.stdout.write(self.style.WARNING(
                f'DRY RUN: {len(usernames)} istifadəçi silinəcək: {", ".join(usernames) or "—"}'
            ))
            self.stdout.write('İcra: python manage.py purge_non_root_users --confirm-root root')
            return

        with transaction.atomic():
            deleted_users = candidates.count()
            candidates.delete()
        self.stdout.write(self.style.SUCCESS(
            f'Tamamlandı: {deleted_users} istifadəçi silindi; qorunan hesab: root.'
        ))
