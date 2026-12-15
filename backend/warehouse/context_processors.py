from .permissions import (
    WEB_SECTION_DEFINITIONS,
    can_access_section,
    role_flags,
)
from .models import Notification, Student


def roles(request):
    context = {
        'roles': {},
        'section_access': {},
        'current_student': None,
        'applications_pending_count': 0,
    }
    if request.user.is_authenticated:
        context['roles'] = role_flags(request.user)
        context['section_access'] = {
            section: can_access_section(request.user, section)
            for section, _ in WEB_SECTION_DEFINITIONS
        }
        try:
            context['current_student'] = request.user.student_profile
        except Student.DoesNotExist:
            pass
        if context['section_access'].get('applications'):
            try:
                from .views_applications import pending_application_total
                context['applications_pending_count'] = pending_application_total()
            except Exception:
                context['applications_pending_count'] = 0
    try:
        context['notifications_unread_count'] = Notification.objects.filter(is_read=False).count()
    except Exception:
        context['notifications_unread_count'] = 0
    return context
