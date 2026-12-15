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
    ('news_admin', 'Xəbərlər'),
    ('events_admin', 'Tədbirlər'),
    ('announcements_admin', 'Elanlar'),
    ('applications', 'Müraciətlər'),
    ('programs', 'Proqramlar'),
    ('surveys', 'Sorğular'),
    ('audit', 'Audit'),
    ('users', 'İstifadəçilər'),
    ('settings', 'Settings'),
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
        'web.news_admin': True,
        'web.events_admin': True,
        'web.announcements_admin': True,
        'web.applications': True,
        'web.programs': True,
        'web.surveys': True,
        'web.audit': False,
        'web.users': False,
        'web.settings': False,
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
        'web.news_admin': False,
        'web.events_admin': False,
        'web.announcements_admin': False,
        'web.applications': False,
        'web.programs': True,
        'web.surveys': True,
        'web.audit': False,
        'web.users': False,
        'web.settings': False,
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


def role_permission_table():
    definitions = manageable_permission_definitions()
    table = {}
    for role_name in MANAGEABLE_ROLES:
        permission_map = role_permission_map(role_name)
        table[role_name] = {
            definition['key']: bool(permission_map.get(definition['key'], False))
            for definition in definitions
        }
    return table


def permission_field_name(role_name, permission_key):
    role_code = ROLE_CODE_MAP.get(role_name)
    if not role_code:
        raise ValueError('Unsupported role name')
    safe_key = permission_key.replace('.', '_')
    return f'perm_{role_code}_{safe_key}'


def save_permission_table(*, payload, updated_by=None):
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
