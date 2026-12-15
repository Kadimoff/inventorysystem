import math
import statistics
import time

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.test import Client


class Command(BaseCommand):
    help = 'Run API health/readiness SLO gate (API v2).'

    def add_arguments(self, parser):
        parser.add_argument(
            '--iterations',
            type=int,
            default=int(getattr(settings, 'API_HEALTH_SLO_ITERATIONS', 3)),
            help='Number of checks per endpoint (default from settings).',
        )
        parser.add_argument(
            '--max-avg-ms',
            type=float,
            default=float(getattr(settings, 'API_HEALTH_SLO_MAX_AVG_MS', 800.0)),
            help='Fail if endpoint average latency exceeds this value.',
        )
        parser.add_argument(
            '--max-p95-ms',
            type=float,
            default=float(getattr(settings, 'API_HEALTH_SLO_MAX_P95_MS', 1200.0)),
            help='Fail if endpoint p95 latency exceeds this value.',
        )
        parser.add_argument(
            '--max-error-rate',
            type=float,
            default=float(getattr(settings, 'API_HEALTH_SLO_MAX_ERROR_RATE', 0.0)),
            help='Fail if endpoint error ratio exceeds this value (0..1).',
        )

    def _p95(self, values):
        if not values:
            return 0.0
        rows = sorted(values)
        idx = max(math.ceil(len(rows) * 0.95) - 1, 0)
        return rows[idx]

    def _check_v2_health(self, client):
        response = client.get('/api/v2/health/', HTTP_HOST='localhost')
        if response.status_code != 200:
            return False, f'status={response.status_code}'
        try:
            body = response.json()
        except Exception:
            return False, 'invalid_json'
        if ((body.get('data') or {}).get('status')) != 'ok':
            return False, 'status_not_ok'
        return True, ''

    def handle(self, *args, **options):
        iterations = int(options.get('iterations') or 0)
        max_avg_ms = float(options.get('max_avg_ms') or 0)
        max_p95_ms = float(options.get('max_p95_ms') or 0)
        max_error_rate = float(options.get('max_error_rate') or 0)

        if iterations < 1:
            raise CommandError('iterations ən az 1 olmalıdır.')
        if max_avg_ms <= 0:
            raise CommandError('max-avg-ms 0-dan böyük olmalıdır.')
        if max_p95_ms <= 0:
            raise CommandError('max-p95-ms 0-dan böyük olmalıdır.')
        if max_error_rate < 0 or max_error_rate > 1:
            raise CommandError('max-error-rate 0 ilə 1 arasında olmalıdır.')

        self.stdout.write(
            f'health_slo_gate iterations={iterations} max_avg_ms={max_avg_ms:.2f} '
            f'max_p95_ms={max_p95_ms:.2f} max_error_rate={max_error_rate:.3f}'
        )

        client = Client()
        checks = [
            ('v2', self._check_v2_health),
        ]
        metrics = {
            name: {'durations': [], 'errors': 0, 'error_details': {}}
            for name, _ in checks
        }

        for _ in range(iterations):
            for name, check_fn in checks:
                started = time.monotonic()
                is_ok, reason = check_fn(client)
                elapsed_ms = max((time.monotonic() - started) * 1000.0, 0.0)
                metrics[name]['durations'].append(elapsed_ms)
                if not is_ok:
                    metrics[name]['errors'] += 1
                    details = metrics[name]['error_details']
                    details[reason] = int(details.get(reason, 0)) + 1

        failed = []
        for name, _ in checks:
            durations = metrics[name]['durations']
            errors = int(metrics[name]['errors'])
            sample_count = len(durations)
            error_rate = (errors / sample_count) if sample_count else 1.0
            avg_ms = statistics.fmean(durations) if durations else 0.0
            p95_ms = self._p95(durations)
            self.stdout.write(
                f'[{name}] samples={sample_count} errors={errors} '
                f'avg_ms={avg_ms:.2f} p95_ms={p95_ms:.2f} error_rate={error_rate:.3f}'
            )

            if error_rate > max_error_rate:
                failed.append(
                    f'{name}: error_rate={error_rate:.3f} > {max_error_rate:.3f} '
                    f"details={metrics[name]['error_details']}"
                )
            if avg_ms > max_avg_ms:
                failed.append(f'{name}: avg_ms={avg_ms:.2f} > {max_avg_ms:.2f}')
            if p95_ms > max_p95_ms:
                failed.append(f'{name}: p95_ms={p95_ms:.2f} > {max_p95_ms:.2f}')

        if failed:
            raise CommandError('Health SLO gate failed: ' + '; '.join(failed))

        self.stdout.write(self.style.SUCCESS('Health SLO gate passed.'))
