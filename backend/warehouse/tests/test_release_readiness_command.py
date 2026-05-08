from types import SimpleNamespace
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings


class ReleaseReadinessCommandTests(TestCase):
    @override_settings(
        DEBUG=False,
        SECRET_KEY='prod-secret-value-with-enough-length-and-entropy-123456789',
        ALLOWED_HOSTS=['example.com'],
        SESSION_COOKIE_SECURE=True,
        CSRF_COOKIE_SECURE=True,
        DATABASES={'default': {'ENGINE': 'django.db.backends.postgresql', 'NAME': 'inventory'}},
        CACHES={'default': {'BACKEND': 'django.core.cache.backends.redis.RedisCache', 'LOCATION': 'redis://localhost:6379/1'}},
        API_CORS_ALLOWED_ORIGINS=['https://frontend.example'],
        API_REQUEST_LOG_RETENTION_DAYS=30,
        AUDIT_LOG_RETENTION_DAYS=365,
    )
    @patch('warehouse.management.commands.release_readiness.subprocess.run')
    @patch('warehouse.management.commands.release_readiness.call_command')
    def test_prod_profile_runs_all_stages(self, mock_call_command, mock_subprocess_run):
        mock_subprocess_run.return_value = SimpleNamespace(returncode=0)

        call_command('release_readiness', '--target', 'prod', '--require-redis')

        self.assertEqual(mock_call_command.call_args_list[0].args, ('check',))
        self.assertEqual(mock_call_command.call_args_list[1].args, ('check',))
        self.assertEqual(mock_call_command.call_args_list[1].kwargs, {'tags': ['security']})
        self.assertEqual(mock_call_command.call_args_list[2].args, ('makemigrations',))
        self.assertEqual(
            mock_call_command.call_args_list[2].kwargs,
            {'dry_run': True, 'check': True, 'verbosity': 1},
        )
        self.assertEqual(mock_call_command.call_args_list[3].args, ('enforce_governance_retention',))
        self.assertEqual(mock_call_command.call_args_list[3].kwargs, {'dry_run': True})
        self.assertEqual(mock_subprocess_run.call_count, 1)

    @override_settings(
        DEBUG=False,
        SECRET_KEY='prod-secret-value-with-enough-length-and-entropy-123456789',
        ALLOWED_HOSTS=['example.com'],
        SESSION_COOKIE_SECURE=True,
        CSRF_COOKIE_SECURE=True,
        DATABASES={'default': {'ENGINE': 'django.db.backends.postgresql', 'NAME': 'inventory'}},
        CACHES={'default': {'BACKEND': 'django.core.cache.backends.redis.RedisCache', 'LOCATION': 'redis://localhost:6379/1'}},
        API_CORS_ALLOWED_ORIGINS=['https://frontend.example'],
        API_REQUEST_LOG_RETENTION_DAYS=30,
        API_IDEMPOTENCY_RETENTION_DAYS=30,
        API_TOKEN_MAX_AGE_DAYS=180,
        API_TOKEN_INACTIVITY_DAYS=90,
        API_HEALTH_SLO_ITERATIONS=3,
        API_HEALTH_SLO_MAX_AVG_MS=800,
        API_HEALTH_SLO_MAX_P95_MS=1200,
        API_HEALTH_SLO_MAX_ERROR_RATE=0,
        AUDIT_LOG_RETENTION_DAYS=365,
    )
    @patch('warehouse.management.commands.release_readiness.call_command')
    def test_run_tests_uses_keepdb_and_non_interactive_by_default(self, mock_call_command):
        call_command('release_readiness', '--target', 'prod', '--require-redis', '--skip-checker', '--run-tests')

        test_calls = [row for row in mock_call_command.call_args_list if row.args[:1] == ('test',)]
        self.assertEqual(len(test_calls), 1)
        self.assertEqual(test_calls[0].kwargs['keepdb'], True)
        self.assertEqual(test_calls[0].kwargs['interactive'], False)

    @override_settings(
        DEBUG=True,
        SECRET_KEY='dev-secret-key',
        ALLOWED_HOSTS=[],
        DATABASES={'default': {'ENGINE': 'django.db.backends.sqlite3', 'NAME': ':memory:'}},
        API_CORS_ALLOWED_ORIGINS=[],
    )
    def test_prod_profile_fails_on_invalid_runtime(self):
        with self.assertRaises(CommandError):
            call_command('release_readiness', '--target', 'prod', '--skip-checker')

    @override_settings(
        DEBUG=True,
        SECRET_KEY='dev-secret-key',
        ALLOWED_HOSTS=[],
        DATABASES={'default': {'ENGINE': 'django.db.backends.sqlite3', 'NAME': ':memory:'}},
        CACHES={'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache', 'LOCATION': 'test'}},
        API_CORS_ALLOWED_ORIGINS=[],
        API_REQUEST_LOG_RETENTION_DAYS=30,
        AUDIT_LOG_RETENTION_DAYS=365,
    )
    @patch('warehouse.management.commands.release_readiness.call_command')
    def test_dev_profile_allows_non_prod_runtime(self, mock_call_command):
        call_command('release_readiness', '--target', 'dev', '--skip-checker')
        self.assertEqual(mock_call_command.call_args_list[0].args, ('check',))

    @override_settings(
        DEBUG=False,
        SECRET_KEY='prod-secret-value-with-enough-length-and-entropy-123456789',
        ALLOWED_HOSTS=['example.com'],
        SESSION_COOKIE_SECURE=True,
        CSRF_COOKIE_SECURE=True,
        DATABASES={'default': {'ENGINE': 'django.db.backends.postgresql', 'NAME': 'inventory'}},
        CACHES={'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache', 'LOCATION': 'test'}},
        API_CORS_ALLOWED_ORIGINS=['https://frontend.example'],
        API_REQUEST_LOG_RETENTION_DAYS=30,
        AUDIT_LOG_RETENTION_DAYS=365,
    )
    def test_require_redis_fails_when_redis_not_configured(self):
        with self.assertRaises(CommandError):
            call_command('release_readiness', '--target', 'prod', '--require-redis', '--skip-checker')

    @override_settings(
        DEBUG=False,
        SECRET_KEY='prod-secret-value-with-enough-length-and-entropy-123456789',
        ALLOWED_HOSTS=['example.com'],
        SESSION_COOKIE_SECURE=True,
        CSRF_COOKIE_SECURE=True,
        DATABASES={'default': {'ENGINE': 'django.db.backends.postgresql', 'NAME': 'inventory'}},
        CACHES={'default': {'BACKEND': 'django.core.cache.backends.redis.RedisCache', 'LOCATION': 'redis://localhost:6379/1'}},
        API_CORS_ALLOWED_ORIGINS=['https://frontend.example'],
        API_REQUEST_LOG_RETENTION_DAYS=30,
        AUDIT_LOG_RETENTION_DAYS=365,
    )
    @patch('warehouse.management.commands.release_readiness.call_command')
    def test_optional_performance_stage(self, mock_call_command):
        call_command(
            'release_readiness',
            '--target',
            'prod',
            '--skip-checker',
            '--run-performance-smoke',
            '--performance-iterations',
            '3',
            '--performance-max-avg-ms',
            '900',
            '--performance-max-p95-ms',
            '1300',
        )

        calls = mock_call_command.call_args_list
        has_performance_smoke = any(
            row.args == ('performance_smoke',)
            and row.kwargs == {'iterations': 3, 'max_avg_ms': 900.0, 'max_p95_ms': 1300.0}
            for row in calls
        )
        self.assertTrue(has_performance_smoke)

    @override_settings(
        DEBUG=False,
        SECRET_KEY='prod-secret-value-with-enough-length-and-entropy-123456789',
        ALLOWED_HOSTS=['example.com'],
        SESSION_COOKIE_SECURE=True,
        CSRF_COOKIE_SECURE=True,
        DATABASES={'default': {'ENGINE': 'django.db.backends.postgresql', 'NAME': 'inventory'}},
        CACHES={'default': {'BACKEND': 'django.core.cache.backends.redis.RedisCache', 'LOCATION': 'redis://localhost:6379/1'}},
        API_CORS_ALLOWED_ORIGINS=['https://frontend.example'],
        API_REQUEST_LOG_RETENTION_DAYS=30,
        API_IDEMPOTENCY_RETENTION_DAYS=0,
        AUDIT_LOG_RETENTION_DAYS=365,
    )
    def test_invalid_idempotency_retention_fails(self):
        with self.assertRaises(CommandError):
            call_command('release_readiness', '--target', 'prod', '--skip-checker')

    @override_settings(
        DEBUG=False,
        SECRET_KEY='prod-secret-value-with-enough-length-and-entropy-123456789',
        ALLOWED_HOSTS=['example.com'],
        SESSION_COOKIE_SECURE=True,
        CSRF_COOKIE_SECURE=True,
        DATABASES={'default': {'ENGINE': 'django.db.backends.postgresql', 'NAME': 'inventory'}},
        CACHES={'default': {'BACKEND': 'django.core.cache.backends.redis.RedisCache', 'LOCATION': 'redis://localhost:6379/1'}},
        API_CORS_ALLOWED_ORIGINS=['https://frontend.example'],
        API_REQUEST_LOG_RETENTION_DAYS=30,
        API_IDEMPOTENCY_RETENTION_DAYS=30,
        API_TOKEN_MAX_AGE_DAYS=180,
        API_TOKEN_INACTIVITY_DAYS=90,
        API_HEALTH_SLO_ITERATIONS=3,
        API_HEALTH_SLO_MAX_AVG_MS=800,
        API_HEALTH_SLO_MAX_P95_MS=1200,
        API_HEALTH_SLO_MAX_ERROR_RATE=0,
        AUDIT_LOG_RETENTION_DAYS=365,
    )
    @patch('warehouse.management.commands.release_readiness.call_command')
    def test_optional_token_governance_and_health_slo_stages(self, mock_call_command):
        call_command(
            'release_readiness',
            '--target',
            'prod',
            '--skip-checker',
            '--run-token-governance',
            '--run-health-slo',
            '--token-max-age-days',
            '120',
            '--token-inactive-days',
            '45',
            '--health-slo-iterations',
            '2',
            '--health-slo-max-avg-ms',
            '900',
            '--health-slo-max-p95-ms',
            '1300',
            '--health-slo-max-error-rate',
            '0.05',
        )

        calls = mock_call_command.call_args_list
        has_token_governance = any(
            row.args == ('enforce_token_lifecycle',)
            and row.kwargs
            == {
                'dry_run': True,
                'max_age_days': 120,
                'inactive_days': 45,
                'include_superusers': False,
            }
            for row in calls
        )
        has_health_slo = any(
            row.args == ('health_slo_gate',)
            and row.kwargs
            == {
                'iterations': 2,
                'max_avg_ms': 900.0,
                'max_p95_ms': 1300.0,
                'max_error_rate': 0.05,
            }
            for row in calls
        )
        self.assertTrue(has_token_governance)
        self.assertTrue(has_health_slo)

    @override_settings(
        DEBUG=False,
        SECRET_KEY='prod-secret-value-with-enough-length-and-entropy-123456789',
        ALLOWED_HOSTS=['example.com'],
        SESSION_COOKIE_SECURE=True,
        CSRF_COOKIE_SECURE=True,
        DATABASES={'default': {'ENGINE': 'django.db.backends.postgresql', 'NAME': 'inventory'}},
        CACHES={'default': {'BACKEND': 'django.core.cache.backends.redis.RedisCache', 'LOCATION': 'redis://localhost:6379/1'}},
        API_CORS_ALLOWED_ORIGINS=['https://frontend.example'],
        API_REQUEST_LOG_RETENTION_DAYS=30,
        API_IDEMPOTENCY_RETENTION_DAYS=30,
        API_TOKEN_MAX_AGE_DAYS=180,
        API_TOKEN_INACTIVITY_DAYS=90,
        API_HEALTH_SLO_ITERATIONS=3,
        API_HEALTH_SLO_MAX_AVG_MS=800,
        API_HEALTH_SLO_MAX_P95_MS=1200,
        API_HEALTH_SLO_MAX_ERROR_RATE=1.2,
        AUDIT_LOG_RETENTION_DAYS=365,
    )
    def test_invalid_health_slo_error_rate_fails(self):
        with self.assertRaises(CommandError):
            call_command('release_readiness', '--target', 'prod', '--skip-checker')
