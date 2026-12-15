import json
import re
import hashlib
import secrets
from datetime import timedelta
from django.utils.text import slugify

from django.conf import settings
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import Group, User
from django.core.cache import cache
from django.core.mail import send_mail
from django.core.validators import validate_email
from django.core.exceptions import ValidationError
from django.core.files.images import get_image_dimensions
from django.db import transaction
from django.db.models import Q
from django.db.utils import OperationalError, ProgrammingError
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404
from django.utils.dateparse import parse_datetime
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST
from rest_framework.authtoken.models import Token

from .api_auth import api_session_or_token_required
from .api_bootstrap import build_bootstrap_payload
from .api_request_logs import (
    build_request_log_queryset,
    render_request_logs_csv,
    serialize_request_logs,
)
from .api_services import (
    build_product_detail_payload,
    build_product_maps,
    build_product_payload,
    can_api_read,
    can_api_write,
    execute_movement_with_idempotency,
    parse_limit_offset,
)
from .models import (
    Category,
    HomeSpotlight,
    MediaAsset,
    LoginOtpChallenge,
    NewsCategory,
    NewsItem,
    Product,
    ProductRequest,
    ProductRequestItem,
    RegistrationOtpChallenge,
    RegistrationRequest,
    Student,
)
from .permissions import ROLE_ADMIN, ROLE_OPERATOR, ROLE_STUDENT, ROLE_VIEWER, can_api_read_audit, user_in_group


def _api_error(message, status=400, code='validation_error'):
    return JsonResponse({'ok': False, 'error': {'code': code, 'message': message}}, status=status)


def _api_ok(payload=None, status=200):
    body = {'ok': True}
    if payload:
        body.update(payload)
    return JsonResponse(body, status=status)


def _generate_unique_username(seed):
    base = re.sub(r'[^a-zA-Z0-9._-]+', '', (seed or '').strip().lower()).strip('._-')
    if not base:
        base = 'student'
    username = base
    counter = 1
    while User.objects.filter(username=username).exists():
        counter += 1
        username = f'{base}{counter}'
    return username


def _find_user_by_identifier(identifier):
    normalized = (identifier or '').strip()
    if not normalized:
        return None

    user = User.objects.filter(username__iexact=normalized).first()
    if user:
        return user
    return User.objects.filter(email__iexact=normalized).first()


def _resolve_student_card_for_user(user):
    if not user:
        return ''

    email = (user.email or '').strip().lower()
    if not email:
        return ''

    student = Student.objects.filter(email__iexact=email).order_by('-id').first()
    if not student:
        return ''

    return (student.student_card_number or '').strip()


def _authentication_failed_message(request, user):
    student_card = _resolve_student_card_for_user(user)
    if not student_card:
        return 'İstifadəçi adı və ya şifrə yanlışdır.'

    # Backward-compatibility hint for older registrations where password defaults to student card number.
    fallback_user = authenticate(request, username=user.username, password=student_card)
    if fallback_user:
        return (
            'İstifadəçi adı və ya şifrə yanlışdır. '
            'Qeydiyyatda şifrə təyin etməmisinizsə, ilkin şifrə tələbə bileti nömrənizdir.'
        )
    return 'İstifadəçi adı və ya şifrə yanlışdır.'


def _otp_hash(raw_code):
    return hashlib.sha256(f"{settings.SECRET_KEY}:{raw_code}".encode('utf-8')).hexdigest()


def _auth_token_for_user(user):
    token, _ = Token.objects.get_or_create(user=user)
    return token.key


def _ensure_default_user_role(user):
    if user.is_superuser or user.is_staff:
        return
    if user_in_group(user, [ROLE_ADMIN, ROLE_OPERATOR, ROLE_STUDENT, ROLE_VIEWER]):
        return
    student_group, _ = Group.objects.get_or_create(name=ROLE_STUDENT)
    user.groups.add(student_group)


def _resolve_primary_role(user):
    if not user or not user.is_authenticated:
        return ROLE_STUDENT
    if user.is_superuser or user.is_staff or user_in_group(user, [ROLE_ADMIN]):
        return ROLE_ADMIN
    if user_in_group(user, [ROLE_OPERATOR]):
        return ROLE_OPERATOR
    return ROLE_STUDENT


def _resolve_manual_position(user, *, student=None):
    row = student or _resolve_student_for_user(user)
    if not row:
        return ''
    manual_role = row.roles.order_by('name').first()
    if not manual_role:
        return ''
    return manual_role.name


def _build_auth_user_payload(user, *, student=None, full_name=''):
    _ensure_default_user_role(user)
    profile_student = student or _resolve_student_for_user(user)
    resolved_full_name = (full_name or '').strip()
    if not resolved_full_name:
        resolved_full_name = f"{user.first_name} {user.last_name}".strip() or user.username
    return {
        'user_id': user.id,
        'username': user.username,
        'full_name': resolved_full_name,
        'email': user.email,
        'is_super_admin': bool(user.is_superuser),
        'student_card_number': (profile_student.student_card_number or '').strip() if profile_student else '',
        'role': _resolve_primary_role(user),
        'student_status': ROLE_STUDENT,
        # Manual olaraq içəridən (admin/settings) doldurula bilən vəzifə sahəsi.
        'position_title': _resolve_manual_position(user, student=profile_student),
        'auth_token': _auth_token_for_user(user),
    }


def _news_limit_for_user(user):
    role = _resolve_primary_role(user)
    if role == ROLE_ADMIN:
        return int(getattr(settings, 'API_NEWS_LIMIT_ADMIN', 30))
    if role == ROLE_OPERATOR:
        return int(getattr(settings, 'API_NEWS_LIMIT_OPERATOR', 20))
    return int(getattr(settings, 'API_NEWS_LIMIT_STUDENT', 12))


def _can_manage_news_cms(user):
    if not user or not user.is_authenticated:
        return False
    return user.is_superuser


def _is_admin_user(user):
    if not user or not user.is_authenticated:
        return False
    return user.is_superuser or user.is_staff or user_in_group(user, [ROLE_ADMIN])


def _parse_bool(raw_value, *, default=False):
    if raw_value in [None, '']:
        return default
    value = str(raw_value).strip().lower()
    return value in {'1', 'true', 'yes', 'on'}


def _parse_int(raw_value, *, default=0):
    if raw_value in [None, '']:
        return default
    try:
        return int(raw_value)
    except (TypeError, ValueError):
        return default


def _extract_news_payload(request):
    payload = {}
    cover_file = None
    content_type = (request.META.get('CONTENT_TYPE') or '').lower()
    if content_type.startswith('application/json'):
        try:
            payload = json.loads(request.body.decode('utf-8') or '{}')
        except Exception:
            payload = {}
    else:
        payload = request.POST
        cover_file = request.FILES.get('cover')
    return payload, cover_file


def _extract_home_spotlight_payload(request):
    payload = {}
    media_file = None
    content_type = (request.META.get('CONTENT_TYPE') or '').lower()
    if content_type.startswith('application/json'):
        try:
            payload = json.loads(request.body.decode('utf-8') or '{}')
        except Exception:
            payload = {}
    else:
        payload = request.POST
        media_file = request.FILES.get('media')
    return payload, media_file


def _extract_media_asset_payload(request):
    payload = {}
    file_obj = None
    content_type = (request.META.get('CONTENT_TYPE') or '').lower()
    if content_type.startswith('application/json'):
        try:
            payload = json.loads(request.body.decode('utf-8') or '{}')
        except Exception:
            payload = {}
    else:
        payload = request.POST
        file_obj = request.FILES.get('file')
    return payload, file_obj


def _parse_published_at(raw_value):
    value = (raw_value or '').strip()
    if not value:
        return None
    parsed = parse_datetime(value)
    if not parsed:
        return None
    if timezone.is_naive(parsed):
        parsed = timezone.make_aware(parsed, timezone.get_current_timezone())
    return parsed


def _parse_optional_datetime(raw_value):
    value = (raw_value or '').strip()
    if not value:
        return None
    parsed = parse_datetime(value)
    if not parsed:
        return None
    if timezone.is_naive(parsed):
        parsed = timezone.make_aware(parsed, timezone.get_current_timezone())
    return parsed


def _sanitize_color_hex(raw_value):
    value = (raw_value or '').strip()
    if not value:
        return ''
    if not value.startswith('#'):
        value = f'#{value}'
    if re.fullmatch(r'#[0-9A-Fa-f]{6}', value):
        return value.upper()
    return ''


def _serialize_news_category(category):
    return {
        'id': category.id,
        'name': category.name,
        'slug': category.slug,
        'color_hex': category.color_hex or '',
        'created_at': category.created_at.isoformat() if category.created_at else '',
        'updated_at': category.updated_at.isoformat() if category.updated_at else '',
    }


def _serialize_news_item(item, *, include_unpublished=False, include_content=True):
    if not include_unpublished and not item.is_published:
        return None

    return {
        'id': item.id,
        'title': item.title,
        'slug': item.slug,
        'summary': item.summary or '',
        'content': item.content if include_content else '',
        'category': item.category.name if item.category_id else 'Xəbər',
        'category_id': item.category_id,
        'category_key': item.category.slug if item.category_id else '',
        'category_color': item.category.color_hex if item.category_id else '',
        'content_type': item.content_type or NewsItem.ContentType.NEWS,
        'side': item.side,
        'priority': int(item.priority or 0),
        'event_date': item.event_date.isoformat() if item.event_date else '',
        'event_location': item.event_location or '',
        'event_status': item.event_status or '',
        'cover_url': item.cover.url if item.cover else '',
        'seo_title': item.seo_title or '',
        'seo_description': item.seo_description or '',
        'seo_keywords': item.seo_keywords or '',
        'is_published': bool(item.is_published),
        'published_at': item.published_at.isoformat() if item.published_at else '',
        'created_at': item.created_at.isoformat() if item.created_at else '',
        'updated_at': item.updated_at.isoformat() if item.updated_at else '',
        'created_by': item.created_by.username if item.created_by_id else '',
        'updated_by': item.updated_by.username if item.updated_by_id else '',
    }


def _validate_news_cover_file(cover_file):
    if not cover_file:
        return None
    max_size_bytes = 5 * 1024 * 1024
    if cover_file.size and cover_file.size > max_size_bytes:
        return 'Cover şəkli maksimum 5MB ola bilər.'
    try:
        width, height = get_image_dimensions(cover_file)
        if width and height and (width < 320 or height < 180):
            return 'Cover şəkli ən az 320x180 olmalıdır.'
    except Exception:
        return 'Cover şəkli oxuna bilmədi.'
    return None


def _validate_home_spotlight_media_file(media_file):
    if not media_file:
        return None
    max_size_bytes = 6 * 1024 * 1024
    if media_file.size and media_file.size > max_size_bytes:
        return 'Spotlight media maksimum 6MB ola bilər.'
    try:
        width, height = get_image_dimensions(media_file)
        if width and height and (width < 320 or height < 180):
            return 'Spotlight media ən az 320x180 olmalıdır.'
    except Exception:
        return 'Spotlight media faylı oxuna bilmədi.'
    return None


def _validate_media_asset_file(file_obj):
    if not file_obj:
        return 'Media faylı mütləqdir.'
    max_size_bytes = 10 * 1024 * 1024
    if file_obj.size and file_obj.size > max_size_bytes:
        return 'Media faylı maksimum 10MB ola bilər.'
    return None


def _normalize_media_type(raw_value):
    value = (raw_value or '').strip().lower()
    if value in {MediaAsset.MediaType.IMAGE, MediaAsset.MediaType.VIDEO, MediaAsset.MediaType.FILE}:
        return value
    return MediaAsset.MediaType.IMAGE


def _serialize_media_asset(item):
    return {
        'id': item.id,
        'title': item.title or '',
        'alt_text': item.alt_text or '',
        'caption': item.caption or '',
        'media_type': item.media_type,
        'file_url': item.file.url if item.file else '',
        'file_name': item.file.name.split('/')[-1] if item.file else '',
        'is_active': bool(item.is_active),
        'created_at': item.created_at.isoformat() if item.created_at else '',
        'updated_at': item.updated_at.isoformat() if item.updated_at else '',
        'uploaded_by': item.uploaded_by.username if item.uploaded_by_id else '',
    }


def _build_news_slug(raw_title, *, exclude_id=None):
    base_slug = slugify(raw_title or '') or 'news'
    slug_candidate = base_slug
    counter = 1
    qs = NewsItem.objects.all()
    if exclude_id:
        qs = qs.exclude(pk=exclude_id)
    while qs.filter(slug=slug_candidate).exists():
        counter += 1
        slug_candidate = f'{base_slug}-{counter}'
    return slug_candidate


def _build_news_category_slug(raw_name, *, exclude_id=None):
    base_slug = slugify(raw_name or '') or 'news-category'
    slug_candidate = base_slug
    counter = 1
    qs = NewsCategory.objects.all()
    if exclude_id:
        qs = qs.exclude(pk=exclude_id)
    while qs.filter(slug=slug_candidate).exists():
        counter += 1
        slug_candidate = f'{base_slug}-{counter}'
    return slug_candidate


def _mask_email(email):
    value = (email or '').strip()
    if '@' not in value:
        return value
    name, domain = value.split('@', 1)
    if len(name) <= 2:
        masked_name = name[0] + '*'
    else:
        masked_name = name[:2] + '*' * max(len(name) - 2, 1)
    return f'{masked_name}@{domain}'


def _client_ip(request):
    forwarded = (request.META.get('HTTP_X_FORWARDED_FOR') or '').strip()
    if forwarded:
        return forwarded.split(',')[0].strip()
    return (request.META.get('REMOTE_ADDR') or '').strip() or None


def _serialize_product_request(request_obj):
    return {
        'id': request_obj.id,
        'status': request_obj.status,
        'note': request_obj.note or '',
        'review_note': request_obj.review_note or '',
        'requested_by': request_obj.requested_by.username if request_obj.requested_by else '',
        'reviewed_by': request_obj.reviewed_by.username if request_obj.reviewed_by else '',
        'created_at': request_obj.created_at.isoformat() if request_obj.created_at else '',
        'reviewed_at': request_obj.reviewed_at.isoformat() if request_obj.reviewed_at else None,
        'items': [
            {
                'id': item.id,
                'product_id': item.product_id,
                'product_name': item.product_name,
                'sku': item.sku,
                'quantity': int(item.quantity or 0),
            }
            for item in request_obj.items.all()
        ],
    }


def _resolve_student_for_user(user):
    if not user or not user.is_authenticated:
        return None

    email = (user.email or '').strip().lower()
    if email:
        student = Student.objects.filter(email__iexact=email).order_by('-id').first()
        if student:
            return student

    registration = (
        RegistrationRequest.objects
        .select_related('student')
        .filter(created_user=user, student__isnull=False)
        .order_by('-created_at')
        .first()
    )
    if registration and registration.student:
        return registration.student
    return None


HOME_SPOTLIGHT_DEFAULTS = {
    'title': 'ASOIU Startup Hub',
    'summary': 'Backenddən idarə olunan media və mətn bölməsi.',
    'content': 'Bu konteynerdə admin tərəfindən seçilən əsas mesaj və media göstərilir.',
}


def _serialize_home_spotlight(spotlight):
    if not spotlight:
        return {
            'title': HOME_SPOTLIGHT_DEFAULTS['title'],
            'summary': HOME_SPOTLIGHT_DEFAULTS['summary'],
            'content': HOME_SPOTLIGHT_DEFAULTS['content'],
            'media_url': '',
            'updated_at': '',
        }
    return {
        'id': spotlight.id,
        'title': spotlight.title,
        'summary': spotlight.summary or '',
        'content': spotlight.content or '',
        'media_url': spotlight.media.url if spotlight.media else '',
        'updated_at': spotlight.updated_at.isoformat() if spotlight.updated_at else '',
    }


def _extract_registration_payload(payload):
    first_name = (payload.get('first_name') or '').strip()
    last_name = (payload.get('last_name') or '').strip()
    father_name = (payload.get('father_name') or '').strip()
    email = (payload.get('email') or '').strip().lower()
    student_card_number = (payload.get('student_card_number') or '').strip()
    password = (payload.get('password') or '').strip() or student_card_number
    return {
        'first_name': first_name,
        'last_name': last_name,
        'father_name': father_name,
        'email': email,
        'student_card_number': student_card_number,
        'password': password,
    }


def _validate_registration_payload(
    registration_data,
    *,
    create_duplicate_student_card_request=False,
    duplicate_note='Frontend qeydiyyat sorğusu',
):
    first_name = registration_data['first_name']
    last_name = registration_data['last_name']
    father_name = registration_data['father_name']
    email = registration_data['email']
    student_card_number = registration_data['student_card_number']

    if not first_name or not last_name or not father_name or not email or not student_card_number:
        return _api_error(
            'Bütün sahələr mütləqdir: ad, soyad, ata adı, email, tələbə bileti nömrəsi.',
            status=400,
            code='validation_error',
        )
    try:
        validate_email(email)
    except ValidationError:
        return _api_error('Email formatı yanlışdır.', status=400, code='validation_error')

    if User.objects.filter(email__iexact=email).exists():
        return _api_error(
            'Bu email artıq istifadə olunur.',
            status=409,
            code='duplicate_email',
        )

    existing_student = Student.objects.filter(student_card_number__iexact=student_card_number).first()
    can_relink = bool(
        existing_student
        and existing_student.user_id is None
        and (existing_student.email or '').strip().lower() == email.lower()
    )
    if existing_student and not can_relink:
        if create_duplicate_student_card_request:
            RegistrationRequest.objects.create(
                first_name=first_name,
                last_name=last_name,
                father_name=father_name,
                email=email,
                student_card_number=student_card_number,
                status=RegistrationRequest.Status.REJECTED,
                note=duplicate_note,
                review_note='Bu tələbə bileti nömrəsi artıq mövcuddur.',
            )
        return _api_error(
            'Bu tələbə bileti nömrəsi artıq qeydiyyatdan keçib.',
            status=409,
            code='duplicate_student_card',
        )
    return None


def _create_student_account(registration_data, *, request_note='Frontend qeydiyyat sorğusu'):
    first_name = registration_data['first_name']
    last_name = registration_data['last_name']
    father_name = registration_data['father_name']
    email = registration_data['email']
    student_card_number = registration_data['student_card_number']
    password = registration_data['password']

    full_name = f'{first_name} {last_name}'.strip()
    username_seed = student_card_number or f'{first_name}.{last_name}'
    username = _generate_unique_username(username_seed)

    with transaction.atomic():
        user = User.objects.create_user(
            username=username,
            password=password,
            first_name=first_name,
            last_name=last_name,
            email=email,
        )
        student_group, _ = Group.objects.get_or_create(name=ROLE_STUDENT)
        user.groups.add(student_group)
        student = Student.objects.select_for_update().filter(
            student_card_number__iexact=student_card_number,
            user__isnull=True,
            email__iexact=email,
        ).first()
        if student:
            student.user = user
            student.full_name = full_name
            student.father_name = father_name
            student.is_active = True
            student.save(update_fields=['user', 'full_name', 'father_name', 'is_active'])
        else:
            student = Student.objects.create(
                user=user,
                full_name=full_name,
                father_name=father_name,
                student_card_number=student_card_number,
                email=email,
                is_active=True,
            )
        RegistrationRequest.objects.create(
            first_name=first_name,
            last_name=last_name,
            father_name=father_name,
            email=email,
            student_card_number=student_card_number,
            status=RegistrationRequest.Status.PENDING,
            note=request_note,
            created_user=user,
            student=student,
        )
    return user, student


@csrf_exempt
@require_POST
def request_register_student_otp(request):
    try:
        payload = json.loads(request.body.decode('utf-8') or '{}')
    except Exception:
        payload = {}

    registration_data = _extract_registration_payload(payload)
    validation_error = _validate_registration_payload(registration_data)
    if validation_error:
        return validation_error

    now = timezone.now()
    cooldown_seconds = int(getattr(settings, 'API_REGISTER_OTP_COOLDOWN_SECONDS', 30))
    active_challenge = (
        RegistrationOtpChallenge.objects
        .filter(
            email__iexact=registration_data['email'],
            student_card_number__iexact=registration_data['student_card_number'],
            is_used=False,
            expires_at__gt=now,
        )
        .order_by('-created_at')
        .first()
    )
    if active_challenge and cooldown_seconds > 0:
        elapsed = int((now - active_challenge.created_at).total_seconds())
        if elapsed < cooldown_seconds:
            return _api_ok(
                {
                    'meta': {'version': 'v1'},
                    'message': 'Qeydiyyat OTP-si artıq göndərilib. Yenidən göndərmək üçün qısa müddət gözləyin.',
                    'item': {
                        'challenge_id': active_challenge.id,
                        'masked_email': _mask_email(registration_data['email']),
                        'expires_at': active_challenge.expires_at.isoformat(),
                        'cooldown_seconds_left': cooldown_seconds - elapsed,
                    },
                }
            )

    raw_otp = f"{secrets.randbelow(1000000):06d}"
    ttl_seconds = int(getattr(settings, 'API_REGISTER_OTP_TTL_SECONDS', 300))
    expires_at = now + timedelta(seconds=ttl_seconds)
    challenge = RegistrationOtpChallenge.objects.create(
        first_name=registration_data['first_name'],
        last_name=registration_data['last_name'],
        father_name=registration_data['father_name'],
        email=registration_data['email'],
        student_card_number=registration_data['student_card_number'],
        otp_hash=_otp_hash(raw_otp),
        expires_at=expires_at,
        ip_address=_client_ip(request),
    )

    try:
        send_mail(
            subject='Inventory qeydiyyat OTP kodu',
            message=(
                f'Qeydiyyat üçün OTP kodunuz: {raw_otp}\n'
                f'Kod {ttl_seconds // 60} dəqiqə etibarlıdır.\n'
                f'Əgər bu əməliyyatı siz etməmisinizsə, bu məktubu nəzərə almayın.'
            ),
            from_email=getattr(settings, 'DEFAULT_FROM_EMAIL', 'noreply@inventory.local'),
            recipient_list=[registration_data['email']],
            fail_silently=False,
        )
    except Exception:
        challenge.delete()
        return _api_error(
            'Qeydiyyat OTP email göndərilmədi. Mail konfiqurasiyasını yoxlayın.',
            status=500,
            code='email_send_failed',
        )

    item = {
        'challenge_id': challenge.id,
        'masked_email': _mask_email(registration_data['email']),
        'expires_at': expires_at.isoformat(),
        'cooldown_seconds_left': max(cooldown_seconds, 0),
    }
    if settings.DEBUG:
        item['debug_otp'] = raw_otp

    return _api_ok(
        {
            'meta': {'version': 'v1'},
            'message': 'Qeydiyyat OTP kodu emailə göndərildi.',
            'item': item,
        }
    )


@csrf_exempt
@require_POST
def verify_register_student_otp(request):
    try:
        payload = json.loads(request.body.decode('utf-8') or '{}')
    except Exception:
        payload = {}

    challenge_id = payload.get('challenge_id')
    otp = (payload.get('otp') or '').strip()
    if not challenge_id or not otp:
        return _api_error('challenge_id və otp mütləqdir.', status=400, code='validation_error')

    try:
        challenge_id = int(challenge_id)
    except (TypeError, ValueError):
        return _api_error('challenge_id yanlışdır.', status=400, code='validation_error')

    challenge = RegistrationOtpChallenge.objects.filter(pk=challenge_id).first()
    if not challenge:
        return _api_error('Qeydiyyat OTP sorğusu tapılmadı.', status=404, code='otp_challenge_not_found')

    if challenge.is_used:
        return _api_error('Bu OTP artıq istifadə olunub.', status=400, code='otp_already_used')

    if challenge.expires_at <= timezone.now():
        return _api_error('OTP müddəti bitib.', status=400, code='otp_expired')

    max_attempts = int(getattr(settings, 'API_REGISTER_OTP_MAX_ATTEMPTS', 5))
    if challenge.attempts >= max_attempts:
        return _api_error('OTP cəhd limiti dolub.', status=429, code='otp_attempts_exceeded')

    if not secrets.compare_digest(challenge.otp_hash, _otp_hash(otp)):
        challenge.attempts += 1
        challenge.save(update_fields=['attempts'])
        return _api_error('OTP yanlışdır.', status=400, code='otp_invalid')

    provided_password = (payload.get('password') or '').strip()
    account_password = provided_password or challenge.student_card_number

    registration_data = {
        'first_name': challenge.first_name,
        'last_name': challenge.last_name,
        'father_name': challenge.father_name,
        'email': challenge.email,
        'student_card_number': challenge.student_card_number,
        'password': account_password,
    }
    validation_error = _validate_registration_payload(
        registration_data,
        create_duplicate_student_card_request=True,
        duplicate_note='Frontend OTP qeydiyyat sorğusu',
    )
    if validation_error:
        return validation_error

    user, student = _create_student_account(
        registration_data,
        request_note='Frontend OTP qeydiyyat sorğusu',
    )

    challenge.is_used = True
    challenge.verified_at = timezone.now()
    challenge.save(update_fields=['is_used', 'verified_at'])

    login(request, user, backend='django.contrib.auth.backends.ModelBackend')

    return _api_ok(
        {
            'meta': {'version': 'v1'},
            'item': {
                **_build_auth_user_payload(user, student=student, full_name=student.full_name),
                'father_name': student.father_name,
            },
        },
        status=201,
    )


@csrf_exempt
@require_POST
def register_student(request):
    try:
        payload = json.loads(request.body.decode('utf-8') or '{}')
    except Exception:
        payload = {}

    registration_data = _extract_registration_payload(payload)
    validation_error = _validate_registration_payload(
        registration_data,
        create_duplicate_student_card_request=True,
        duplicate_note='Frontend qeydiyyat sorğusu',
    )
    if validation_error:
        return validation_error

    user, student = _create_student_account(registration_data, request_note='Frontend qeydiyyat sorğusu')
    login(request, user, backend='django.contrib.auth.backends.ModelBackend')

    return _api_ok(
        {
            'meta': {'version': 'v1'},
            'item': {
                **_build_auth_user_payload(user, student=student, full_name=student.full_name),
                'father_name': student.father_name,
            },
        },
        status=201,
    )


@csrf_exempt
@require_POST
def login_user(request):
    try:
        payload = json.loads(request.body.decode('utf-8') or '{}')
    except Exception:
        payload = {}

    identifier = (
        payload.get('identifier')
        or payload.get('username')
        or payload.get('student_card_number')
        or ''
    ).strip()
    password = (payload.get('password') or '').strip()

    if not identifier or not password:
        return _api_error(
            'identifier və password mütləqdir.',
            status=400,
            code='validation_error',
        )

    user = _find_user_by_identifier(identifier)
    if not user:
        return _api_error(
            'İstifadəçi adı və ya şifrə yanlışdır.',
            status=401,
            code='authentication_failed',
        )

    authenticated_user = authenticate(request, username=user.username, password=password)
    if not authenticated_user:
        return _api_error(
            _authentication_failed_message(request, user),
            status=401,
            code='authentication_failed',
        )

    login(request, authenticated_user, backend='django.contrib.auth.backends.ModelBackend')

    return _api_ok(
        {
            'meta': {'version': 'v1'},
            'item': _build_auth_user_payload(authenticated_user),
        }
    )


@csrf_exempt
@require_POST
def request_login_otp(request):
    try:
        payload = json.loads(request.body.decode('utf-8') or '{}')
    except Exception:
        payload = {}

    identifier = (
        payload.get('identifier')
        or payload.get('username')
        or payload.get('student_card_number')
        or ''
    ).strip()
    password = (payload.get('password') or '').strip()

    if not identifier or not password:
        return _api_error(
            'identifier və password mütləqdir.',
            status=400,
            code='validation_error',
        )

    user = _find_user_by_identifier(identifier)
    if not user:
        return _api_error(
            'İstifadəçi adı və ya şifrə yanlışdır.',
            status=401,
            code='authentication_failed',
        )

    authenticated_user = authenticate(request, username=user.username, password=password)
    if not authenticated_user:
        return _api_error(
            _authentication_failed_message(request, user),
            status=401,
            code='authentication_failed',
        )

    user_email = (authenticated_user.email or '').strip().lower()
    if not user_email:
        return _api_error(
            'Bu hesab üçün email təyin edilməyib.',
            status=400,
            code='email_not_set',
        )

    now = timezone.now()
    cooldown_seconds = int(getattr(settings, 'API_LOGIN_OTP_COOLDOWN_SECONDS', 30))
    active_challenge = (
        LoginOtpChallenge.objects
        .filter(user=authenticated_user, is_used=False, expires_at__gt=now)
        .order_by('-created_at')
        .first()
    )
    if active_challenge and cooldown_seconds > 0:
        elapsed = int((now - active_challenge.created_at).total_seconds())
        if elapsed < cooldown_seconds:
            item = {
                'challenge_id': active_challenge.id,
                'masked_email': _mask_email(user_email),
                'expires_at': active_challenge.expires_at.isoformat(),
                'cooldown_seconds_left': cooldown_seconds - elapsed,
            }
            return _api_ok(
                {
                    'meta': {'version': 'v1'},
                    'message': 'OTP artıq göndərilib. Yenidən göndərmək üçün qısa müddət gözləyin.',
                    'item': item,
                }
            )

    raw_otp = f"{secrets.randbelow(1000000):06d}"
    ttl_seconds = int(getattr(settings, 'API_LOGIN_OTP_TTL_SECONDS', 300))
    expires_at = now + timedelta(seconds=ttl_seconds)
    challenge = LoginOtpChallenge.objects.create(
        user=authenticated_user,
        identifier=identifier,
        email=user_email,
        otp_hash=_otp_hash(raw_otp),
        expires_at=expires_at,
        ip_address=_client_ip(request),
    )

    try:
        send_mail(
            subject='Inventory OTP kodu',
            message=(
                f'Sizin OTP kodunuz: {raw_otp}\n'
                f'Kod {ttl_seconds // 60} dəqiqə etibarlıdır.\n'
                f'Əgər bu əməliyyatı siz etməmisinizsə, bu məktubu nəzərə almayın.'
            ),
            from_email=getattr(settings, 'DEFAULT_FROM_EMAIL', 'noreply@inventory.local'),
            recipient_list=[user_email],
            fail_silently=False,
        )
    except Exception:
        challenge.delete()
        return _api_error(
            'OTP email göndərilmədi. Mail konfiqurasiyasını yoxlayın.',
            status=500,
            code='email_send_failed',
        )

    item = {
        'challenge_id': challenge.id,
        'masked_email': _mask_email(user_email),
        'expires_at': expires_at.isoformat(),
        'cooldown_seconds_left': max(cooldown_seconds, 0),
    }
    if settings.DEBUG:
        item['debug_otp'] = raw_otp

    return _api_ok(
        {
            'meta': {'version': 'v1'},
            'message': 'OTP emailə göndərildi.',
            'item': item,
        }
    )


@csrf_exempt
@require_POST
def verify_login_otp(request):
    try:
        payload = json.loads(request.body.decode('utf-8') or '{}')
    except Exception:
        payload = {}

    challenge_id = payload.get('challenge_id')
    otp = (payload.get('otp') or '').strip()
    if not challenge_id or not otp:
        return _api_error('challenge_id və otp mütləqdir.', status=400, code='validation_error')

    try:
        challenge_id = int(challenge_id)
    except (TypeError, ValueError):
        return _api_error('challenge_id yanlışdır.', status=400, code='validation_error')

    challenge = LoginOtpChallenge.objects.select_related('user').filter(pk=challenge_id).first()
    if not challenge:
        return _api_error('OTP sorğusu tapılmadı.', status=404, code='otp_challenge_not_found')

    if challenge.is_used:
        return _api_error('Bu OTP artıq istifadə olunub.', status=400, code='otp_already_used')

    if challenge.expires_at <= timezone.now():
        return _api_error('OTP müddəti bitib.', status=400, code='otp_expired')

    max_attempts = int(getattr(settings, 'API_LOGIN_OTP_MAX_ATTEMPTS', 5))
    if challenge.attempts >= max_attempts:
        return _api_error('OTP cəhd limiti dolub.', status=429, code='otp_attempts_exceeded')

    if not secrets.compare_digest(challenge.otp_hash, _otp_hash(otp)):
        challenge.attempts += 1
        challenge.save(update_fields=['attempts'])
        return _api_error('OTP yanlışdır.', status=400, code='otp_invalid')

    challenge.is_used = True
    challenge.verified_at = timezone.now()
    challenge.save(update_fields=['is_used', 'verified_at'])

    login(request, challenge.user, backend='django.contrib.auth.backends.ModelBackend')

    return _api_ok(
        {
            'meta': {'version': 'v1'},
            'item': _build_auth_user_payload(challenge.user),
        }
    )


@api_session_or_token_required
@require_POST
def logout_user(request):
    logout(request)
    return _api_ok(
        {
            'meta': {'version': 'v1'},
            'message': 'Hesabdan çıxış edildi.',
        }
    )


@api_session_or_token_required
@require_GET
def entrypoint(request):
    return _api_ok(build_bootstrap_payload(request=request, user=request.user, framework='rest'))


@api_session_or_token_required
@require_GET
def health(request):
    if not can_api_read(request.user):
        return _api_error('Bu əməliyyat üçün icazə yoxdur.', status=403, code='permission_denied')
    return _api_ok({
        'version': 'v1',
        'service': 'inventory_system',
    })


@api_session_or_token_required
@require_GET
def products(request):
    if not can_api_read(request.user):
        return _api_error('Bu əməliyyat üçün icazə yoxdur.', status=403, code='permission_denied')

    q = (request.GET.get('q') or '').strip()
    raw_category_id = (request.GET.get('category_id') or '').strip()
    limit, offset = parse_limit_offset(request.GET.get('limit'), request.GET.get('offset'))
    category_id = None
    if raw_category_id:
        try:
            category_id = int(raw_category_id)
        except (TypeError, ValueError):
            return _api_error('category_id yanlışdır.', status=400, code='validation_error')

    qs = Product.objects.select_related('category').all().order_by('name')
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(sku__icontains=q))
    if category_id is not None:
        if not Category.objects.filter(pk=category_id).exists():
            return _api_error('Kateqoriya tapılmadı.', status=404, code='not_found')
        qs = qs.filter(category_id=category_id)

    total = qs.count()
    products_qs = list(qs[offset: offset + limit])
    stock_map, in_use_map, defect_map = build_product_maps()
    items = [build_product_payload(p, stock_map, in_use_map, defect_map) for p in products_qs]

    return _api_ok({
        'meta': {'version': 'v1', 'limit': limit, 'offset': offset, 'total': total},
        'items': items,
    })


@api_session_or_token_required
@require_GET
def product_categories(request):
    if not can_api_read(request.user):
        return _api_error('Bu əməliyyat üçün icazə yoxdur.', status=403, code='permission_denied')
    rows = Category.objects.order_by('name').values('id', 'name')
    return _api_ok({
        'meta': {'version': 'v1', 'total': len(rows)},
        'items': list(rows),
    })


@require_GET
def news_feed(request):
    if request.user.is_authenticated and not can_api_read(request.user):
        return _api_error('Bu əməliyyat üçün icazə yoxdur.', status=403, code='permission_denied')

    role_limit = _news_limit_for_user(request.user)
    default_limit = max(int(getattr(settings, 'API_NEWS_DEFAULT_LIMIT', 8)), 1)
    raw_limit = request.GET.get('limit')
    raw_offset = request.GET.get('offset')
    try:
        limit = int(raw_limit or default_limit)
    except (TypeError, ValueError):
        return _api_error('limit yanlışdır.', status=400, code='validation_error')
    try:
        offset = int(raw_offset or 0)
    except (TypeError, ValueError):
        return _api_error('offset yanlışdır.', status=400, code='validation_error')
    if limit < 1:
        return _api_error('limit ən az 1 olmalıdır.', status=400, code='validation_error')
    if offset < 0:
        return _api_error('offset mənfi ola bilməz.', status=400, code='validation_error')
    if limit > role_limit:
        return _api_error(
            f'Bu rol üçün maksimum xəbər limiti {role_limit}-dur.',
            status=400,
            code='validation_error',
        )

    side = (request.GET.get('side') or '').strip().lower()
    if side in {'all', '*'}:
        side = ''
    if side and side not in {'left', 'right'}:
        return _api_error('side yanlışdır. left/right istifadə edin.', status=400, code='validation_error')
    q = (request.GET.get('q') or '').strip().lower()
    content_type = (request.GET.get('content_type') or NewsItem.ContentType.NEWS).strip().lower()
    if content_type == 'all':
        content_type = ''
    if content_type and content_type not in {NewsItem.ContentType.NEWS, NewsItem.ContentType.EVENT}:
        return _api_error('content_type yanlışdır. news/event istifadə edin.', status=400, code='validation_error')

    cache_key = f'api:news:v1:{limit}:{offset}:{side}:{q}:{content_type}'
    cache_ttl = max(int(getattr(settings, 'API_NEWS_CACHE_TTL_SECONDS', 60)), 0)
    cached_payload = cache.get(cache_key) if cache_ttl else None
    if cached_payload is None:
        now = timezone.now()
        rows_qs = (
            NewsItem.objects
            .select_related('category')
            .filter(is_published=True)
            .filter(Q(published_at__isnull=True) | Q(published_at__lte=now))
            .order_by('-priority', '-published_at', '-created_at')
        )
        if side:
            rows_qs = rows_qs.filter(side=side)
        if content_type:
            rows_qs = rows_qs.filter(content_type=content_type)
        if q:
            rows_qs = rows_qs.filter(
                Q(title__icontains=q)
                | Q(summary__icontains=q)
                | Q(content__icontains=q)
                | Q(category__name__icontains=q)
            )
        total = rows_qs.count()
        rows = list(rows_qs[offset: offset + limit])
        filtered_rows = []
        for row in rows:
            payload = _serialize_news_item(row, include_unpublished=False, include_content=False)
            if payload:
                filtered_rows.append(payload)
        payload = {
            'total': total,
            'items': filtered_rows,
        }
        if cache_ttl:
            cache.set(cache_key, payload, cache_ttl)
    else:
        payload = cached_payload

    items = payload.get('items') if isinstance(payload, dict) else []
    total = int(payload.get('total', len(items))) if isinstance(payload, dict) else len(items)

    return _api_ok(
        {
            'meta': {
                'version': 'v1',
                'source': 'backend-cms',
                'limit': limit,
                'offset': offset,
                'total': total,
                'role_limit': role_limit,
                'content_type': content_type or 'all',
            },
            'items': items,
        }
    )


@api_session_or_token_required
@require_GET
def media_feed(request):
    if not can_api_read(request.user):
        return _api_error('Bu əməliyyat üçün icazə yoxdur.', status=403, code='permission_denied')

    limit, offset = parse_limit_offset(request.GET.get('limit'), request.GET.get('offset'), default_limit=20, max_limit=100)
    media_type = _normalize_media_type(request.GET.get('media_type'))
    q = (request.GET.get('q') or '').strip()

    qs = MediaAsset.objects.filter(is_active=True).order_by('-created_at', '-id')
    if request.GET.get('media_type'):
        qs = qs.filter(media_type=media_type)
    if q:
        qs = qs.filter(
            Q(title__icontains=q)
            | Q(alt_text__icontains=q)
            | Q(caption__icontains=q)
        )

    total = qs.count()
    rows = list(qs[offset: offset + limit])
    return _api_ok({
        'meta': {'version': 'v1', 'limit': limit, 'offset': offset, 'total': total},
        'items': [_serialize_media_asset(row) for row in rows],
    })


@require_GET
def home_spotlight(request):
    if request.user.is_authenticated and not can_api_read(request.user):
        return _api_error('Bu əməliyyat üçün icazə yoxdur.', status=403, code='permission_denied')

    try:
        spotlight = HomeSpotlight.objects.filter(is_active=True).order_by('-updated_at', '-id').first()
    except (OperationalError, ProgrammingError):
        spotlight = None

    return _api_ok({
        'meta': {'version': 'v1'},
        'item': _serialize_home_spotlight(spotlight),
    })


@csrf_exempt
@api_session_or_token_required
def cms_home_spotlight(request):
    if request.method not in {'GET', 'PATCH'}:
        return _api_error('Method not allowed', status=405, code='method_not_allowed')
    if not _can_manage_news_cms(request.user):
        return _api_error('Bu əməliyyat yalnız admin üçündür.', status=403, code='permission_denied')

    spotlight = HomeSpotlight.objects.filter(is_active=True).order_by('-updated_at', '-id').first()
    if request.method == 'GET':
        return _api_ok({'meta': {'version': 'v1'}, 'item': _serialize_home_spotlight(spotlight)})

    payload, media_file = _extract_home_spotlight_payload(request)
    if not spotlight:
        spotlight = HomeSpotlight(
            title=HOME_SPOTLIGHT_DEFAULTS['title'],
            summary=HOME_SPOTLIGHT_DEFAULTS['summary'],
            content=HOME_SPOTLIGHT_DEFAULTS['content'],
            is_active=True,
        )

    selected_news = None
    raw_news_id = payload.get('news_id')
    if raw_news_id not in [None, '']:
        try:
            news_id = int(raw_news_id)
        except (TypeError, ValueError):
            return _api_error('news_id yanlışdır.', status=400, code='validation_error')
        selected_news = NewsItem.objects.filter(pk=news_id).first()
        if not selected_news:
            return _api_error('Seçilən xəbər tapılmadı.', status=404, code='not_found')
        spotlight.title = selected_news.title or spotlight.title
        spotlight.summary = selected_news.summary or ''
        spotlight.content = selected_news.content or ''
        if selected_news.cover:
            spotlight.media = selected_news.cover

    if 'title' in payload:
        title = (payload.get('title') or '').strip()
        if not title:
            return _api_error('Spotlight başlığı boş ola bilməz.', status=400, code='validation_error')
        spotlight.title = title
    if 'summary' in payload:
        spotlight.summary = (payload.get('summary') or '').strip()
    if 'content' in payload:
        spotlight.content = (payload.get('content') or '').strip()

    if not (spotlight.title or '').strip():
        spotlight.title = HOME_SPOTLIGHT_DEFAULTS['title']

    if _parse_bool(payload.get('clear_media'), default=False):
        if spotlight.media:
            spotlight.media.delete(save=False)
        spotlight.media = None

    if media_file:
        media_error = _validate_home_spotlight_media_file(media_file)
        if media_error:
            return _api_error(media_error, status=400, code='validation_error')
        spotlight.media = media_file

    spotlight.updated_by = request.user
    spotlight.save()
    return _api_ok({'meta': {'version': 'v1'}, 'item': _serialize_home_spotlight(spotlight)})


@csrf_exempt
@api_session_or_token_required
def cms_media_assets(request):
    if request.method not in {'GET', 'POST'}:
        return _api_error('Method not allowed', status=405, code='method_not_allowed')
    if not _can_manage_news_cms(request.user):
        return _api_error('Bu əməliyyat yalnız admin üçündür.', status=403, code='permission_denied')

    if request.method == 'GET':
        limit, offset = parse_limit_offset(request.GET.get('limit'), request.GET.get('offset'), default_limit=30, max_limit=200)
        media_type = _normalize_media_type(request.GET.get('media_type'))
        q = (request.GET.get('q') or '').strip()
        include_inactive = _parse_bool(request.GET.get('include_inactive'), default=False)

        qs = MediaAsset.objects.order_by('-created_at', '-id')
        if not include_inactive:
            qs = qs.filter(is_active=True)
        if request.GET.get('media_type'):
            qs = qs.filter(media_type=media_type)
        if q:
            qs = qs.filter(Q(title__icontains=q) | Q(alt_text__icontains=q) | Q(caption__icontains=q))

        total = qs.count()
        rows = list(qs[offset: offset + limit])
        return _api_ok({
            'meta': {'version': 'v1', 'limit': limit, 'offset': offset, 'total': total},
            'items': [_serialize_media_asset(row) for row in rows],
        })

    payload, file_obj = _extract_media_asset_payload(request)
    file_error = _validate_media_asset_file(file_obj)
    if file_error:
        return _api_error(file_error, status=400, code='validation_error')

    asset = MediaAsset.objects.create(
        title=(payload.get('title') or '').strip(),
        alt_text=(payload.get('alt_text') or '').strip(),
        caption=(payload.get('caption') or '').strip(),
        media_type=_normalize_media_type(payload.get('media_type')),
        file=file_obj,
        is_active=_parse_bool(payload.get('is_active'), default=True),
        uploaded_by=request.user,
    )
    return _api_ok({'meta': {'version': 'v1'}, 'item': _serialize_media_asset(asset)}, status=201)


@csrf_exempt
@api_session_or_token_required
def cms_media_asset_detail(request, asset_id):
    if request.method not in {'PATCH', 'DELETE'}:
        return _api_error('Method not allowed', status=405, code='method_not_allowed')
    if not _can_manage_news_cms(request.user):
        return _api_error('Bu əməliyyat yalnız admin üçündür.', status=403, code='permission_denied')

    asset = MediaAsset.objects.filter(pk=asset_id).first()
    if not asset:
        return _api_error('Media faylı tapılmadı.', status=404, code='not_found')

    if request.method == 'DELETE':
        if asset.file:
            asset.file.delete(save=False)
        asset.delete()
        return _api_ok({'meta': {'version': 'v1'}, 'item': {'id': asset_id, 'deleted': True}})

    payload, file_obj = _extract_media_asset_payload(request)
    if 'title' in payload:
        asset.title = (payload.get('title') or '').strip()
    if 'alt_text' in payload:
        asset.alt_text = (payload.get('alt_text') or '').strip()
    if 'caption' in payload:
        asset.caption = (payload.get('caption') or '').strip()
    if 'media_type' in payload:
        asset.media_type = _normalize_media_type(payload.get('media_type'))
    if 'is_active' in payload:
        asset.is_active = _parse_bool(payload.get('is_active'), default=asset.is_active)
    if _parse_bool(payload.get('clear_file'), default=False):
        if asset.file:
            asset.file.delete(save=False)
        asset.file = None

    if file_obj:
        file_error = _validate_media_asset_file(file_obj)
        if file_error:
            return _api_error(file_error, status=400, code='validation_error')
        asset.file = file_obj

    if not asset.file:
        return _api_error('Media faylı boş ola bilməz.', status=400, code='validation_error')

    asset.save()
    return _api_ok({'meta': {'version': 'v1'}, 'item': _serialize_media_asset(asset)})


@csrf_exempt
@api_session_or_token_required
def cms_news_categories(request):
    if not can_api_read(request.user):
        return _api_error('Bu əməliyyat üçün icazə yoxdur.', status=403, code='permission_denied')

    if request.method == 'GET':
        rows = list(NewsCategory.objects.order_by('name'))
        return _api_ok({
            'meta': {'version': 'v1', 'total': len(rows)},
            'items': [_serialize_news_category(row) for row in rows],
        })

    if request.method != 'POST':
        return _api_error('Method not allowed', status=405, code='method_not_allowed')
    if not _can_manage_news_cms(request.user):
        return _api_error('Bu əməliyyat yalnız admin üçündür.', status=403, code='permission_denied')

    try:
        payload = json.loads(request.body.decode('utf-8') or '{}')
    except Exception:
        payload = {}

    name = (payload.get('name') or '').strip()
    if not name:
        return _api_error('Kateqoriya adı mütləqdir.', status=400, code='validation_error')
    slug = (payload.get('slug') or '').strip()
    color_hex = _sanitize_color_hex(payload.get('color_hex'))

    if not slug:
        slug = _build_news_category_slug(name)
    else:
        slug = slugify(slug) or _build_news_category_slug(name)
        if NewsCategory.objects.filter(slug=slug).exists():
            return _api_error('Bu slug artıq istifadə olunur.', status=409, code='duplicate_slug')

    category = NewsCategory.objects.create(
        name=name,
        slug=slug,
        color_hex=color_hex,
    )
    return _api_ok({'meta': {'version': 'v1'}, 'item': _serialize_news_category(category)}, status=201)


@csrf_exempt
@api_session_or_token_required
def cms_news_category_detail(request, category_id):
    if request.method not in {'PATCH', 'DELETE'}:
        return _api_error('Method not allowed', status=405, code='method_not_allowed')
    if not _can_manage_news_cms(request.user):
        return _api_error('Bu əməliyyat yalnız admin üçündür.', status=403, code='permission_denied')

    category = NewsCategory.objects.filter(pk=category_id).first()
    if not category:
        return _api_error('Kateqoriya tapılmadı.', status=404, code='not_found')

    if request.method == 'DELETE':
        if category.news_items.exists():
            return _api_error('Kateqoriyaya bağlı xəbərlər var.', status=400, code='validation_error')
        category.delete()
        return _api_ok({'meta': {'version': 'v1'}, 'item': {'id': category_id, 'deleted': True}})

    try:
        payload = json.loads(request.body.decode('utf-8') or '{}')
    except Exception:
        payload = {}

    name = (payload.get('name') or '').strip()
    if name:
        category.name = name
    if 'color_hex' in payload:
        category.color_hex = _sanitize_color_hex(payload.get('color_hex'))
    if 'slug' in payload:
        raw_slug = (payload.get('slug') or '').strip()
        if raw_slug:
            slug = slugify(raw_slug) or _build_news_category_slug(category.name, exclude_id=category.id)
            if NewsCategory.objects.exclude(pk=category.id).filter(slug=slug).exists():
                return _api_error('Bu slug artıq istifadə olunur.', status=409, code='duplicate_slug')
            category.slug = slug
        else:
            category.slug = _build_news_category_slug(category.name, exclude_id=category.id)

    category.save()
    return _api_ok({'meta': {'version': 'v1'}, 'item': _serialize_news_category(category)})


@csrf_exempt
@api_session_or_token_required
def cms_news_items(request):
    if not can_api_read(request.user):
        return _api_error('Bu əməliyyat üçün icazə yoxdur.', status=403, code='permission_denied')
    if not _can_manage_news_cms(request.user):
        return _api_error('Bu əməliyyat yalnız admin üçündür.', status=403, code='permission_denied')

    if request.method == 'GET':
        limit, offset = parse_limit_offset(request.GET.get('limit'), request.GET.get('offset'))
        side = (request.GET.get('side') or '').strip().lower()
        if side and side not in {'left', 'right'}:
            return _api_error('side yanlışdır. left/right istifadə edin.', status=400, code='validation_error')
        q = (request.GET.get('q') or '').strip()
        include_unpublished = _parse_bool(request.GET.get('include_unpublished'), default=True)
        content_type = (request.GET.get('content_type') or '').strip().lower()
        if content_type and content_type not in {NewsItem.ContentType.NEWS, NewsItem.ContentType.EVENT}:
            return _api_error('content_type yanlışdır. news/event istifadə edin.', status=400, code='validation_error')

        raw_category_id = (request.GET.get('category_id') or '').strip()
        category_id = None
        if raw_category_id:
            try:
                category_id = int(raw_category_id)
            except (TypeError, ValueError):
                return _api_error('category_id yanlışdır.', status=400, code='validation_error')

        qs = NewsItem.objects.select_related('category', 'created_by', 'updated_by').order_by(
            '-priority', '-published_at', '-created_at',
        )
        if side:
            qs = qs.filter(side=side)
        if content_type:
            qs = qs.filter(content_type=content_type)
        if category_id is not None:
            qs = qs.filter(category_id=category_id)
        if q:
            qs = qs.filter(
                Q(title__icontains=q)
                | Q(summary__icontains=q)
                | Q(content__icontains=q)
                | Q(seo_title__icontains=q)
                | Q(category__name__icontains=q)
            )
        if not include_unpublished:
            now = timezone.now()
            qs = qs.filter(is_published=True).filter(Q(published_at__isnull=True) | Q(published_at__lte=now))

        total = qs.count()
        rows = list(qs[offset: offset + limit])
        items = [
            _serialize_news_item(row, include_unpublished=True, include_content=True)
            for row in rows
        ]
        return _api_ok({
            'meta': {'version': 'v1', 'limit': limit, 'offset': offset, 'total': total},
            'items': items,
        })

    if request.method != 'POST':
        return _api_error('Method not allowed', status=405, code='method_not_allowed')

    payload, cover_file = _extract_news_payload(request)
    title = (payload.get('title') or '').strip()
    if not title:
        return _api_error('Başlıq mütləqdir.', status=400, code='validation_error')
    summary = (payload.get('summary') or '').strip()
    content = (payload.get('content') or '').strip()
    if len(summary) > 300:
        return _api_error('Qısa məzmun 300 simvoldan çox ola bilməz.', status=400, code='validation_error')

    side = (payload.get('side') or NewsItem.Side.LEFT).strip().lower()
    if side not in {'left', 'right'}:
        return _api_error('side yanlışdır. left/right istifadə edin.', status=400, code='validation_error')
    content_type = (payload.get('content_type') or NewsItem.ContentType.NEWS).strip().lower()
    if content_type not in {NewsItem.ContentType.NEWS, NewsItem.ContentType.EVENT}:
        return _api_error('content_type yanlışdır. news/event istifadə edin.', status=400, code='validation_error')
    priority = _parse_int(payload.get('priority'), default=0)
    is_published = _parse_bool(payload.get('is_published'), default=True)
    published_at = _parse_published_at(payload.get('published_at'))
    if payload.get('published_at') and not published_at:
        return _api_error('published_at formatı yanlışdır.', status=400, code='validation_error')
    raw_event_date = payload.get('event_date')
    event_date = _parse_optional_datetime(raw_event_date)
    if raw_event_date not in [None, ''] and not event_date:
        return _api_error('event_date formatı yanlışdır.', status=400, code='validation_error')
    event_location = (payload.get('event_location') or '').strip()
    event_status = (payload.get('event_status') or '').strip()

    raw_slug = (payload.get('slug') or '').strip()
    slug = slugify(raw_slug) if raw_slug else _build_news_slug(title)
    if not slug:
        slug = _build_news_slug(title)
    if NewsItem.objects.filter(slug=slug).exists():
        return _api_error('Bu slug artıq istifadə olunur.', status=409, code='duplicate_slug')

    category = None
    raw_category_id = payload.get('category_id')
    if raw_category_id not in [None, '']:
        try:
            raw_category_id = int(raw_category_id)
        except (TypeError, ValueError):
            return _api_error('category_id yanlışdır.', status=400, code='validation_error')
        category = NewsCategory.objects.filter(pk=raw_category_id).first()
        if not category:
            return _api_error('Kateqoriya tapılmadı.', status=404, code='not_found')
    elif content_type == NewsItem.ContentType.NEWS:
        category = (
            NewsCategory.objects.filter(slug='xeber').first()
            or NewsCategory.objects.filter(name__iexact='Xəbər').first()
        )

    cover_error = _validate_news_cover_file(cover_file)
    if cover_error:
        return _api_error(cover_error, status=400, code='validation_error')

    if is_published and not published_at:
        published_at = timezone.now()
    if not is_published:
        published_at = None

    news = NewsItem.objects.create(
        title=title,
        slug=slug,
        summary=summary,
        content=content,
        category=category,
        content_type=content_type,
        side=side,
        priority=priority,
        event_date=event_date,
        event_location=event_location,
        event_status=event_status,
        cover=cover_file,
        seo_title=(payload.get('seo_title') or '').strip(),
        seo_description=(payload.get('seo_description') or '').strip(),
        seo_keywords=(payload.get('seo_keywords') or '').strip(),
        is_published=is_published,
        published_at=published_at,
        created_by=request.user,
        updated_by=request.user,
    )
    news = NewsItem.objects.select_related('category', 'created_by', 'updated_by').get(pk=news.pk)
    return _api_ok(
        {'meta': {'version': 'v1'}, 'item': _serialize_news_item(news, include_unpublished=True, include_content=True)},
        status=201,
    )


@csrf_exempt
@api_session_or_token_required
def cms_news_item_detail(request, news_id):
    if request.method not in {'PATCH', 'DELETE'}:
        return _api_error('Method not allowed', status=405, code='method_not_allowed')
    if not _can_manage_news_cms(request.user):
        return _api_error('Bu əməliyyat yalnız admin üçündür.', status=403, code='permission_denied')

    news = NewsItem.objects.select_related('category', 'created_by', 'updated_by').filter(pk=news_id).first()
    if not news:
        return _api_error('Xəbər tapılmadı.', status=404, code='not_found')

    if request.method == 'DELETE':
        news.delete()
        return _api_ok({'meta': {'version': 'v1'}, 'item': {'id': news_id, 'deleted': True}})

    payload, cover_file = _extract_news_payload(request)
    if 'title' in payload:
        title = (payload.get('title') or '').strip()
        if not title:
            return _api_error('Başlıq boş ola bilməz.', status=400, code='validation_error')
        news.title = title
    if 'summary' in payload:
        summary = (payload.get('summary') or '').strip()
        if len(summary) > 300:
            return _api_error('Qısa məzmun 300 simvoldan çox ola bilməz.', status=400, code='validation_error')
        news.summary = summary
    if 'content' in payload:
        news.content = (payload.get('content') or '').strip()
    if 'side' in payload:
        side = (payload.get('side') or '').strip().lower()
        if side not in {'left', 'right'}:
            return _api_error('side yanlışdır. left/right istifadə edin.', status=400, code='validation_error')
        news.side = side
    if 'content_type' in payload:
        content_type = (payload.get('content_type') or '').strip().lower()
        if content_type not in {NewsItem.ContentType.NEWS, NewsItem.ContentType.EVENT}:
            return _api_error('content_type yanlışdır. news/event istifadə edin.', status=400, code='validation_error')
        news.content_type = content_type
    if 'priority' in payload:
        news.priority = _parse_int(payload.get('priority'), default=0)
    if 'event_date' in payload:
        raw_event_date = payload.get('event_date')
        if raw_event_date in [None, '']:
            news.event_date = None
        else:
            event_date = _parse_optional_datetime(raw_event_date)
            if not event_date:
                return _api_error('event_date formatı yanlışdır.', status=400, code='validation_error')
            news.event_date = event_date
    if 'event_location' in payload:
        news.event_location = (payload.get('event_location') or '').strip()
    if 'event_status' in payload:
        news.event_status = (payload.get('event_status') or '').strip()
    if 'seo_title' in payload:
        news.seo_title = (payload.get('seo_title') or '').strip()
    if 'seo_description' in payload:
        news.seo_description = (payload.get('seo_description') or '').strip()
    if 'seo_keywords' in payload:
        news.seo_keywords = (payload.get('seo_keywords') or '').strip()
    if 'slug' in payload:
        raw_slug = (payload.get('slug') or '').strip()
        if raw_slug:
            slug = slugify(raw_slug) or _build_news_slug(news.title, exclude_id=news.id)
            if NewsItem.objects.exclude(pk=news.id).filter(slug=slug).exists():
                return _api_error('Bu slug artıq istifadə olunur.', status=409, code='duplicate_slug')
            news.slug = slug
        else:
            news.slug = _build_news_slug(news.title, exclude_id=news.id)
    elif 'title' in payload:
        news.slug = _build_news_slug(news.title, exclude_id=news.id)

    if 'category_id' in payload:
        raw_category_id = payload.get('category_id')
        if raw_category_id in [None, '']:
            news.category = None
        else:
            try:
                raw_category_id = int(raw_category_id)
            except (TypeError, ValueError):
                return _api_error('category_id yanlışdır.', status=400, code='validation_error')
            category = NewsCategory.objects.filter(pk=raw_category_id).first()
            if not category:
                return _api_error('Kateqoriya tapılmadı.', status=404, code='not_found')
            news.category = category

    if 'published_at' in payload:
        raw_published_at = payload.get('published_at')
        if raw_published_at in [None, '']:
            news.published_at = None
        else:
            published_at = _parse_published_at(raw_published_at)
            if not published_at:
                return _api_error('published_at formatı yanlışdır.', status=400, code='validation_error')
            news.published_at = published_at

    if 'is_published' in payload:
        news.is_published = _parse_bool(payload.get('is_published'), default=news.is_published)
        if news.is_published and not news.published_at:
            news.published_at = timezone.now()
        if not news.is_published:
            news.published_at = None

    if _parse_bool(payload.get('clear_cover'), default=False):
        if news.cover:
            news.cover.delete(save=False)
        news.cover = None

    if cover_file:
        cover_error = _validate_news_cover_file(cover_file)
        if cover_error:
            return _api_error(cover_error, status=400, code='validation_error')
        news.cover = cover_file

    news.updated_by = request.user
    news.save()
    news = NewsItem.objects.select_related('category', 'created_by', 'updated_by').get(pk=news.pk)
    return _api_ok({'meta': {'version': 'v1'}, 'item': _serialize_news_item(news, include_unpublished=True, include_content=True)})


@api_session_or_token_required
@require_GET
def product_detail(request, pk):
    if not can_api_read(request.user):
        return _api_error('Bu əməliyyat üçün icazə yoxdur.', status=403, code='permission_denied')
    product = get_object_or_404(Product, pk=pk)
    item = build_product_detail_payload(product)

    return _api_ok({
        'meta': {'version': 'v1'},
        'item': item,
    })


@api_session_or_token_required
@require_POST
def create_movement(request):
    if not can_api_write(request.user):
        return _api_error('Bu əməliyyat üçün icazə yoxdur.', status=403, code='permission_denied')
    try:
        payload = json.loads(request.body.decode('utf-8') or '{}')
    except Exception:
        payload = {}

    payload['request_id'] = (request.headers.get('X-Request-ID') or payload.get('request_id') or '').strip()
    ok, status_code, body = execute_movement_with_idempotency(
        payload=payload,
        user=request.user,
        endpoint='api.v1.movements.create',
    )
    if ok:
        return JsonResponse(body, status=status_code)
    return _api_error(body.get('message', 'Xəta'), status=status_code, code=body.get('code', 'validation_error'))


@api_session_or_token_required
def product_requests(request):
    if not can_api_read(request.user):
        return _api_error('Bu əməliyyat üçün icazə yoxdur.', status=403, code='permission_denied')

    if request.method == 'GET':
        limit, offset = parse_limit_offset(request.GET.get('limit'), request.GET.get('offset'))
        qs = ProductRequest.objects.select_related('requested_by', 'reviewed_by').prefetch_related('items').order_by('-created_at')
        if not (request.user.is_superuser or user_in_group(request.user, [ROLE_ADMIN])):
            qs = qs.filter(requested_by=request.user)
        total = qs.count()
        rows = list(qs[offset: offset + limit])
        return _api_ok({
            'meta': {'version': 'v1', 'limit': limit, 'offset': offset, 'total': total},
            'items': [_serialize_product_request(row) for row in rows],
        })

    if request.method != 'POST':
        return _api_error('Method not allowed', status=405, code='method_not_allowed')

    try:
        payload = json.loads(request.body.decode('utf-8') or '{}')
    except Exception:
        payload = {}

    raw_items = payload.get('items') or []
    note = (payload.get('note') or '').strip()
    if not isinstance(raw_items, list) or not raw_items:
        return _api_error('Ən az bir məhsul seçilməlidir.', status=400, code='validation_error')

    normalized = {}
    for row in raw_items:
        if not isinstance(row, dict):
            return _api_error('items formatı yanlışdır.', status=400, code='validation_error')
        product_id = row.get('product_id')
        quantity = row.get('quantity')
        try:
            product_id = int(product_id)
            quantity = int(quantity)
        except (TypeError, ValueError):
            return _api_error('product_id və quantity tam ədəd olmalıdır.', status=400, code='validation_error')
        if quantity <= 0:
            return _api_error('quantity 0-dan böyük olmalıdır.', status=400, code='validation_error')
        product = Product.objects.filter(pk=product_id).first()
        if not product:
            return _api_error(f'Məhsul tapılmadı: {product_id}', status=404, code='not_found')
        normalized.setdefault(product_id, {'product': product, 'quantity': 0})
        normalized[product_id]['quantity'] += quantity

    with transaction.atomic():
        request_obj = ProductRequest.objects.create(
            requested_by=request.user,
            status=ProductRequest.Status.PENDING,
            note=note,
        )
        for row in normalized.values():
            product = row['product']
            ProductRequestItem.objects.create(
                request=request_obj,
                product=product,
                product_name=product.name,
                sku=product.sku,
                quantity=row['quantity'],
            )

    request_obj = ProductRequest.objects.select_related('requested_by', 'reviewed_by').prefetch_related('items').get(
        pk=request_obj.pk
    )
    return _api_ok(
        {
            'meta': {'version': 'v1'},
            'item': _serialize_product_request(request_obj),
        },
        status=201,
    )


@api_session_or_token_required
@require_GET
def request_logs(request):
    if not can_api_read_audit(request.user):
        return _api_error('Bu əməliyyat üçün icazə yoxdur.', status=403, code='permission_denied')

    limit, offset = parse_limit_offset(request.GET.get('limit'), request.GET.get('offset'))
    try:
        qs = build_request_log_queryset(
            request_id=request.GET.get('request_id'),
            framework=request.GET.get('framework'),
            endpoint=request.GET.get('endpoint'),
            status_code=request.GET.get('status_code'),
            created_from=request.GET.get('created_from'),
            created_to=request.GET.get('created_to'),
            order=request.GET.get('order'),
        )
    except ValueError as exc:
        return _api_error(str(exc), status=400, code='validation_error')

    total = qs.count()
    rows = list(qs[offset: offset + limit])
    export_format = (request.GET.get('format') or request.GET.get('export') or '').strip().lower()
    if export_format == 'csv':
        csv_text = render_request_logs_csv(rows)
        response = HttpResponse(csv_text, content_type='text/csv; charset=utf-8')
        response['Content-Disposition'] = 'attachment; filename="api_request_logs.csv"'
        return response

    items = serialize_request_logs(rows)
    return _api_ok({
        'meta': {'version': 'v1', 'limit': limit, 'offset': offset, 'total': total},
        'items': items,
    })
