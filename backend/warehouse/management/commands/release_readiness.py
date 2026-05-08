import subprocess
import sys
from pathlib import Path

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = 'Run release readiness gate checks for enterprise go-live.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--target',
            choices=['dev', 'prod'],
            default='prod',
            help='Validation profile (default: prod).',
        )
        parser.add_argument(
            '--require-redis',
            action='store_true',
            help='Fail if Redis cache backend is not configured.',
        )
        parser.add_argument(
            '--skip-checker',
            action='store_true',
            help='Skip checker.py stage.',
        )
        parser.add_argument(
            '--run-tests',
            action='store_true',
            help='Run Django tests as final stage.',
        )
        parser.add_argument(
            '--tests',
            action='append',
            default=[],
            help='Test label (repeatable) used with --run-tests.',
        )
        parser.add_argument(
            '--no-test-keepdb',
            action='store_true',
            help='Recreate the test database instead of reusing it with keepdb.',
        )
        parser.add_argument(
            '--run-performance-smoke',
            action='store_true',
            help='Run performance_smoke stage.',
        )
        parser.add_argument(
            '--performance-iterations',
            type=int,
            default=5,
            help='Iterations for performance_smoke (default: 5).',
        )
        parser.add_argument(
            '--performance-max-avg-ms',
            type=float,
            default=800.0,
            help='Max average latency for performance_smoke.',
        )
        parser.add_argument(
            '--performance-max-p95-ms',
            type=float,
            default=1200.0,
            help='Max p95 latency for performance_smoke.',
        )
        parser.add_argument(
            '--run-token-governance',
            action='store_true',
            help='Run enforce_token_lifecycle stage.',
        )
        parser.add_argument(
            '--token-governance-apply',
            action='store_true',
            help='With --run-token-governance, revoke tokens instead of dry-run.',
        )
        parser.add_argument(
            '--token-max-age-days',
            type=int,
            default=int(getattr(settings, 'API_TOKEN_MAX_AGE_DAYS', 180)),
            help='Maximum token age for token governance stage.',
        )
        parser.add_argument(
            '--token-inactive-days',
            type=int,
            default=int(getattr(settings, 'API_TOKEN_INACTIVITY_DAYS', 90)),
            help='Maximum API inactivity window for token governance stage.',
        )
        parser.add_argument(
            '--token-include-superusers',
            action='store_true',
            help='Include superusers in token governance revocation policy.',
        )
        parser.add_argument(
            '--run-health-slo',
            action='store_true',
            help='Run health_slo_gate stage.',
        )
        parser.add_argument(
            '--health-slo-iterations',
            type=int,
            default=int(getattr(settings, 'API_HEALTH_SLO_ITERATIONS', 3)),
            help='Iterations for health_slo_gate.',
        )
        parser.add_argument(
            '--health-slo-max-avg-ms',
            type=float,
            default=float(getattr(settings, 'API_HEALTH_SLO_MAX_AVG_MS', 800.0)),
            help='Maximum average latency for health_slo_gate.',
        )
        parser.add_argument(
            '--health-slo-max-p95-ms',
            type=float,
            default=float(getattr(settings, 'API_HEALTH_SLO_MAX_P95_MS', 1200.0)),
            help='Maximum p95 latency for health_slo_gate.',
        )
        parser.add_argument(
            '--health-slo-max-error-rate',
            type=float,
            default=float(getattr(settings, 'API_HEALTH_SLO_MAX_ERROR_RATE', 0.0)),
            help='Maximum error ratio for health_slo_gate (0..1).',
        )

    def _run_step(self, title, fn):
        self.stdout.write(f'[release_readiness] {title} ...')
        try:
            fn()
        except Exception as exc:
            raise CommandError(f'[release_readiness] {title} failed: {exc}') from exc
        self.stdout.write(self.style.SUCCESS(f'[release_readiness] {title}: OK'))

    def _run_checker(self):
        checker_path = Path(settings.BASE_DIR) / 'checker.py'
        result = subprocess.run(
            [sys.executable, str(checker_path)],
            cwd=str(settings.BASE_DIR),
            check=False,
        )
        if result.returncode != 0:
            raise CommandError(f'checker.py failed with code {result.returncode}')

    def _is_postgres(self):
        engine = settings.DATABASES.get('default', {}).get('ENGINE', '')
        return 'postgresql' in engine

    def _is_redis_cache(self):
        backend = settings.CACHES.get('default', {}).get('BACKEND', '')
        return 'RedisCache' in backend

    def _collect_issues(self, *, target, require_redis):
        issues = []
        warnings = []

        if target == 'prod':
            if settings.DEBUG:
                issues.append('DEBUG production üçün false olmalıdır.')
            if (
                settings.SECRET_KEY == 'dev-secret-key'
                or len(settings.SECRET_KEY) < 50
                or len(set(settings.SECRET_KEY)) < 8
            ):
                issues.append('DJANGO_SECRET_KEY production üçün zəif və ya default dəyərdədir.')
            if not settings.ALLOWED_HOSTS:
                issues.append('ALLOWED_HOSTS boşdur.')
            if not settings.SESSION_COOKIE_SECURE:
                issues.append('SESSION_COOKIE_SECURE=1 olmalıdır.')
            if not settings.CSRF_COOKIE_SECURE:
                issues.append('CSRF_COOKIE_SECURE=1 olmalıdır.')
            if not self._is_postgres():
                issues.append('Production target üçün PostgreSQL tələb olunur.')
            if not (getattr(settings, 'API_CORS_ALLOWED_ORIGINS', []) or []):
                issues.append('API_CORS_ALLOWED_ORIGINS boşdur.')
        else:
            if settings.DEBUG:
                warnings.append('DEBUG=true (dev profile üçün normaldır).')
            if not self._is_postgres():
                warnings.append('PostgreSQL aktiv deyil (dev profile).')

        if require_redis and not self._is_redis_cache():
            issues.append('Redis cache backend tələb olunur, amma aktiv deyil.')
        elif not self._is_redis_cache():
            warnings.append('Redis cache backend aktiv deyil (locmem istifadə olunur).')

        if int(getattr(settings, 'API_REQUEST_LOG_RETENTION_DAYS', 0) or 0) < 1:
            issues.append('API_REQUEST_LOG_RETENTION_DAYS ən az 1 olmalıdır.')
        if int(getattr(settings, 'API_IDEMPOTENCY_RETENTION_DAYS', 0) or 0) < 1:
            issues.append('API_IDEMPOTENCY_RETENTION_DAYS ən az 1 olmalıdır.')
        if int(getattr(settings, 'AUDIT_LOG_RETENTION_DAYS', 0) or 0) < 1:
            issues.append('AUDIT_LOG_RETENTION_DAYS ən az 1 olmalıdır.')
        if int(getattr(settings, 'API_TOKEN_MAX_AGE_DAYS', 0) or 0) < 1:
            issues.append('API_TOKEN_MAX_AGE_DAYS ən az 1 olmalıdır.')
        if int(getattr(settings, 'API_TOKEN_INACTIVITY_DAYS', 0) or 0) < 1:
            issues.append('API_TOKEN_INACTIVITY_DAYS ən az 1 olmalıdır.')
        if int(getattr(settings, 'API_HEALTH_SLO_ITERATIONS', 0) or 0) < 1:
            issues.append('API_HEALTH_SLO_ITERATIONS ən az 1 olmalıdır.')
        if float(getattr(settings, 'API_HEALTH_SLO_MAX_AVG_MS', 0) or 0) <= 0:
            issues.append('API_HEALTH_SLO_MAX_AVG_MS 0-dan böyük olmalıdır.')
        if float(getattr(settings, 'API_HEALTH_SLO_MAX_P95_MS', 0) or 0) <= 0:
            issues.append('API_HEALTH_SLO_MAX_P95_MS 0-dan böyük olmalıdır.')
        error_ratio = float(getattr(settings, 'API_HEALTH_SLO_MAX_ERROR_RATE', 0) or 0)
        if error_ratio < 0 or error_ratio > 1:
            issues.append('API_HEALTH_SLO_MAX_ERROR_RATE 0 ilə 1 arasında olmalıdır.')

        return issues, warnings

    def handle(self, *args, **options):
        target = options.get('target') or 'prod'
        require_redis = bool(options.get('require_redis'))
        skip_checker = bool(options.get('skip_checker'))
        run_tests = bool(options.get('run_tests'))
        test_labels = options.get('tests') or ['warehouse.tests']
        test_keepdb = not bool(options.get('no_test_keepdb'))
        test_verbosity = max(int(options.get('verbosity') or 1), 0)
        run_performance_smoke = bool(options.get('run_performance_smoke'))
        performance_iterations = max(int(options.get('performance_iterations') or 0), 1)
        performance_max_avg_ms = float(options.get('performance_max_avg_ms') or 800.0)
        performance_max_p95_ms = float(options.get('performance_max_p95_ms') or 1200.0)
        run_token_governance = bool(options.get('run_token_governance'))
        token_governance_apply = bool(options.get('token_governance_apply'))
        token_max_age_days = max(int(options.get('token_max_age_days') or 0), 1)
        token_inactive_days = max(int(options.get('token_inactive_days') or 0), 1)
        token_include_superusers = bool(options.get('token_include_superusers'))
        run_health_slo = bool(options.get('run_health_slo'))
        health_slo_iterations = max(int(options.get('health_slo_iterations') or 0), 1)
        health_slo_max_avg_ms = float(options.get('health_slo_max_avg_ms') or 800.0)
        health_slo_max_p95_ms = float(options.get('health_slo_max_p95_ms') or 1200.0)
        health_slo_max_error_rate = float(options.get('health_slo_max_error_rate') or 0.0)

        issues, warnings = self._collect_issues(target=target, require_redis=require_redis)
        for row in warnings:
            self.stdout.write(self.style.WARNING(f'[release_readiness] WARNING: {row}'))
        if issues:
            for row in issues:
                self.stdout.write(self.style.ERROR(f'[release_readiness] ERROR: {row}'))
            raise CommandError(f'Release readiness failed: {len(issues)} issue(s).')

        self._run_step('Django check', lambda: call_command('check'))
        self._run_step('Security check', lambda: call_command('check', tags=['security']))
        self._run_step(
            'Migration drift check',
            lambda: call_command('makemigrations', dry_run=True, check=True, verbosity=1),
        )
        self._run_step('Governance retention dry-run', lambda: call_command('enforce_governance_retention', dry_run=True))
        if run_performance_smoke:
            self._run_step(
                'Performance smoke',
                lambda: call_command(
                    'performance_smoke',
                    iterations=performance_iterations,
                    max_avg_ms=performance_max_avg_ms,
                    max_p95_ms=performance_max_p95_ms,
                ),
            )
        if run_token_governance:
            self._run_step(
                'Token lifecycle governance',
                lambda: call_command(
                    'enforce_token_lifecycle',
                    dry_run=not token_governance_apply,
                    max_age_days=token_max_age_days,
                    inactive_days=token_inactive_days,
                    include_superusers=token_include_superusers,
                ),
            )
        if run_health_slo:
            self._run_step(
                'Health SLO gate',
                lambda: call_command(
                    'health_slo_gate',
                    iterations=health_slo_iterations,
                    max_avg_ms=health_slo_max_avg_ms,
                    max_p95_ms=health_slo_max_p95_ms,
                    max_error_rate=health_slo_max_error_rate,
                ),
            )
        if not skip_checker:
            self._run_step('Domain checker', self._run_checker)
        if run_tests:
            self._run_step(
                f'Tests ({", ".join(test_labels)})',
                lambda: call_command(
                    'test',
                    *test_labels,
                    verbosity=test_verbosity,
                    keepdb=test_keepdb,
                    interactive=False,
                ),
            )

        self.stdout.write(self.style.SUCCESS('[release_readiness] Release gate passed.'))
