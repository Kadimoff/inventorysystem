from pathlib import Path
import os
from urllib.parse import parse_qsl, unquote, urlparse
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent
LOG_DIR = BASE_DIR / 'logs'
LOG_DIR.mkdir(exist_ok=True)


def _load_env_file(path, *, override=False):
    env_path = Path(path)
    if not env_path.exists() or not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding='utf-8').splitlines():
        line = raw_line.strip()
        if not line or line.startswith('#'):
            continue
        if line.startswith('export '):
            line = line[len('export '):].strip()
        if '=' not in line:
            continue
        key, value = line.split('=', 1)
        key = key.strip()
        value = value.strip()
        if not key:
            continue
        if (
            len(value) >= 2
            and value[0] == value[-1]
            and value[0] in {'"', "'"}
        ):
            value = value[1:-1]
        if override:
            os.environ[key] = value
        else:
            os.environ.setdefault(key, value)


_load_env_file(BASE_DIR / '.env')
_load_env_file(BASE_DIR / '.env.local')
if os.environ.get('DJANGO_ENV_FILE'):
    _load_env_file(os.environ['DJANGO_ENV_FILE'], override=True)


def _env_bool(name, default=False):
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {'1', 'true', 'yes', 'on'}


DEBUG = _env_bool('DJANGO_DEBUG', True)
SECRET_KEY = os.environ.get('DJANGO_SECRET_KEY', 'dev-secret-key')
if not DEBUG and (
    not os.environ.get('DJANGO_SECRET_KEY')
    or SECRET_KEY == 'dev-secret-key'
    or len(set(SECRET_KEY)) < 8
    or len(SECRET_KEY) < 50
):
    raise ImproperlyConfigured(
        'Production üçün güclü DJANGO_SECRET_KEY tələb olunur '
        '(ən az 50 simvol və kifayət qədər entropiya).'
    )
ALLOWED_HOSTS = (
    [h.strip() for h in os.environ.get('DJANGO_ALLOWED_HOSTS', '').split(',') if h.strip()]
    if os.environ.get('DJANGO_ALLOWED_HOSTS')
    else []
)

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'rest_framework',
    'rest_framework.authtoken',
    'warehouse.apps.WarehouseConfig',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'warehouse.api_cors.ApiCorsMiddleware',
    'warehouse.middleware.ExceptionLoggingMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'warehouse.api_middleware.ApiRequestMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'config.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'warehouse.context_processors.roles',
            ],
        },
    },
]

WSGI_APPLICATION = 'config.wsgi.application'


def _env_csv(name):
    value = os.environ.get(name)
    if not value:
        return []
    return [item.strip() for item in value.split(',') if item.strip()]


def _database_from_url(database_url):
    parsed = urlparse(database_url)
    scheme = (parsed.scheme or '').split('+', 1)[0]
    if scheme not in {'postgres', 'postgresql'}:
        raise ValueError('DATABASE_URL must be postgres:// or postgresql://')
    query_options = dict(parse_qsl(parsed.query, keep_blank_values=False))
    config = {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': unquote(parsed.path.lstrip('/')) or os.environ.get('DB_NAME', 'inventory'),
        'USER': unquote(parsed.username or os.environ.get('DB_USER', 'inventory')),
        'PASSWORD': unquote(parsed.password or os.environ.get('DB_PASSWORD', '')),
        'HOST': parsed.hostname or os.environ.get('DB_HOST', 'localhost'),
        'PORT': str(parsed.port or os.environ.get('DB_PORT', '5432')),
    }
    if query_options:
        config['OPTIONS'] = query_options
    return config


database_url = (os.environ.get('DATABASE_URL') or '').strip()
if database_url:
    DATABASES = {'default': _database_from_url(database_url)}
elif (os.environ.get('DB_ENGINE') or '').strip().lower() in {'postgres', 'postgresql'}:
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.postgresql',
            'NAME': os.environ.get('DB_NAME', 'inventory'),
            'USER': os.environ.get('DB_USER', 'inventory'),
            'PASSWORD': os.environ.get('DB_PASSWORD', ''),
            'HOST': os.environ.get('DB_HOST', 'localhost'),
            'PORT': os.environ.get('DB_PORT', '5432'),
        }
    }
else:
    raise ImproperlyConfigured(
        'SQLite deaktiv edildi. PostgreSQL üçün DATABASE_URL və ya DB_ENGINE=postgres konfiqurasiya edin.'
    )

DATABASES['default']['CONN_MAX_AGE'] = int(os.environ.get('DB_CONN_MAX_AGE', '60'))
if _env_bool('DB_ATOMIC_REQUESTS', False):
    DATABASES['default']['ATOMIC_REQUESTS'] = True

AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]

LANGUAGE_CODE = 'az'
TIME_ZONE = 'Asia/Baku'
USE_I18N = True
USE_TZ = True

STATIC_URL = '/static/'
STATICFILES_DIRS = [BASE_DIR / 'static']
STATIC_ROOT = os.environ.get('STATIC_ROOT', str(BASE_DIR / 'staticfiles'))
ARCHIVE_DIR = BASE_DIR / 'archives'
IMPORT_TMP_DIR = BASE_DIR / 'tmp_imports'
MEDIA_URL = '/media/'
MEDIA_ROOT = os.environ.get('MEDIA_ROOT', str(BASE_DIR / 'media'))

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# Login redirect
LOGIN_URL = '/admin/login/'

default_authentication_classes = [
    'rest_framework.authentication.TokenAuthentication',
    'rest_framework.authentication.SessionAuthentication',
]
if DEBUG or _env_bool('REST_FRAMEWORK_ENABLE_BASIC_AUTH', False):
    default_authentication_classes.append('rest_framework.authentication.BasicAuthentication')

REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': default_authentication_classes,
    'DEFAULT_PERMISSION_CLASSES': [
        'rest_framework.permissions.IsAuthenticated',
    ],
}

API_RATE_LIMIT_PER_MINUTE = int(os.environ.get('API_RATE_LIMIT_PER_MINUTE', '120'))
API_RATE_LIMIT_ADMIN_PER_MINUTE = int(os.environ.get('API_RATE_LIMIT_ADMIN_PER_MINUTE', '1000'))
API_RATE_LIMIT_MATRIX_PER_MINUTE = int(os.environ.get('API_RATE_LIMIT_MATRIX_PER_MINUTE', '360'))
API_AUDIT_LOG_ENABLED = os.environ.get('API_AUDIT_LOG_ENABLED', '1') == '1'
API_REQUEST_LOG_RETENTION_DAYS = max(int(os.environ.get('API_REQUEST_LOG_RETENTION_DAYS', '30')), 1)
API_IDEMPOTENCY_RETENTION_DAYS = max(int(os.environ.get('API_IDEMPOTENCY_RETENTION_DAYS', '30')), 1)
AUDIT_LOG_RETENTION_DAYS = max(int(os.environ.get('AUDIT_LOG_RETENTION_DAYS', '365')), 1)
API_TOKEN_MAX_AGE_DAYS = int(os.environ.get('API_TOKEN_MAX_AGE_DAYS', '180'))
API_TOKEN_INACTIVITY_DAYS = int(os.environ.get('API_TOKEN_INACTIVITY_DAYS', '90'))
API_HEALTH_SLO_ITERATIONS = int(os.environ.get('API_HEALTH_SLO_ITERATIONS', '3'))
API_HEALTH_SLO_MAX_AVG_MS = float(os.environ.get('API_HEALTH_SLO_MAX_AVG_MS', '800'))
API_HEALTH_SLO_MAX_P95_MS = float(os.environ.get('API_HEALTH_SLO_MAX_P95_MS', '1200'))
API_HEALTH_SLO_MAX_ERROR_RATE = float(os.environ.get('API_HEALTH_SLO_MAX_ERROR_RATE', '0'))
API_LOGIN_OTP_TTL_SECONDS = max(int(os.environ.get('API_LOGIN_OTP_TTL_SECONDS', '300')), 60)
API_LOGIN_OTP_MAX_ATTEMPTS = max(int(os.environ.get('API_LOGIN_OTP_MAX_ATTEMPTS', '5')), 1)
API_LOGIN_OTP_COOLDOWN_SECONDS = max(int(os.environ.get('API_LOGIN_OTP_COOLDOWN_SECONDS', '30')), 0)
API_REGISTER_OTP_TTL_SECONDS = max(
    int(os.environ.get('API_REGISTER_OTP_TTL_SECONDS', str(API_LOGIN_OTP_TTL_SECONDS))),
    60,
)
API_REGISTER_OTP_MAX_ATTEMPTS = max(
    int(os.environ.get('API_REGISTER_OTP_MAX_ATTEMPTS', str(API_LOGIN_OTP_MAX_ATTEMPTS))),
    1,
)
API_REGISTER_OTP_COOLDOWN_SECONDS = max(
    int(os.environ.get('API_REGISTER_OTP_COOLDOWN_SECONDS', str(API_LOGIN_OTP_COOLDOWN_SECONDS))),
    0,
)
API_NEWS_DEFAULT_LIMIT = max(int(os.environ.get('API_NEWS_DEFAULT_LIMIT', '8')), 1)
API_NEWS_LIMIT_STUDENT = max(int(os.environ.get('API_NEWS_LIMIT_STUDENT', '12')), 1)
API_NEWS_LIMIT_OPERATOR = max(int(os.environ.get('API_NEWS_LIMIT_OPERATOR', '20')), 1)
API_NEWS_LIMIT_ADMIN = max(int(os.environ.get('API_NEWS_LIMIT_ADMIN', '30')), 1)
API_NEWS_CACHE_TTL_SECONDS = max(int(os.environ.get('API_NEWS_CACHE_TTL_SECONDS', '60')), 0)
PROFILE_EMBEDDING_DIM = max(int(os.environ.get('PROFILE_EMBEDDING_DIM', '128')), 32)
MATRIX_ENABLED = _env_bool('MATRIX_ENABLED', False)
MATRIX_BASE_URL = (os.environ.get('MATRIX_BASE_URL', 'http://127.0.0.1:8008') or '').strip()
MATRIX_SERVER_NAME = (os.environ.get('MATRIX_SERVER_NAME', 'localhost') or '').strip()
MATRIX_SHARED_SECRET = (os.environ.get('MATRIX_SHARED_SECRET', '') or '').strip()
MATRIX_REQUEST_TIMEOUT_SECONDS = max(int(os.environ.get('MATRIX_REQUEST_TIMEOUT_SECONDS', '8')), 2)
MATRIX_PASSWORD_PEPPER = (os.environ.get('MATRIX_PASSWORD_PEPPER', '') or '').strip()
MATRIX_CALL_BASE_URL = (os.environ.get('MATRIX_CALL_BASE_URL', 'https://meet.jit.si') or '').strip()
MATRIX_VOICE_SESSION_TTL_SECONDS = max(int(os.environ.get('MATRIX_VOICE_SESSION_TTL_SECONDS', str(60 * 60 * 4))), 120)
MATRIX_CHAT_UPLOAD_MAX_BYTES = max(int(os.environ.get('MATRIX_CHAT_UPLOAD_MAX_BYTES', str(20 * 1024 * 1024))), 1024 * 1024)
MATRIX_SERVICE_ACCESS_TOKEN = (os.environ.get('MATRIX_SERVICE_ACCESS_TOKEN', '') or '').strip()
MATRIX_SERVICE_USER_ID = (os.environ.get('MATRIX_SERVICE_USER_ID', '') or '').strip()
CALENDAR_DATABASE_URL = (os.environ.get('CALENDAR_DATABASE_URL', database_url or '') or '').strip()
CALENDAR_DB_SCHEMA = (os.environ.get('CALENDAR_DB_SCHEMA', 'calendar,public') or '').strip()
CALENDAR_DEFAULT_TEAM_ID = (os.environ.get('CALENDAR_DEFAULT_TEAM_ID', '') or '').strip()
CALENDAR_DEFAULT_USER_ID = (os.environ.get('CALENDAR_DEFAULT_USER_ID', '') or '').strip()
API_CORS_ALLOWED_ORIGINS = _env_csv('API_CORS_ALLOWED_ORIGINS')
API_CORS_ALLOW_CREDENTIALS = _env_bool('API_CORS_ALLOW_CREDENTIALS', True)
API_CORS_ALLOW_METHODS = _env_csv('API_CORS_ALLOW_METHODS') or ['GET', 'POST', 'PUT', 'PATCH', 'DELETE', 'OPTIONS']
API_CORS_ALLOW_HEADERS = _env_csv('API_CORS_ALLOW_HEADERS') or [
    'Authorization',
    'Content-Type',
    'X-Request-ID',
    'X-CSRFToken',
]
API_CORS_EXPOSE_HEADERS = _env_csv('API_CORS_EXPOSE_HEADERS') or [
    'X-RateLimit-Limit',
    'X-RateLimit-Remaining',
    'Retry-After',
]

redis_url = (os.environ.get('REDIS_URL') or '').strip()
if redis_url:
    CACHES = {
        'default': {
            'BACKEND': 'django.core.cache.backends.redis.RedisCache',
            'LOCATION': redis_url,
            'KEY_PREFIX': os.environ.get('REDIS_KEY_PREFIX', 'inventory'),
            'TIMEOUT': int(os.environ.get('REDIS_DEFAULT_TIMEOUT', '300')),
        }
    }
else:
    CACHES = {
        'default': {
            'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
            'LOCATION': 'inventory-default-cache',
        }
    }

EMAIL_BACKEND = os.environ.get(
    'EMAIL_BACKEND',
    'django.core.mail.backends.console.EmailBackend' if DEBUG else 'django.core.mail.backends.smtp.EmailBackend',
)
EMAIL_HOST = os.environ.get('EMAIL_HOST', 'localhost')
EMAIL_PORT = int(os.environ.get('EMAIL_PORT', '587'))
EMAIL_HOST_USER = os.environ.get('EMAIL_HOST_USER', '')
EMAIL_HOST_PASSWORD = os.environ.get('EMAIL_HOST_PASSWORD', '')
EMAIL_USE_TLS = _env_bool('EMAIL_USE_TLS', True)
EMAIL_USE_SSL = _env_bool('EMAIL_USE_SSL', False)
EMAIL_TIMEOUT = int(os.environ.get('EMAIL_TIMEOUT', '20'))
DEFAULT_FROM_EMAIL = os.environ.get('DEFAULT_FROM_EMAIL', 'noreply@inventory.local')

SESSION_COOKIE_SECURE = _env_bool('SESSION_COOKIE_SECURE', not DEBUG)
CSRF_COOKIE_SECURE = _env_bool('CSRF_COOKIE_SECURE', not DEBUG)
SECURE_SSL_REDIRECT = _env_bool('SECURE_SSL_REDIRECT', False)
SECURE_HSTS_SECONDS = int(os.environ.get('SECURE_HSTS_SECONDS', '0'))
SECURE_HSTS_INCLUDE_SUBDOMAINS = _env_bool('SECURE_HSTS_INCLUDE_SUBDOMAINS', False)
SECURE_HSTS_PRELOAD = _env_bool('SECURE_HSTS_PRELOAD', False)
USE_X_FORWARDED_HOST = _env_bool('USE_X_FORWARDED_HOST', False)
if _env_bool('USE_X_FORWARDED_PROTO', False):
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = os.environ.get('SECURE_REFERRER_POLICY', 'same-origin')
X_FRAME_OPTIONS = os.environ.get('X_FRAME_OPTIONS', 'DENY')

CSRF_TRUSTED_ORIGINS = (
    [h.strip() for h in os.environ.get('DJANGO_CSRF_TRUSTED_ORIGINS', '').split(',') if h.strip()]
    if os.environ.get('DJANGO_CSRF_TRUSTED_ORIGINS')
    else []
)

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'standard': {
            'format': '%(asctime)s | %(levelname)s | %(name)s | %(message)s',
        },
    },
    'handlers': {
        'console': {
            'class': 'logging.StreamHandler',
            'formatter': 'standard',
        },
        'system_file': {
            'class': 'logging.FileHandler',
            'filename': str(LOG_DIR / 'system_errors.log'),
            'formatter': 'standard',
        },
        'checker_file': {
            'class': 'logging.FileHandler',
            'filename': str(LOG_DIR / 'checker.log'),
            'formatter': 'standard',
        },
    },
    'loggers': {
        'django.request': {
            'handlers': ['console', 'system_file'],
            'level': 'ERROR',
            'propagate': False,
        },
        'warehouse': {
            'handlers': ['console', 'system_file'],
            'level': 'INFO',
            'propagate': False,
        },
        'checker': {
            'handlers': ['console', 'checker_file'],
            'level': 'INFO',
            'propagate': False,
        },
    },
}
