from functools import wraps

from django.http import HttpResponseForbidden

from .models import RolePermissionRule

ROLE_ADMIN = 'Admin'
ROLE_OPERATOR = 'Operator'
ROLE_STUDENT = 'Tələbə'
ROLE_VIEWER = 'Viewer'  # Backward compatibility during role migration.
PERM_FORCE_NEGATIVE_STOCK = 'warehouse.force_negative_stock'


MANAGEABLE_ROLES = [ROLE_OPERATOR, ROLE_STUDENT]
ROLE_CODE_MAP = {
    ROLE_OPERATOR: 'operator',
    ROLE_STUDENT: 'student',
}

WEB_SECTION_DEFINITIONS = [
    ('dashboard', 'Dashboard'),
    ('operations', 'Əməliyyatlar'),
    ('handover', 'Təhvil'),
    ('products', 'Məhsullar'),
    ('teams', 'Komandalar'),
    ('students', 'Tələbələr'),
    ('ideas', 'İdeyalar'),
    ('suppliers', 'Təchizatçılar'),
    ('purchases', 'Alışlar'),
    ('extract', 'Çıxarış'),
    ('notifications', 'Bildirişlər'),
    ('matrix_messages', 'Mesajlar (Matrix)'),
    ('community_profiles', 'İcma profilləri'),
    ('news_admin', 'Xəbərlər'),
    ('events_admin', 'Tədbirlər'),
    ('programs', 'Proqramlar'),
    ('surveys', 'Sorğular'),
    ('audit', 'Audit'),
    ('users', 'İstifadəçilər'),
    ('settings', 'Settings'),
]

API_PERMISSION_DEFINITIONS = [
    ('api.products.read', 'API: Məhsul oxuma'),
    ('api.movements.write', 'API: Hərəkət yaratma'),
    ('api.teams.read', 'API: Komandalar oxuma'),
    ('api.handover.read', 'API: Təhvil siyahısı oxuma'),
    ('api.handover.write', 'API: Təhvil qayıdış əməliyyatı'),
    ('api.notifications.read', 'API: Bildiriş oxuma'),
    ('api.notifications.write', 'API: Bildiriş status yeniləmə'),
    ('api.audit.read', 'API: Audit log oxuma'),
]

DEFAULT_ROLE_PERMISSIONS = {
    ROLE_OPERATOR: {
        'web.dashboard': True,
        'web.operations': True,
        'web.handover': True,
        'web.products': True,
        'web.teams': True,
        'web.students': True,
        'web.ideas': True,
        'web.suppliers': True,
        'web.purchases': True,
        'web.extract': True,
        'web.notifications': True,
        'web.matrix_messages': True,
        'web.community_profiles': True,
        'web.news_admin': True,
        'web.events_admin': True,
        'web.programs': True,
        'web.surveys': True,
        'web.audit': False,
        'web.users': False,
        'web.settings': False,
        'api.products.read': True,
        'api.movements.write': True,
        'api.teams.read': True,
        'api.handover.read': True,
        'api.handover.write': True,
        'api.notifications.read': True,
        'api.notifications.write': True,
        'api.audit.read': True,
    },
    ROLE_STUDENT: {
        'web.dashboard': True,
        'web.operations': False,
        'web.handover': True,
        'web.products': True,
        'web.teams': True,
        'web.students': True,
        'web.ideas': True,
        'web.suppliers': False,
        'web.purchases': False,
        'web.extract': True,
        'web.notifications': True,
        'web.matrix_messages': True,
        'web.community_profiles': True,
        'web.news_admin': False,
        'web.events_admin': False,
        'web.programs': True,
        'web.surveys': True,
        'web.audit': False,
        'web.users': False,
        'web.settings': False,
        'api.products.read': True,
        'api.movements.write': False,
        'api.teams.read': True,
        'api.handover.read': True,
        'api.handover.write': False,
        'api.notifications.read': True,
        'api.notifications.write': False,
        'api.audit.read': False,
    },
}


def _normalize_role(role_name):
    if role_name == ROLE_VIEWER:
        return ROLE_STUDENT
    return role_name


def _manageable_role_for_user(user):
    if user_in_group(user, [ROLE_OPERATOR]):
        return ROLE_OPERATOR
    if user_in_group(user, [ROLE_STUDENT, ROLE_VIEWER]):
        return ROLE_STUDENT
    return None


def web_permission_key(section):
    return f'web.{section}'


def manageable_permission_definitions():
    rows = []
    for section, label in WEB_SECTION_DEFINITIONS:
        rows.append({
            'key': web_permission_key(section),
            'group': 'web',
            'label': label,
        })
    for key, label in API_PERMISSION_DEFINITIONS:
        rows.append({
            'key': key,
            'group': 'api',
            'label': label,
        })
    return rows


def _default_permission(role_name, permission_key):
    role_name = _normalize_role(role_name)
    return bool(DEFAULT_ROLE_PERMISSIONS.get(role_name, {}).get(permission_key, False))


def _rule_map_for_role(role_name):
    role_name = _normalize_role(role_name)
    rules = RolePermissionRule.objects.filter(role=role_name)
    return {rule.permission_key: rule.is_allowed for rule in rules}


def role_permission_map(role_name):
    role_name = _normalize_role(role_name)
    defaults = dict(DEFAULT_ROLE_PERMISSIONS.get(role_name, {}))
    if role_name not in MANAGEABLE_ROLES:
        return defaults
    configured = _rule_map_for_role(role_name)
    defaults.update(configured)
    return defaults


def has_permission_key(user, permission_key):
    if not user.is_authenticated:
        return False
    if user.is_superuser or user.is_staff or user_in_group(user, [ROLE_ADMIN]):
        return True
    role_name = _manageable_role_for_user(user)
    if not role_name:
        return False
    permissions = role_permission_map(role_name)
    return bool(permissions.get(permission_key, _default_permission(role_name, permission_key)))


def can_access_section(user, section):
    return has_permission_key(user, web_permission_key(section))


def can_api_read_products(user):
    return has_permission_key(user, 'api.products.read')


def can_api_write_movements(user):
    return has_permission_key(user, 'api.movements.write')


def can_api_read_teams(user):
    return has_permission_key(user, 'api.teams.read')


def can_api_read_handover(user):
    return has_permission_key(user, 'api.handover.read')


def can_api_write_handover(user):
    return has_permission_key(user, 'api.handover.write')


def can_api_read_notifications(user):
    return has_permission_key(user, 'api.notifications.read')


def can_api_write_notifications(user):
    return has_permission_key(user, 'api.notifications.write')


def can_api_read_audit(user):
    return has_permission_key(user, 'api.audit.read')


def role_permission_matrix():
    definitions = manageable_permission_definitions()
    matrix = {}
    for role_name in MANAGEABLE_ROLES:
        permission_map = role_permission_map(role_name)
        matrix[role_name] = {
            definition['key']: bool(permission_map.get(definition['key'], False))
            for definition in definitions
        }
    return matrix


def permission_field_name(role_name, permission_key):
    role_code = ROLE_CODE_MAP.get(role_name)
    if not role_code:
        raise ValueError('Unsupported role name')
    safe_key = permission_key.replace('.', '_')
    return f'perm_{role_code}_{safe_key}'


def save_permission_matrix(*, payload, updated_by=None):
    definitions = manageable_permission_definitions()
    keys = [definition['key'] for definition in definitions]
    for role_name in MANAGEABLE_ROLES:
        rules_to_keep = set()
        for permission_key in keys:
            field_name = permission_field_name(role_name, permission_key)
            allowed = bool(payload.get(field_name))
            rule, _ = RolePermissionRule.objects.update_or_create(
                role=role_name,
                permission_key=permission_key,
                defaults={
                    'is_allowed': allowed,
                    'updated_by': updated_by if updated_by and updated_by.is_authenticated else None,
                },
            )
            rules_to_keep.add(rule.permission_key)
        RolePermissionRule.objects.filter(role=role_name).exclude(permission_key__in=rules_to_keep).delete()


def user_in_group(user, names):
    if not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    return user.groups.filter(name__in=names).exists()


def role_required(allowed_roles=None):
    allowed_roles = allowed_roles or []

    def decorator(view_func):
        @wraps(view_func)
        def _wrapped(request, *args, **kwargs):
            if user_in_group(request.user, allowed_roles):
                return view_func(request, *args, **kwargs)
            return HttpResponseForbidden('Bu əməliyyat üçün icazə yoxdur.')
        return _wrapped

    return decorator


def role_flags(user):
    is_student = user_in_group(user, [ROLE_STUDENT, ROLE_VIEWER])
    return {
        'is_admin': user_in_group(user, [ROLE_ADMIN]),
        'is_operator': user_in_group(user, [ROLE_OPERATOR]),
        'is_student': is_student,
        # Backward compatibility for existing template checks.
        'is_viewer': is_student,
    }


def can_set_balance(user):
    return user_in_group(user, [ROLE_ADMIN])


def can_apply_import(user):
    return user_in_group(user, [ROLE_ADMIN])


def can_force_negative_stock(user):
    if not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    return user.has_perm(PERM_FORCE_NEGATIVE_STOCK)
