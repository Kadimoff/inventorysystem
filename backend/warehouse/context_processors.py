from .permissions import (
    API_PERMISSION_DEFINITIONS,
    WEB_SECTION_DEFINITIONS,
    can_access_section,
    has_permission_key,
    role_flags,
)
from .models import Notification, Student


def roles(request):
    context = {
        'roles': {},
        'section_access': {},
        'api_access': {},
        'current_student': None,
    }
    if request.user.is_authenticated:
        context['roles'] = role_flags(request.user)
        context['section_access'] = {
            section: can_access_section(request.user, section)
            for section, _ in WEB_SECTION_DEFINITIONS
        }
        context['api_access'] = {
            key: has_permission_key(request.user, key)
            for key, _ in API_PERMISSION_DEFINITIONS
        }
        try:
            context['current_student'] = request.user.student_profile
        except Student.DoesNotExist:
            pass
    try:
        context['notifications_unread_count'] = Notification.objects.filter(is_read=False).count()
    except Exception:
        context['notifications_unread_count'] = 0
    return context
