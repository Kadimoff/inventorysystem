#!/usr/bin/env python3
import os
from pathlib import Path
import sys


def _project_venv_python():
    base_dir = Path(__file__).resolve().parent
    if os.name == 'nt':
        candidate = base_dir / '.venv' / 'Scripts' / 'python.exe'
    else:
        candidate = base_dir / '.venv' / 'bin' / 'python'
    return candidate if candidate.exists() else None


def _reexec_with_project_venv():
    venv_python = _project_venv_python()
    if not venv_python:
        return False
    current_python = Path(sys.executable).absolute() if sys.executable else None
    if current_python == venv_python.absolute():
        return False
    try:
        os.execv(str(venv_python), [str(venv_python), __file__, *sys.argv[1:]])
    except OSError:
        return False
    return True


def main():
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
    try:
        from django.core.management import execute_from_command_line
    except ImportError as exc:
        if _reexec_with_project_venv():
            return
        raise ImportError(
            "Couldn't import Django. Are you sure it's installed and available on your PYTHONPATH?"
        ) from exc
    execute_from_command_line(sys.argv)


if __name__ == '__main__':
    main()
