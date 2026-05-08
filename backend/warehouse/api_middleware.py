import time
import uuid

from django.conf import settings
from django.core.cache import cache
from django.db import OperationalError, ProgrammingError
from django.http import JsonResponse
from django.utils.deprecation import MiddlewareMixin

from .models import ApiRequestLog


def _api_framework(path):
    if path.startswith('/api/v1/graphql/'):
        return 'graphql'
    if path.startswith('/api/v1/drf/'):
        return 'drf'
    return 'rest'


def _client_ip(request):
    forwarded_for = (request.META.get('HTTP_X_FORWARDED_FOR') or '').strip()
    if forwarded_for:
        return forwarded_for.split(',')[0].strip()
    return (request.META.get('REMOTE_ADDR') or '').strip() or None


class ApiRequestMiddleware(MiddlewareMixin):
    def process_view(self, request, view_func, view_args, view_kwargs):
        path = request.path or '/'
        if not path.startswith('/api/'):
            return None

        request._api_started_at = time.monotonic()
        incoming_request_id = (request.headers.get('X-Request-ID') or '').strip()
        request._api_request_id = incoming_request_id or uuid.uuid4().hex
        user = getattr(request, 'user', None)
        default_limit = int(getattr(settings, 'API_RATE_LIMIT_PER_MINUTE', 120))
        admin_limit = int(getattr(settings, 'API_RATE_LIMIT_ADMIN_PER_MINUTE', 1000))
        matrix_limit = int(getattr(settings, 'API_RATE_LIMIT_MATRIX_PER_MINUTE', 360))
        is_matrix_path = path.startswith('/api/v1/matrix/')
        if user and getattr(user, 'is_authenticated', False) and (
            getattr(user, 'is_superuser', False) or getattr(user, 'is_staff', False)
        ):
            limit = max(admin_limit, matrix_limit if is_matrix_path else 0)
        else:
            limit = matrix_limit if is_matrix_path else default_limit
        if limit <= 0:
            return None

        if user and getattr(user, 'is_authenticated', False):
            subject = f'user:{user.id}'
        else:
            subject = f'ip:{_client_ip(request) or "unknown"}'

        cache_key = f'warehouse.api.rate_limit.{subject}'
        created = cache.add(cache_key, 1, timeout=60)
        if created:
            count = 1
        else:
            try:
                count = cache.incr(cache_key)
            except ValueError:
                cache.set(cache_key, 1, timeout=60)
                count = 1

        remaining = max(limit - count, 0)
        request._api_rate_limit_limit = limit
        request._api_rate_limit_remaining = remaining
        if count > limit:
            response = JsonResponse(
                {
                    'ok': False,
                    'error': {
                        'code': 'rate_limited',
                        'message': 'Sorğu limiti aşıldı. Bir az sonra yenidən yoxlayın.',
                    },
                },
                status=429,
            )
            response['Retry-After'] = '60'
            response['X-RateLimit-Limit'] = str(limit)
            response['X-RateLimit-Remaining'] = '0'
            return response
        return None

    def process_response(self, request, response):
        path = getattr(request, 'path', '') or ''
        if not path.startswith('/api/'):
            return response

        request_id = getattr(request, '_api_request_id', '') or (request.headers.get('X-Request-ID') or '').strip()
        if request_id:
            response['X-Request-ID'] = request_id

        limit = getattr(request, '_api_rate_limit_limit', None)
        if limit is not None:
            response['X-RateLimit-Limit'] = str(limit)
            response['X-RateLimit-Remaining'] = str(getattr(request, '_api_rate_limit_remaining', 0))

        if not bool(getattr(settings, 'API_AUDIT_LOG_ENABLED', True)):
            return response

        started = getattr(request, '_api_started_at', None)
        duration_ms = 0
        if started is not None:
            duration_ms = max(int((time.monotonic() - started) * 1000), 0)

        user = getattr(request, 'user', None)
        try:
            ApiRequestLog.objects.create(
                framework=_api_framework(path),
                endpoint=path,
                method=(request.method or 'GET').upper(),
                request_id=request_id,
                status_code=response.status_code,
                duration_ms=duration_ms,
                ip_address=_client_ip(request),
                user=user if user and user.is_authenticated else None,
                meta={
                    'query_string': request.META.get('QUERY_STRING', ''),
                },
            )
        except (ProgrammingError, OperationalError):
            # Migration not applied yet.
            pass
        except Exception:
            # Observability must never block API response path.
            pass
        return response
