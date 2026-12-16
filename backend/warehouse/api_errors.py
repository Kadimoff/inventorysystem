"""The v2 error shape, raisable from anywhere inside a v2 view.

Views return ``_error(...)`` for errors they detect themselves. Helpers deep in
a view (query-param parsing, pagination) raise ``ApiV2Error`` instead, and
``exception_handler`` (wired in ``REST_FRAMEWORK['EXCEPTION_HANDLER']``) turns
it into the same ``{"error": {"code", "message", "fields"}}`` response, so a
bad ``?limit=abc`` is a 400 the client can read, never a 500 page.

Every other exception goes to DRF's default handler unchanged.
"""

from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler


def error_response(code, message, *, status=400, fields=None):
    return Response(
        {'error': {'code': code, 'message': message, 'fields': fields or {}}},
        status=status,
    )


class ApiV2Error(Exception):
    def __init__(self, code, message, *, status=400, fields=None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status
        self.fields = fields or {}


def exception_handler(exc, context):
    if isinstance(exc, ApiV2Error):
        return error_response(exc.code, exc.message, status=exc.status, fields=exc.fields)
    return drf_exception_handler(exc, context)
