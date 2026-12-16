"""Remove what the Playwright suite leaves behind in a development database.

Every E2E run creates real rows: sign-ups (``qa.reg.<ms>@example.com``), team
requests (``QA Request <ms>``), ideas (``QA Idea <ms>``), product requests and
electronic applications (``E2E …``) owned by the QA seed student, and their
notices. They pile up in the operator inbox and make a demo database look
broken. This command finds exactly those rows and nothing else:

* only records owned by the QA seed accounts or by ``qa.reg.<digits>`` sign-ups;
* only titles and notes the E2E specs (or earlier audit runs) write;
* the QA seed fixtures the suite depends on (``seed_qa_audit``: QA Public Idea,
  QA patent müraciəti, the QA accounts, team, programme, notice) stay.

Dry run by default: it prints what it would delete. ``--apply`` deletes in one
transaction and removes the deleted applications' attachment files after
commit. Like ``seed_qa_audit`` it refuses to run without ``DEBUG`` unless
``--allow-non-debug`` is given. Audit log rows are never deleted.
"""

from django.conf import settings
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Q

from warehouse.models import (
    Idea,
    IncubationProgram,
    Notification,
    ProductRequest,
    RegistrationRequest,
    Student,
    StudentApplication,
    Survey,
    TeamRequest,
)

QA_SEED_USERNAMES = ('qa-approved', 'qa-pending')
SIGNUP_EMAIL = r'^qa\.reg\.[0-9]+@example\.com$'


class Command(BaseCommand):
    help = 'Delete rows the E2E suite created in a development database (dry run unless --apply).'

    def add_arguments(self, parser):
        parser.add_argument('--apply', action='store_true', help='Delete. Without it the command only reports.')
        parser.add_argument(
            '--allow-non-debug', action='store_true',
            help='Run even when settings.DEBUG is False (only against a disposable QA database).',
        )

    def handle(self, *args, **options):
        if not settings.DEBUG and not options['allow_non_debug']:
            raise CommandError(
                'purge_e2e_data icra olunmadı: DEBUG=False-dur. Yalnız inkişaf və ya QA bazasında, '
                'lazım olsa --allow-non-debug ilə işlədin.'
            )

        targets = self._targets()
        width = max(len(label) for label, _ in targets)
        for label, qs in targets:
            self.stdout.write(f'{label.ljust(width)}  {qs.count()}')

        if not options['apply']:
            self.stdout.write(self.style.WARNING('Dry run: heç nə silinmədi. Silmək üçün --apply əlavə edin.'))
            return

        with transaction.atomic():
            files = [
                app.attachment for app in self._applications().exclude(attachment='').exclude(attachment__isnull=True)
            ]
            for _, qs in targets:
                qs.delete()
            transaction.on_commit(lambda: [field.delete(save=False) for field in files])
        self.stdout.write(self.style.SUCCESS('E2E məlumatı silindi.'))

    # -- selection ---------------------------------------------------------

    def _qa_users(self):
        return User.objects.filter(Q(username__in=QA_SEED_USERNAMES) | Q(email__regex=SIGNUP_EMAIL))

    def _applications(self):
        return StudentApplication.objects.filter(student__user__in=self._qa_users(), title__startswith='E2E ')

    def _targets(self):
        qa_users = self._qa_users()
        signup_users = User.objects.filter(email__regex=SIGNUP_EMAIL)
        applications = self._applications()
        application_urls = [f'/portal/applications/{pk}' for pk in applications.values_list('pk', flat=True)]
        # order matters only for readability: children first, sign-up accounts last
        return [
            ('Müraciət bildirişləri', Notification.objects.filter(recipient__in=qa_users, action_url__in=application_urls)),
            ('Məhsul sorğusu bildirişləri', Notification.objects.filter(recipient__in=qa_users, notification_type='product_request')),
            ('Elektron müraciətlər (E2E …)', applications),
            ('Məhsul sorğuları', ProductRequest.objects.filter(requested_by__in=qa_users).filter(
                Q(note='Functional QA resource request') | Q(note__startswith='E2E'),
            )),
            ('Komanda sorğuları (QA Request …)', TeamRequest.objects.filter(
                requested_by__in=qa_users, name__regex=r'^QA Request [0-9]+$',
            )),
            ('İdeyalar (QA Idea …)', Idea.objects.filter(
                owner__user__in=qa_users, title__regex=r'^QA Idea [0-9]+$',
            )),
            ('Sorğular (E2E Sorğu …)', Survey.objects.filter(title__regex=r'^E2E Sorğu [0-9]+$')),
            ('Proqramlar (E2E Proqram …)', IncubationProgram.objects.filter(name__regex=r'^E2E Proqram [0-9]+$').exclude(
                applications__student__user__in=User.objects.exclude(pk__in=qa_users),
            )),
            ('Qeydiyyat sorğuları (qa.reg.…)', RegistrationRequest.objects.filter(email__regex=SIGNUP_EMAIL)),
            ('Tələbə profilləri (qa.reg.…)', Student.objects.filter(user__in=signup_users)),
            ('Hesablar (qa.reg.…)', signup_users),
        ]
