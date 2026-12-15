from django.urls import reverse

from .permissions import (
    API_PERMISSION_DEFINITIONS,
    WEB_SECTION_DEFINITIONS,
    can_access_section,
    has_permission_key,
    role_flags,
)


def build_bootstrap_payload(*, request, user, framework):
    section_access = {
        section: can_access_section(user, section)
        for section, _ in WEB_SECTION_DEFINITIONS
    }
    api_access = {
        key: has_permission_key(user, key)
        for key, _ in API_PERMISSION_DEFINITIONS
    }

    return {
        'meta': {
            'version': 'v1',
            'framework': framework,
        },
        'service': 'inventory_system',
        'user': {
            'id': user.id,
            'username': user.username,
            'roles': role_flags(user),
        },
        'capabilities': {
            'web_sections': [
                {
                    'key': section,
                    'label': label,
                    'allowed': bool(section_access.get(section, False)),
                }
                for section, label in WEB_SECTION_DEFINITIONS
            ],
            'api_permissions': [
                {
                    'key': key,
                    'label': label,
                    'allowed': bool(api_access.get(key, False)),
                }
                for key, label in API_PERMISSION_DEFINITIONS
            ],
            'section_access': section_access,
            'api_access': api_access,
        },
        'endpoints': {
            'entrypoint': request.build_absolute_uri(reverse('api_v1_entrypoint')),
            'bootstrap': request.build_absolute_uri(reverse('api_v1_bootstrap')),
            'health': request.build_absolute_uri(reverse('api_v1_health')),
            'products': request.build_absolute_uri(reverse('api_v1_products')),
            'news': request.build_absolute_uri(reverse('api_v1_news_feed')),
            'media': request.build_absolute_uri(reverse('api_v1_media_feed')),
            'home_spotlight': request.build_absolute_uri(reverse('api_v1_home_spotlight')),
            'cms_home_spotlight': request.build_absolute_uri(reverse('api_v1_cms_home_spotlight')),
            'cms_media': request.build_absolute_uri(reverse('api_v1_cms_media_assets')),
            'cms_news_categories': request.build_absolute_uri(reverse('api_v1_cms_news_categories')),
            'cms_news': request.build_absolute_uri(reverse('api_v1_cms_news_items')),
            'movements': request.build_absolute_uri(reverse('api_v1_create_movement')),
            'product_requests': request.build_absolute_uri(reverse('api_v1_product_requests')),
            'audit_request_logs': request.build_absolute_uri(reverse('api_v1_request_logs')),
            'graphql': request.build_absolute_uri(reverse('api_v1_graphql')),
            'drf_bootstrap': request.build_absolute_uri(reverse('drf_api_v1_bootstrap')),
        },
    }
