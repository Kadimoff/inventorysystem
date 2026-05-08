from io import StringIO
from types import SimpleNamespace
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase


class HealthSloGateCommandTests(TestCase):
    @patch('warehouse.management.commands.health_slo_gate.time.monotonic')
    @patch('warehouse.management.commands.health_slo_gate.Client.post')
    @patch('warehouse.management.commands.health_slo_gate.Client.get')
    def test_health_slo_gate_success(self, mock_get, mock_post, mock_monotonic):
        mock_get.return_value = SimpleNamespace(status_code=200, json=lambda: {'ok': True})
        mock_post.return_value = SimpleNamespace(
            status_code=200,
            json=lambda: {'data': {'health': {'version': 'v1'}}},
        )
        mock_monotonic.side_effect = [0.0, 0.01, 0.02, 0.03, 0.04, 0.05]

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
        self.assertIn('Health SLO gate passed.', out.getvalue())

    @patch('warehouse.management.commands.health_slo_gate.time.monotonic')
    @patch('warehouse.management.commands.health_slo_gate.Client.post')
    @patch('warehouse.management.commands.health_slo_gate.Client.get')
    def test_health_slo_gate_fails_on_error_rate(self, mock_get, mock_post, mock_monotonic):
        mock_get.side_effect = [
            SimpleNamespace(status_code=200, json=lambda: {'ok': True}),
            SimpleNamespace(status_code=500, json=lambda: {'ok': False}),
        ]
        mock_post.return_value = SimpleNamespace(
            status_code=200,
            json=lambda: {'data': {'health': {'version': 'v1'}}},
        )
        mock_monotonic.side_effect = [0.0, 0.01, 0.02, 0.03, 0.04, 0.05]

        with self.assertRaises(CommandError):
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
            )
