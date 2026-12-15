from io import StringIO
from types import SimpleNamespace
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase


class PerformanceSmokeCommandTests(TestCase):
    @patch('warehouse.management.commands.performance_smoke.time.monotonic')
    @patch('warehouse.management.commands.performance_smoke.Client.get')
    def test_performance_smoke_success(self, mock_get, mock_monotonic):
        mock_get.return_value = SimpleNamespace(status_code=200)
        mock_monotonic.side_effect = [0.0, 0.04, 0.10, 0.16]

        out = StringIO()
        call_command(
            'performance_smoke',
            '--iterations',
            '2',
            '--max-avg-ms',
            '500',
            '--max-p95-ms',
            '700',
            stdout=out,
        )
        self.assertIn('Performance smoke passed.', out.getvalue())

    @patch('warehouse.management.commands.performance_smoke.Client.get')
    def test_performance_smoke_fails_for_bad_status(self, mock_get):
        mock_get.return_value = SimpleNamespace(status_code=500)
        with self.assertRaises(CommandError):
            call_command('performance_smoke', '--iterations', '1')

    def test_performance_smoke_authenticates_against_real_v2_products(self):
        out = StringIO()
        call_command(
            'performance_smoke',
            '--iterations',
            '1',
            '--max-avg-ms',
            '60000',
            '--max-p95-ms',
            '60000',
            stdout=out,
        )
        self.assertIn('endpoint=/api/v2/products/?limit=10', out.getvalue())
        self.assertIn('Performance smoke passed.', out.getvalue())
