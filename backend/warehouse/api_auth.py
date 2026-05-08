from functools import wraps

from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from rest_framework.authentication import TokenAuthentication
from rest_framework.exceptions import AuthenticationFailed


_token_authenticator = TokenAuthentication()


def ensure_api_user(request):
    user = getattr(request, 'user', None)
    if user and user.is_authenticated:
        return True
    try:
        authenticated = _token_authenticator.authenticate(request)
    except AuthenticationFailed:
        return False
    if not authenticated:
        return False
    request.user, request.auth = authenticated
    return True


def api_session_or_token_required(view_func):
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if ensure_api_user(request):
            return view_func(request, *args, **kwargs)
        return JsonResponse(
            {
                'ok': False,
                'error': {
                    'code': 'authentication_required',
                    'message': 'Daxil olmaq tələb olunur.',
                },
            },
            status=401,
        )

    # API views rely on explicit session/token auth instead of Django form CSRF flow.
    return csrf_exempt(_wrapped)
