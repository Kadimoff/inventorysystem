import sys

from django.conf import settings
from django.core.checks import Error, Tags, Warning, register


@register(Tags.security)
def warehouse_security_checks(app_configs, **kwargs):
    errors = []
    if 'test' in sys.argv and not bool(getattr(settings, 'WAREHOUSE_RUN_SECURITY_CHECKS_IN_TESTS', False)):
        return errors

    if (
        not settings.DEBUG
        and (
            settings.SECRET_KEY == 'dev-secret-key'
            or len(settings.SECRET_KEY) < 50
            or len(set(settings.SECRET_KEY)) < 8
        )
    ):
        errors.append(
            Error(
                'DJANGO_SECRET_KEY production üçün zəif və ya default dəyərdədir.',
                hint='Production üçün ən az 50 simvolluq güclü və unikal DJANGO_SECRET_KEY verin.',
                id='warehouse.E001',
            )
        )

    if not settings.DEBUG and not settings.ALLOWED_HOSTS:
        errors.append(
            Error(
                'DEBUG=0 olduqda ALLOWED_HOSTS boşdur.',
                hint='DJANGO_ALLOWED_HOSTS mühit dəyişənini domain/IP ilə doldurun.',
                id='warehouse.E002',
            )
        )

    if bool(getattr(settings, 'API_CORS_ALLOW_CREDENTIALS', True)) and '*' in list(
        getattr(settings, 'API_CORS_ALLOWED_ORIGINS', []) or []
    ):
        errors.append(
            Error(
                'API_CORS_ALLOW_CREDENTIALS=1 ilə API_CORS_ALLOWED_ORIGINS=* birlikdə istifadə oluna bilməz.',
                hint='Credential istifadə edilirsə origin-ləri açıq şəkildə listləyin.',
                id='warehouse.E003',
            )
        )

    if not settings.DEBUG and (not settings.SESSION_COOKIE_SECURE or not settings.CSRF_COOKIE_SECURE):
        errors.append(
            Warning(
                'DEBUG=0 üçün secure cookie flag-ları tam aktiv deyil.',
                hint='SESSION_COOKIE_SECURE=1 və CSRF_COOKIE_SECURE=1 aktiv edin.',
                id='warehouse.W001',
            )
        )

    return errors
