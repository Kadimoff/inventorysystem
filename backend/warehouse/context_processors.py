from django.conf import settings

from .permissions import (
    WEB_SECTION_DEFINITIONS,
    can_access_section,
    role_flags,
)
from .models import Notification, Student


def site_mode(request):
    """'office' or 'inventory' on the configured hosts, '' (both sites) anywhere else."""
    try:
        host = request.get_host().split(':', 1)[0].lower()
    except Exception:
        return ''
    if host in getattr(settings, 'OFFICE_HOSTS', ()):
        return 'office'
    if host in getattr(settings, 'INVENTORY_HOSTS', ()):
        return 'inventory'
    return ''


def roles(request):
    context = {
        'roles': {},
        'section_access': {},
        'current_student': None,
        'applications_pending_count': 0,
        'site': {
            'mode': site_mode(request),
            'office': site_mode(request) != 'inventory',
            'inventory': site_mode(request) != 'office',
            'office_url': getattr(settings, 'OFFICE_PUBLIC_URL', ''),
            'inventory_url': getattr(settings, 'INVENTORY_PUBLIC_URL', ''),
        },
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
