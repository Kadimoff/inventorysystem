from django.conf import settings
from django.core.mail import send_mail
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = 'SMTP konfiqurasiyasını test üçün email göndərərək yoxlayır.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--to',
            required=True,
            help='Qəbul edən email. Bir neçə ünvan üçün vergül ilə ayırın.',
        )
        parser.add_argument(
            '--subject',
            default='Inventory SMTP Smoke Test',
            help='Məktub başlığı.',
        )
        parser.add_argument(
            '--body',
            default='Bu test emailidir. SMTP konfiqurasiyası işləyir.',
            help='Məktub mətni.',
        )

    def handle(self, *args, **options):
        recipients = [
            email.strip()
            for email in (options['to'] or '').split(',')
            if email.strip()
        ]
        if not recipients:
            raise CommandError('--to mütləqdir və ən az 1 email olmalıdır.')

        from_email = getattr(settings, 'DEFAULT_FROM_EMAIL', 'noreply@inventory.local')
        try:
            sent_count = send_mail(
                subject=options['subject'],
                message=options['body'],
                from_email=from_email,
                recipient_list=recipients,
                fail_silently=False,
            )
        except Exception as exc:
            raise CommandError(f'SMTP smoke failed: {exc}') from exc

        self.stdout.write(
            self.style.SUCCESS(
                f'SMTP smoke OK. Sent={sent_count}, backend={settings.EMAIL_BACKEND}, to={", ".join(recipients)}'
            )
        )
