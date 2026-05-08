import subprocess
import sys
from pathlib import Path

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = 'Run enterprise CI smoke pipeline (check, migrations, checker, tests).'

    def add_arguments(self, parser):
        parser.add_argument(
            '--skip-checker',
            action='store_true',
            help='Skip checker.py stage.',
        )
        parser.add_argument(
            '--skip-tests',
            action='store_true',
            help='Skip Django test stage.',
        )
        parser.add_argument(
            '--tests',
            action='append',
            default=[],
            help='Test label (repeatable). Default: warehouse.tests',
        )

    def _run_step(self, title, fn):
        self.stdout.write(f'[ci_smoke] {title} ...')
        try:
            fn()
        except Exception as exc:
            raise CommandError(f'[ci_smoke] {title} failed: {exc}') from exc
        self.stdout.write(self.style.SUCCESS(f'[ci_smoke] {title}: OK'))

    def _run_checker(self):
        checker_path = Path(settings.BASE_DIR) / 'checker.py'
        result = subprocess.run(
            [sys.executable, str(checker_path)],
            cwd=str(settings.BASE_DIR),
            check=False,
        )
        if result.returncode != 0:
            raise CommandError(f'checker.py failed with code {result.returncode}')

    def handle(self, *args, **options):
        skip_checker = bool(options.get('skip_checker'))
        skip_tests = bool(options.get('skip_tests'))
        test_labels = options.get('tests') or ['warehouse.tests']
        test_verbosity = max(int(options.get('verbosity') or 1), 0)

        self._run_step('Django check', lambda: call_command('check'))
        self._run_step(
            'Migration drift check',
            lambda: call_command('makemigrations', dry_run=True, check=True, verbosity=1),
        )
        if not skip_checker:
            self._run_step('Domain checker', self._run_checker)
        if not skip_tests:
            self._run_step(
                f'Tests ({", ".join(test_labels)})',
                lambda: call_command('test', *test_labels, verbosity=test_verbosity),
            )

        self.stdout.write(self.style.SUCCESS('[ci_smoke] Pipeline completed successfully.'))
