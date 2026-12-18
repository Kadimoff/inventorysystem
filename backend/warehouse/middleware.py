import logging

from django.core.exceptions import PermissionDenied
from django.http import Http404, HttpResponseForbidden
from django.utils.deprecation import MiddlewareMixin

from .permissions import can_access_section


logger = logging.getLogger('warehouse')

WEB_SECTION_PATH_PREFIXES = (
    ('/operations/', 'operations'),
    ('/import/', 'operations'),
    ('/extract/', 'extract'),
    ('/products/', 'products'),
    ('/handover/', 'handover'),
    ('/teams/', 'teams'),
    ('/students/', 'students'),
    ('/ideas/', 'ideas'),
    ('/suppliers/', 'suppliers'),
    ('/purchases/', 'purchases'),
    ('/notifications/', 'notifications'),
    ('/news-admin/', 'news_admin'),
    ('/events-admin/', 'events_admin'),
    ('/announcements-admin/', 'announcements_admin'),
    ('/applications/', 'applications'),
    ('/tto/', 'applications'),
    ('/centers/', 'applications'),
    ('/programs/', 'programs'),
    ('/surveys/', 'surveys'),
    ('/audit/', 'audit'),
    ('/users/', 'users'),
    ('/settings/', 'settings'),
)


# Operator pages outside the section matrix that guard themselves in the view
# (superuser / Admin only). Any other route that maps to no section is refused
# to everyone but superusers, so a new page cannot ship unguarded by accident;
# tests/test_section_guard.py fails until a new route is classified here.
SELF_GUARDED_PATH_PREFIXES = (
    '/admin-timer/',
    '/content-admin/',
)


def _section_for_path(path):
    if path == '/':
        return 'dashboard'
    for prefix, section in WEB_SECTION_PATH_PREFIXES:
        if path.startswith(prefix):
            return section
    return None


class ExceptionLoggingMiddleware(MiddlewareMixin):
    def process_view(self, request, view_func, view_args, view_kwargs):
        path = request.path or '/'
        if path.startswith('/admin/') or path.startswith('/api/') or path.startswith('/static/') or path.startswith('/media/'):
            return None
        section = _section_for_path(path)
        user = getattr(request, 'user', None)
        if not user or not user.is_authenticated:
            return None  # the view's login_required sends them to log in
        if not section:
            if path.startswith(SELF_GUARDED_PATH_PREFIXES) or user.is_superuser:
                return None
            # fail closed: an unclassified operator route is not open to every role
            return HttpResponseForbidden('Bu bölmə üçün icazə yoxdur.')
        # Portal accounts are API-only.  The server-rendered operator surface is
        # intentionally reserved for root/staff accounts.
        student_pdf_download = path.startswith('/students/') and path.endswith('/export/pdf/')
        if (
            hasattr(user, 'student_profile')
            and not (user.is_superuser or user.is_staff)
            and not student_pdf_download
        ):
            return HttpResponseForbidden('Tələbə hesabları üçün yalnız portal girişi açıqdır.')
        if can_access_section(user, section):
            return None
        return HttpResponseForbidden('Bu bölmə üçün icazə yoxdur.')

    def process_exception(self, request, exception):
        # 404 and 403 are expected control flow, not crashes; Django answers them itself.
        if isinstance(exception, (Http404, PermissionDenied)):
            return None
        user_id = None
        if hasattr(request, 'user') and request.user.is_authenticated:
            user_id = request.user.id
        logger.exception(
            'Unhandled exception: path=%s method=%s user_id=%s error=%s',
            request.path,
            request.method,
            user_id,
            str(exception),
        )
        return None
