from io import StringIO
from types import SimpleNamespace
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase


class HealthSloGateCommandTests(TestCase):
    @patch('warehouse.management.commands.health_slo_gate.time.monotonic')
    @patch('warehouse.management.commands.health_slo_gate.Client.get')
    def test_health_slo_gate_success(self, mock_get, mock_monotonic):
        mock_get.return_value = SimpleNamespace(
            status_code=200,
            json=lambda: {'data': {'status': 'ok', 'version': 'v2'}},
        )
        mock_monotonic.side_effect = [0.0, 0.01]

        out = StringIO()
        call_command(
            'health_slo_gate',
            '--iterations',
            '1',
            '--max-avg-ms',
            '500',
            '--max-p95-ms',
            '700',
            '--max-error-rate',
            '0',
            stdout=out,
        )
        self.assertIn('[v2] samples=1 errors=0', out.getvalue())
        self.assertIn('Health SLO gate passed.', out.getvalue())

    @patch('warehouse.management.commands.health_slo_gate.time.monotonic')
    @patch('warehouse.management.commands.health_slo_gate.Client.get')
    def test_health_slo_gate_fails_on_error_rate(self, mock_get, mock_monotonic):
        mock_get.side_effect = [
            SimpleNamespace(status_code=200, json=lambda: {'data': {'status': 'ok'}}),
            SimpleNamespace(status_code=500, json=lambda: {}),
        ]
        mock_monotonic.side_effect = [0.0, 0.01, 0.02, 0.03]

        with self.assertRaises(CommandError):
            call_command(
                'health_slo_gate',
                '--iterations',
                '2',
                '--max-avg-ms',
                '500',
                '--max-p95-ms',
                '700',
                '--max-error-rate',
                '0',
            )

    def test_health_slo_gate_hits_real_v2_health_endpoint(self):
        out = StringIO()
        call_command('health_slo_gate', '--iterations', '1', stdout=out)
        self.assertIn('Health SLO gate passed.', out.getvalue())
