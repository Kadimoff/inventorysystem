import csv
from datetime import datetime, time
from io import StringIO

from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime

from .models import ApiRequestLog


ALLOWED_FRAMEWORKS = {'rest', 'drf', 'graphql'}
ALLOWED_ORDER = {'asc', 'desc'}


def _aware(dt):
    if timezone.is_naive(dt):
        return timezone.make_aware(dt, timezone.get_current_timezone())
    return dt


def _parse_datetime_value(raw_value, *, field_name, end_of_day=False):
    value = (raw_value or '').strip()
    if not value:
        return None
    dt = parse_datetime(value)
    if dt is not None:
        return _aware(dt)
    parsed_date = parse_date(value)
    if parsed_date is not None:
        if end_of_day:
            return _aware(datetime.combine(parsed_date, time.max))
        return _aware(datetime.combine(parsed_date, time.min))
    raise ValueError(f'{field_name} yanlışdır.')


def _normalize_framework(raw_framework):
    value = (raw_framework or '').strip().lower()
    if not value:
        return ''
    if value not in ALLOWED_FRAMEWORKS:
        raise ValueError('framework yanlışdır.')
    return value


def _normalize_order(raw_order):
    value = (raw_order or 'desc').strip().lower()
    if value not in ALLOWED_ORDER:
        raise ValueError('order yanlışdır. asc və ya desc olmalıdır.')
    return value


def _normalize_status_code(raw_status):
    if raw_status is None:
        return None
    if isinstance(raw_status, int):
        return raw_status
    value = str(raw_status).strip()
    if not value:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        raise ValueError('status_code yanlışdır.')


def build_request_log_queryset(
    *,
    request_id='',
    framework='',
    endpoint='',
    status_code=None,
    created_from='',
    created_to='',
    order='desc',
):
    request_id_value = (request_id or '').strip()
    framework_value = _normalize_framework(framework)
    endpoint_value = (endpoint or '').strip()
    status_code_value = _normalize_status_code(status_code)
    created_from_value = _parse_datetime_value(created_from, field_name='created_from')
    created_to_value = _parse_datetime_value(created_to, field_name='created_to', end_of_day=True)
    order_value = _normalize_order(order)

    if created_from_value and created_to_value and created_from_value > created_to_value:
        raise ValueError('created_from created_to-dan böyük ola bilməz.')

    qs = ApiRequestLog.objects.select_related('user')
    if request_id_value:
        qs = qs.filter(request_id=request_id_value)
    if framework_value:
        qs = qs.filter(framework=framework_value)
    if endpoint_value:
        qs = qs.filter(endpoint__icontains=endpoint_value)
    if status_code_value is not None:
        qs = qs.filter(status_code=status_code_value)
    if created_from_value is not None:
        qs = qs.filter(created_at__gte=created_from_value)
    if created_to_value is not None:
        qs = qs.filter(created_at__lte=created_to_value)

    if order_value == 'asc':
        qs = qs.order_by('created_at')
    else:
        qs = qs.order_by('-created_at')
    return qs


def serialize_request_logs(rows):
    return [
        {
            'id': row.id,
            'framework': row.framework,
            'endpoint': row.endpoint,
            'method': row.method,
            'request_id': row.request_id,
            'status_code': row.status_code,
            'duration_ms': row.duration_ms,
            'ip_address': row.ip_address or '',
            'username': row.user.username if row.user else '',
            'created_at': row.created_at.isoformat(),
        }
        for row in rows
    ]


def render_request_logs_csv(rows):
    output = StringIO()
    writer = csv.writer(output)
    writer.writerow([
        'id',
        'framework',
        'endpoint',
        'method',
        'request_id',
        'status_code',
        'duration_ms',
        'ip_address',
        'username',
        'created_at',
    ])
    for row in rows:
        writer.writerow([
            row.id,
            row.framework,
            row.endpoint,
            row.method,
            row.request_id,
            row.status_code,
            row.duration_ms,
            row.ip_address or '',
            row.user.username if row.user else '',
            row.created_at.isoformat(),
        ])
    return output.getvalue()
