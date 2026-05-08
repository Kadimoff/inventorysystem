from django.conf import settings
from django.http import JsonResponse
from django.utils.deprecation import MiddlewareMixin


class ApiCorsMiddleware(MiddlewareMixin):
    def _allowed_origin(self, origin):
        allowed = list(getattr(settings, 'API_CORS_ALLOWED_ORIGINS', []) or [])
        if not origin:
            return None
        if '*' in allowed:
            return '*'
        if origin in allowed:
            return origin
        return None

    def _apply_headers(self, response, origin):
        if not origin:
            return response
        response['Access-Control-Allow-Origin'] = origin
        response['Vary'] = 'Origin'
        if bool(getattr(settings, 'API_CORS_ALLOW_CREDENTIALS', True)) and origin != '*':
            response['Access-Control-Allow-Credentials'] = 'true'
        expose_headers = getattr(settings, 'API_CORS_EXPOSE_HEADERS', []) or []
        if expose_headers:
            response['Access-Control-Expose-Headers'] = ', '.join(expose_headers)
        return response

    def process_request(self, request):
        path = request.path or ''
        if not path.startswith('/api/'):
            return None

        origin = (request.headers.get('Origin') or '').strip()
        if not origin:
            return None
        allowed_origin = self._allowed_origin(origin)
        request._api_cors_allowed_origin = allowed_origin

        if request.method != 'OPTIONS':
            return None
        if not allowed_origin:
            return JsonResponse(
                {
                    'ok': False,
                    'error': {
                        'code': 'cors_origin_denied',
                        'message': 'Bu origin üçün API icazəsi yoxdur.',
                    },
                },
                status=403,
            )

        response = JsonResponse({}, status=204)
        response['Access-Control-Allow-Methods'] = ', '.join(getattr(settings, 'API_CORS_ALLOW_METHODS', []))
        response['Access-Control-Allow-Headers'] = ', '.join(getattr(settings, 'API_CORS_ALLOW_HEADERS', []))
        max_age = int(getattr(settings, 'API_CORS_MAX_AGE', 600) or 600)
        response['Access-Control-Max-Age'] = str(max(max_age, 0))
        return self._apply_headers(response, allowed_origin)

    def process_response(self, request, response):
        path = getattr(request, 'path', '') or ''
        if not path.startswith('/api/'):
            return response
        origin = (request.headers.get('Origin') or '').strip() if hasattr(request, 'headers') else ''
        if not origin:
            return response
        allowed_origin = getattr(request, '_api_cors_allowed_origin', None)
        if not allowed_origin:
            allowed_origin = self._allowed_origin(origin)
        if not allowed_origin:
            return response
        return self._apply_headers(response, allowed_origin)
