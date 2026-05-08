from io import StringIO
from types import SimpleNamespace
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase


class CiSmokeCommandTests(TestCase):
    @patch('warehouse.management.commands.ci_smoke.subprocess.run')
    @patch('warehouse.management.commands.ci_smoke.call_command')
    def test_default_pipeline_runs_all_steps(self, mock_call_command, mock_subprocess_run):
        mock_subprocess_run.return_value = SimpleNamespace(returncode=0)
        out = StringIO()

        call_command('ci_smoke', '--tests', 'warehouse.tests.test_api_token_auth', stdout=out)

        self.assertEqual(mock_call_command.call_args_list[0].args, ('check',))
        self.assertEqual(
            mock_call_command.call_args_list[1].args,
            ('makemigrations',),
        )
        self.assertEqual(
            mock_call_command.call_args_list[1].kwargs,
            {'dry_run': True, 'check': True, 'verbosity': 1},
        )
        self.assertEqual(
            mock_call_command.call_args_list[2].args,
            ('test', 'warehouse.tests.test_api_token_auth'),
        )
        self.assertEqual(mock_call_command.call_args_list[2].kwargs, {'verbosity': 1})
        self.assertEqual(mock_subprocess_run.call_count, 1)
        self.assertIn('Pipeline completed successfully', out.getvalue())

    @patch('warehouse.management.commands.ci_smoke.subprocess.run')
    @patch('warehouse.management.commands.ci_smoke.call_command')
    def test_skip_flags_skip_checker_and_tests(self, mock_call_command, mock_subprocess_run):
        out = StringIO()
        call_command('ci_smoke', '--skip-checker', '--skip-tests', stdout=out)

        self.assertEqual(len(mock_call_command.call_args_list), 2)
        self.assertEqual(mock_call_command.call_args_list[0].args, ('check',))
        self.assertEqual(mock_call_command.call_args_list[1].args, ('makemigrations',))
        self.assertEqual(mock_subprocess_run.call_count, 0)
        self.assertIn('Pipeline completed successfully', out.getvalue())

    @patch('warehouse.management.commands.ci_smoke.subprocess.run')
    @patch('warehouse.management.commands.ci_smoke.call_command')
    def test_checker_failure_raises_command_error(self, mock_call_command, mock_subprocess_run):
        mock_subprocess_run.return_value = SimpleNamespace(returncode=1)
        with self.assertRaises(CommandError):
            call_command('ci_smoke', '--skip-tests')
