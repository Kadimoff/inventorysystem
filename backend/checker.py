#!/usr/bin/env python3
import logging
import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


def _project_venv_python():
    if os.name == 'nt':
        candidate = BASE_DIR / '.venv' / 'Scripts' / 'python.exe'
    else:
        candidate = BASE_DIR / '.venv' / 'bin' / 'python'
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


def _bootstrap_django():
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
    try:
        import django  # noqa: WPS433
    except ImportError as exc:
        if _reexec_with_project_venv():
            return
        raise ImportError(
            "Couldn't import Django. Are you sure it's installed and available on your PYTHONPATH?"
        ) from exc
    django.setup()


_bootstrap_django()

from django.core.management import call_command  # noqa: E402
from django.db.models import Count, Q  # noqa: E402

from warehouse.models import DeviceAssignment, InventoryBalance, Product, StockMovement  # noqa: E402
from warehouse.services import check_inventory_consistency  # noqa: E402


logger = logging.getLogger('checker')


def explain_exception(exc):
    msg = str(exc or '').strip()
    lowered = msg.lower()
    if "expected <class 'int'>" in msg or 'expected int' in lowered:
        return 'Bu sahə üçün tam ədəd (məs: 1, 2, 3) gözlənirdi, amma fərqli dəyər gəldi.'
    if msg:
        return msg
    return exc.__class__.__name__


def run():
    issues = 0
    logger.info('Checker started')

    try:
        call_command('check')
        logger.info('Django check: OK')
    except Exception as exc:
        issues += 1
        logger.error('Django check failed: %s', explain_exception(exc), exc_info=True)

    try:
        negatives = InventoryBalance.objects.filter(quantity__lt=0).count()
        if negatives:
            issues += negatives
            logger.error('Negative balances found: %s', negatives)
        else:
            logger.info('Negative balances: 0')
    except Exception as exc:
        issues += 1
        logger.error('Negative balance check failed: %s', explain_exception(exc), exc_info=True)

    try:
        orphan_qs = DeviceAssignment.objects.exclude(product_id__in=Product.objects.values('id'))
        orphan_open = orphan_qs.filter(
            status__in=[DeviceAssignment.Status.ACTIVE, DeviceAssignment.Status.PARTIAL]
        ).count()
        orphan_closed = orphan_qs.exclude(
            status__in=[DeviceAssignment.Status.ACTIVE, DeviceAssignment.Status.PARTIAL]
        ).count()
        if orphan_open:
            issues += orphan_open
            logger.error('Orphan assignments (active/partial, missing product): %s', orphan_open)
        else:
            logger.info('Orphan assignments (active/partial): 0')
        if orphan_closed:
            logger.warning(
                'Orphan assignments (closed history, missing product): %s. '
                'Use repair_orphan_assignments --include-closed --apply to normalize notes.',
                orphan_closed,
            )
    except Exception as exc:
        issues += 1
        logger.error('Orphan assignment check failed: %s', explain_exception(exc), exc_info=True)

    try:
        status_mismatch = DeviceAssignment.objects.filter(
            Q(status=DeviceAssignment.Status.RETURNED, returned_at__isnull=True) |
            Q(~Q(status=DeviceAssignment.Status.RETURNED), returned_at__isnull=False)
        ).count()
        if status_mismatch:
            issues += status_mismatch
            logger.error('Assignment status/returned_at mismatch: %s', status_mismatch)
        else:
            logger.info('Assignment status mismatch: 0')
    except Exception as exc:
        issues += 1
        logger.error('Assignment status check failed: %s', explain_exception(exc), exc_info=True)

    try:
        sign_issues = StockMovement.objects.filter(
            Q(movement_type=StockMovement.MovementType.IN, quantity__lt=0) |
            Q(movement_type=StockMovement.MovementType.OUT, quantity__gt=0) |
            Q(movement_type=StockMovement.MovementType.DEFECT, quantity__gt=0) |
            Q(movement_type=StockMovement.MovementType.DEFECT_RETURN, quantity__lt=0)
        ).count()
        if sign_issues:
            issues += sign_issues
            logger.error('Movement sign issues: %s', sign_issues)
        else:
            logger.info('Movement sign issues: 0')
    except Exception as exc:
        issues += 1
        logger.error('Movement sign check failed: %s', explain_exception(exc), exc_info=True)

    try:
        consistency = check_inventory_consistency()
        if consistency:
            issues += len(consistency)
            logger.error('Inventory consistency mismatches: %s', len(consistency))
            for row in consistency[:20]:
                logger.error(
                    'Mismatch product=%s location=%s balance=%s movement=%s diff=%s',
                    row.get('product'),
                    row.get('location'),
                    row.get('balance_quantity'),
                    row.get('movement_quantity'),
                    row.get('difference'),
                )
        else:
            logger.info('Inventory consistency mismatches: 0')
    except Exception as exc:
        issues += 1
        logger.error('Inventory consistency check failed: %s', explain_exception(exc), exc_info=True)

    try:
        duplicated_sku = (
            Product.objects.values('sku')
            .annotate(c=Count('id'))
            .filter(c__gt=1)
            .count()
        )
        if duplicated_sku:
            issues += duplicated_sku
            logger.error('Duplicate SKU entries found: %s', duplicated_sku)
        else:
            logger.info('Duplicate SKU entries: 0')
    except Exception as exc:
        issues += 1
        logger.error('Duplicate SKU check failed: %s', explain_exception(exc), exc_info=True)

    logger.info('Checker finished. Total issues: %s', issues)
    return 0 if issues == 0 else 1


if __name__ == '__main__':
    logs_dir = BASE_DIR / 'logs'
    logs_dir.mkdir(exist_ok=True)
    sys.exit(run())
