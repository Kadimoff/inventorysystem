from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db.models import Max
from django.utils import timezone
from rest_framework.authtoken.models import Token

from warehouse.models import ApiRequestLog


class Command(BaseCommand):
    help = 'Apply lifecycle governance policy for API auth tokens.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--max-age-days',
            type=int,
            default=int(getattr(settings, 'API_TOKEN_MAX_AGE_DAYS', 180)),
            help='Maximum allowed token age in days.',
        )
        parser.add_argument(
            '--inactive-days',
            type=int,
            default=int(getattr(settings, 'API_TOKEN_INACTIVITY_DAYS', 90)),
            help='Maximum allowed API inactivity window in days.',
        )
        parser.add_argument(
            '--include-superusers',
            action='store_true',
            help='Include superuser tokens in lifecycle revocation.',
        )
        parser.add_argument(
            '--preview-limit',
            type=int,
            default=20,
            help='Maximum number of candidate rows to print (default: 20).',
        )
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='Show revocation candidates only, do not delete tokens.',
        )

    def _latest_activity_map(self, user_ids):
        if not user_ids:
            return {}
        rows = (
            ApiRequestLog.objects.filter(user_id__in=user_ids)
            .values('user_id')
            .annotate(last_seen=Max('created_at'))
        )
        return {row['user_id']: row['last_seen'] for row in rows}

    def handle(self, *args, **options):
        max_age_days = int(options.get('max_age_days') or 0)
        inactive_days = int(options.get('inactive_days') or 0)
        include_superusers = bool(options.get('include_superusers'))
        preview_limit = max(int(options.get('preview_limit') or 0), 0)
        dry_run = bool(options.get('dry_run'))

        if max_age_days < 1:
            raise CommandError('max-age-days ən az 1 olmalıdır.')
        if inactive_days < 1:
            raise CommandError('inactive-days ən az 1 olmalıdır.')

        now = timezone.now()
        age_threshold = now - timedelta(days=max_age_days)
        inactivity_threshold = now - timedelta(days=inactive_days)

        tokens = list(Token.objects.select_related('user').all().order_by('created'))
        activity_map = self._latest_activity_map([token.user_id for token in tokens if token.user_id])

        skipped_superusers = 0
        candidates = []
        for token in tokens:
            user = token.user
            if not user:
                continue
            if user.is_superuser and not include_superusers:
                skipped_superusers += 1
                continue

            reasons = []
            if not user.is_active:
                reasons.append('inactive_user')
            if token.created < age_threshold:
                reasons.append('max_age_exceeded')

            last_seen = activity_map.get(user.id)
            if last_seen:
                if last_seen < inactivity_threshold:
                    reasons.append('api_inactive')
            elif token.created < inactivity_threshold:
                reasons.append('never_used')

            if reasons:
                candidates.append(
                    {
                        'token_key': token.pk,
                        'username': user.username,
                        'created': token.created,
                        'last_seen': last_seen,
                        'reasons': reasons,
                    }
                )

        self.stdout.write(
            f'token_lifecycle max_age_days={max_age_days} inactive_days={inactive_days} include_superusers={include_superusers}'
        )
        self.stdout.write(
            f'total_tokens={len(tokens)} candidates={len(candidates)} skipped_superusers={skipped_superusers}'
        )

        for row in candidates[:preview_limit]:
            last_seen = row['last_seen'].isoformat() if row['last_seen'] else '-'
            reason_text = ','.join(row['reasons'])
            self.stdout.write(
                f"candidate token_key={str(row['token_key'])[:8]}... user={row['username']} reasons={reason_text} "
                f"created={row['created'].isoformat()} last_seen={last_seen}"
            )
        if preview_limit < len(candidates):
            self.stdout.write(f'... and {len(candidates) - preview_limit} more candidate(s).')

        if dry_run:
            self.stdout.write('Dry-run mode. No tokens revoked.')
            return

        candidate_keys = [row['token_key'] for row in candidates]
        if not candidate_keys:
            self.stdout.write(self.style.SUCCESS('No tokens matched lifecycle revocation policy.'))
            return

        Token.objects.filter(pk__in=candidate_keys).delete()
        self.stdout.write(self.style.SUCCESS(f'Revoked tokens: {len(candidate_keys)}'))
