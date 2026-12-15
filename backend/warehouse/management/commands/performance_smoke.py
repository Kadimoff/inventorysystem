import math
import statistics
import time
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError
from django.test import Client
from rest_framework_simplejwt.tokens import AccessToken

from warehouse.models import InventoryBalance, Location, Product, Student

DEFAULT_ENDPOINT = '/api/v2/products/?limit=10'


class Command(BaseCommand):
    help = 'Run lightweight API performance smoke check.'

    def add_arguments(self, parser):
        parser.add_argument('--iterations', type=int, default=5, help='Number of requests (default: 5).')
        parser.add_argument('--endpoint', default=DEFAULT_ENDPOINT, help='Endpoint path for smoke check.')
        parser.add_argument('--max-avg-ms', type=float, default=800.0, help='Fail if average latency exceeds this value.')
        parser.add_argument('--max-p95-ms', type=float, default=1200.0, help='Fail if p95 latency exceeds this value.')

    def _ensure_seed_data(self):
        location, _ = Location.objects.get_or_create(name='Perf Smoke Anbar')
        product, created = Product.objects.get_or_create(
            sku='PERF-SMOKE-1',
            defaults={
                'name': 'Perf Smoke Product',
                'unit': 'ədəd',
                'price': Decimal('1.00'),
            },
        )
        if created:
            InventoryBalance.objects.create(
                product=product,
                location=location,
                quantity=Decimal('50'),
            )

    def _ensure_student_access_token(self):
        # API v2 serves approved portal students; the probe account is one of them.
        user, created = User.objects.get_or_create(username='perf_smoke_student')
        if created:
            user.set_unusable_password()
            user.save(update_fields=['password'])
        Student.objects.update_or_create(
            user=user,
            defaults={
                'full_name': 'Perf Smoke Student',
                'account_status': Student.AccountStatus.APPROVED,
            },
        )
        return str(AccessToken.for_user(user))

    def handle(self, *args, **options):
        iterations = max(int(options.get('iterations') or 0), 1)
        endpoint = (options.get('endpoint') or DEFAULT_ENDPOINT).strip() or DEFAULT_ENDPOINT
        max_avg_ms = float(options.get('max_avg_ms') or 800.0)
        max_p95_ms = float(options.get('max_p95_ms') or 1200.0)

        self._ensure_seed_data()
        access_token = self._ensure_student_access_token()
        client = Client()

        latencies = []
        for _ in range(iterations):
            started = time.monotonic()
            response = client.get(
                endpoint,
                HTTP_AUTHORIZATION=f'Bearer {access_token}',
                HTTP_HOST='localhost',
            )
            elapsed_ms = max((time.monotonic() - started) * 1000.0, 0.0)
            if response.status_code != 200:
                raise CommandError(
                    f'Performance smoke endpoint failed: status={response.status_code} endpoint={endpoint}'
                )
            latencies.append(elapsed_ms)

        avg_ms = statistics.fmean(latencies)
        sorted_latencies = sorted(latencies)
        p95_idx = max(math.ceil(len(sorted_latencies) * 0.95) - 1, 0)
        p95_ms = sorted_latencies[p95_idx]

        self.stdout.write(f'performance_smoke endpoint={endpoint} iterations={iterations}')
        self.stdout.write(f'avg_ms={avg_ms:.2f} p95_ms={p95_ms:.2f}')

        if avg_ms > max_avg_ms or p95_ms > max_p95_ms:
            raise CommandError(
                f'Performance threshold exceeded: avg={avg_ms:.2f}ms (limit {max_avg_ms:.2f}), '
                f'p95={p95_ms:.2f}ms (limit {max_p95_ms:.2f})'
            )

        self.stdout.write(self.style.SUCCESS('Performance smoke passed.'))
