import json
import re
import hashlib
import secrets
from html import escape as html_escape
from urllib import error as urllib_error
from urllib import request as urllib_request
from datetime import timedelta
from django.utils.text import slugify

from django.conf import settings
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import Group, User
from django.contrib.auth.hashers import check_password, make_password
from django.core.cache import cache
from django.core.mail import send_mail
from django.core.validators import validate_email
from django.core.exceptions import ValidationError
from django.core.files.images import get_image_dimensions
from django.db import IntegrityError, transaction
from django.db.models import Count, Prefetch, Q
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
from .matrix_synapse import (
    ban_room_member,
    create_room,
    ensure_matrix_user,
    get_cached_session,
    join_room,
    kick_room_member,
    leave_room,
    list_room_members,
    mark_room_read,
    MatrixConfigError,
    MatrixError,
    MatrixRequestError,
    MatrixUnavailableError,
    matrix_user_id_for_user,
    is_matrix_enabled,
    list_joined_rooms,
    list_room_messages,
    open_matrix_session,
    send_room_message,
    sync_overview,
    unban_room_member,
    invite_room_member,
)
from .models import (
    Category,
    CommunityChannel,
    CommunityDirectMessage,
    CommunityMentionNotification,
    CommunityPost,
    CommunityReport,
    HomeSpotlight,
    MediaAsset,
    LoginOtpChallenge,
    ModerationActionLog,
    ModerationQueueItem,
    NewsCategory,
    NewsItem,
    Product,
    ProductRequest,
    ProductRequestItem,
    MatrixWorkspaceMembership,
    MatrixWorkspaceArchiveEntry,
    MatrixWorkspaceRoom,
    MatrixDirectConversation,
    RegistrationOtpChallenge,
    RegistrationRequest,
    StudentSubmission,
    Student,
    Team,
)
from .permissions import ROLE_ADMIN, ROLE_OPERATOR, ROLE_STUDENT, ROLE_VIEWER, can_api_read_audit, user_in_group
from .profile_matching import (
    compute_student_embedding,
    cosine_similarity,
    parse_embedding,
)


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
    return user.is_superuser or user.is_staff or user_in_group(user, [ROLE_ADMIN, ROLE_OPERATOR])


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


def _serialize_student_profile(student, *, request=None):
    current_student = _resolve_student_for_user(request.user) if request else None
    full_name = (student.full_name or '').strip()
    name_parts = full_name.split()
    first_name = name_parts[0] if name_parts else ''
    last_name = ' '.join(name_parts[1:]) if len(name_parts) > 1 else ''
    photo_url = ''
    if student.photo:
        try:
            photo_url = student.photo.url
        except Exception:
            photo_url = ''
    skills = [
        {
            'name': rel.skill.name,
            'level': rel.level,
            'notes': rel.notes or '',
        }
        for rel in student.skills.select_related('skill').all()
    ]
    manual_role = student.roles.order_by('name').first()
    role_name = manual_role.name if manual_role else ROLE_STUDENT
    team_name = student.team.name if student.team_id else ''
    return {
        'id': student.id,
        'full_name': full_name,
        'first_name': first_name,
        'last_name': last_name,
        'father_name': student.father_name or '',
        'faculty': student.faculty or '',
        'photo_url': photo_url,
        'skills': skills,
        'team': {
            'id': student.team_id,
            'name': team_name,
        },
        'team_name': team_name,
        'role_name': role_name,
        'position_title': role_name,
        'is_active': bool(student.is_active),
        'is_online': False,
        'is_me': bool(current_student and current_student.id == student.id),
    }


def _normalize_interest_tags(raw_value):
    if not raw_value:
        return []
    parts = [part.strip().lower() for part in str(raw_value).split(',')]
    dedup = []
    seen = set()
    for part in parts:
        if not part or part in seen:
            continue
        seen.add(part)
        dedup.append(part)
    return dedup


def _primary_user_for_student(student):
    if not student:
        return None
    if student.user_id:
        return student.user
    email = (student.email or '').strip().lower()
    if not email:
        return None
    return User.objects.filter(email__iexact=email).order_by('id').first()


def _can_view_student_profile(request_user, student, owner_user=None):
    if not student:
        return False
    if _is_admin_user(request_user):
        return True
    user = owner_user or _primary_user_for_student(student)
    if request_user and request_user.is_authenticated and user and user.id == request_user.id:
        return True
    visibility = (student.profile_visibility or Student.ProfileVisibility.COMMUNITY).strip().lower()
    if visibility == Student.ProfileVisibility.PRIVATE:
        return False
    return True


def _serialize_student_profile_extended(student, *, request=None, owner_user=None):
    payload = _serialize_student_profile(student, request=request)
    user = owner_user or _primary_user_for_student(student)
    payload.update(
        {
            'bio': student.bio or '',
            'location': student.location or '',
            'looking_for_role': student.looking_for_role or '',
            'availability_status': student.availability_status or Student.AvailabilityStatus.OPEN,
            'links': {
                'github': student.github_url or '',
                'linkedin': student.linkedin_url or '',
                'website': student.website_url or '',
            },
            'interest_tags': _normalize_interest_tags(student.interest_tags),
            'profile_visibility': student.profile_visibility or Student.ProfileVisibility.COMMUNITY,
            'is_verified_profile': bool(student.is_verified_profile),
            'user_id': user.id if user else None,
            'username': user.username if user else '',
        }
    )
    return payload


def _resolve_or_create_student_for_user(user):
    student = _resolve_student_for_user(user)
    if student:
        return student
    full_name = (user.get_full_name() or '').strip() or user.username
    return Student.objects.create(
        user=user,
        full_name=full_name,
        email=(user.email or '').strip().lower(),
        is_active=True,
    )


def _parse_profile_visibility(raw_value):
    value = (raw_value or '').strip().lower()
    allowed = {
        Student.ProfileVisibility.PUBLIC,
        Student.ProfileVisibility.COMMUNITY,
        Student.ProfileVisibility.PRIVATE,
    }
    if not value:
        return Student.ProfileVisibility.COMMUNITY
    if value not in allowed:
        return None
    return value


def _clamp_profile_text(value, *, max_len):
    return (value or '').strip()[:max_len]


def _profile_tokens(student):
    pieces = [
        student.full_name or '',
        student.faculty or '',
        student.bio or '',
        student.location or '',
        student.looking_for_role or '',
        student.interest_tags or '',
    ]
    for rel in student.skills.all():
        pieces.append(rel.skill.name)
    tokens = set()
    for piece in pieces:
        for raw_token in re.split(r'[^a-zA-Z0-9_+#.-]+', piece.lower()):
            token = raw_token.strip()
            if len(token) >= 3:
                tokens.add(token)
    return tokens


def _match_score_between_students(source, candidate):
    score = 0
    reasons = []

    source_skill_map = {rel.skill.name.lower(): rel for rel in source.skills.all()}
    candidate_skill_map = {rel.skill.name.lower(): rel for rel in candidate.skills.all()}
    common_skills = sorted(set(source_skill_map.keys()) & set(candidate_skill_map.keys()))
    if common_skills:
        score += min(len(common_skills) * 20, 60)
        reasons.append(f"Ortaq skill: {', '.join(common_skills[:3])}")

    if (source.faculty or '').strip() and (source.faculty or '').strip().lower() == (candidate.faculty or '').strip().lower():
        score += 10
        reasons.append('Eyni fakültə')

    source_role = (source.looking_for_role or '').strip().lower()
    candidate_role = (candidate.looking_for_role or '').strip().lower()
    if source_role and candidate_role and source_role == candidate_role:
        score += 15
        reasons.append('Eyni axtarılan rol')

    if source.availability_status and source.availability_status == candidate.availability_status:
        score += 10
        reasons.append('Uyğun availability')

    source_tags = set(_normalize_interest_tags(source.interest_tags))
    candidate_tags = set(_normalize_interest_tags(candidate.interest_tags))
    common_tags = sorted(source_tags & candidate_tags)
    if common_tags:
        score += min(len(common_tags) * 10, 20)
        reasons.append(f"Ortaq maraq: {', '.join(common_tags[:3])}")

    source_tokens = _profile_tokens(source)
    candidate_tokens = _profile_tokens(candidate)
    shared_tokens = source_tokens & candidate_tokens
    if shared_tokens:
        score += min(len(shared_tokens) * 2, 10)
        reasons.append('Profil mətnində semantik yaxınlıq')

    source_embedding = parse_embedding(getattr(source, 'profile_embedding', []))
    candidate_embedding = parse_embedding(getattr(candidate, 'profile_embedding', []))
    if not source_embedding:
        source_embedding = compute_student_embedding(source)
    if not candidate_embedding:
        candidate_embedding = compute_student_embedding(candidate)
    semantic_similarity = cosine_similarity(source_embedding, candidate_embedding)
    if semantic_similarity > 0.1:
        semantic_score = int(min(max(semantic_similarity, 0.0), 1.0) * 25)
        if semantic_score > 0:
            score += semantic_score
            reasons.append(f'Semantik uyğunluq: {semantic_similarity:.2f}')

    return score, reasons


def _can_manage_post(user, post):
    if not user or not user.is_authenticated:
        return False
    if user.is_superuser or user_in_group(user, [ROLE_ADMIN]):
        return True
    return post.author_id == user.id


_MENTION_USERNAME_RE = re.compile(r'@([A-Za-z0-9_.-]{2,64})')


def _extract_mention_usernames(content):
    tokens = _MENTION_USERNAME_RE.findall(content or '')
    seen = set()
    unique_tokens = []
    for token in tokens:
        normalized = (token or '').strip()
        if not normalized:
            continue
        key = normalized.lower()
        if key in seen:
            continue
        seen.add(key)
        unique_tokens.append(normalized)
    return unique_tokens


def _find_mention_users(usernames):
    if not usernames:
        return {}
    query = Q()
    for username in usernames:
        query |= Q(username__iexact=username)
    if not query.children:
        return {}
    rows = User.objects.filter(is_active=True).filter(query).distinct()
    return {
        (row.username or '').strip().lower(): row
        for row in rows
        if (row.username or '').strip()
    }


def _student_map_by_email_for_users(users):
    emails = {
        (user.email or '').strip().lower()
        for user in (users or [])
        if (user.email or '').strip()
    }
    if not emails:
        return {}
    rows = (
        Student.objects
        .filter(email__in=emails)
        .select_related('team')
        .prefetch_related('roles')
        .order_by('id')
    )
    student_map = {}
    for row in rows:
        key = (row.email or '').strip().lower()
        if key and key not in student_map:
            student_map[key] = row
    return student_map


def _create_mentions_for_post(post):
    usernames = _extract_mention_usernames(post.content)
    if not usernames:
        return []
    users_by_username = _find_mention_users(usernames)
    target_users = []
    for username in usernames:
        row = users_by_username.get(username.lower())
        if not row or row.id == post.author_id:
            continue
        target_users.append(row)
    if not target_users:
        return []

    student_by_email = _student_map_by_email_for_users(target_users)
    created_ids = []
    for user in target_users:
        email_key = (user.email or '').strip().lower()
        student = student_by_email.get(email_key) if email_key else None
        mention, created = CommunityMentionNotification.objects.get_or_create(
            mentioned_user=user,
            source_post=post,
            defaults={
                'mentioned_student': student,
                'source_author': post.author,
                'source_author_student': post.author_student,
                'channel': post.channel,
            },
        )
        if not created:
            continue
        created_ids.append(mention.id)
    return created_ids


def _serialize_mention_notification(item):
    author_name = ''
    if item.source_author_student:
        author_name = item.source_author_student.full_name
    elif item.source_author:
        author_name = item.source_author.get_full_name().strip() or item.source_author.username
    return {
        'id': item.id,
        'is_read': bool(item.is_read),
        'created_at': item.created_at.isoformat() if item.created_at else '',
        'read_at': item.read_at.isoformat() if item.read_at else '',
        'channel_id': item.channel_id,
        'channel_name': item.channel.name if item.channel_id else '',
        'post': {
            'id': item.source_post_id,
            'parent_id': item.source_post.parent_id if item.source_post_id else None,
            'content_preview': (item.source_post.content or '')[:180] if item.source_post_id else '',
        },
        'author': {
            'user_id': item.source_author_id,
            'name': author_name,
            'username': item.source_author.username if item.source_author_id else '',
        },
    }


def _serialize_community_team(team):
    return {
        'id': team.id,
        'name': team.name,
        'description': team.description or '',
        'startup_names': team.startup_names or '',
        'category': team.category.name if team.category_id else '',
        'color_hex': team.color_hex or '',
        'score_percent': int(team.score_percent or 0),
        'is_active': bool(team.is_active),
        'student_count': int(getattr(team, 'student_count', 0)),
    }


def _serialize_community_post(post, *, request_user=None):
    author_student = post.author_student
    author_name = ''
    author_photo_url = ''
    if author_student:
        author_name = author_student.full_name
        if author_student.photo:
            try:
                author_photo_url = author_student.photo.url
            except Exception:
                author_photo_url = ''
    if not author_name:
        author_name = post.author.get_full_name().strip() or post.author.username
    mention_rows = getattr(post, '_mention_rows', None)
    if mention_rows is None:
        mention_rows = (
            post.mention_notifications
            .select_related('mentioned_user', 'mentioned_student')
            .all()
        )
    mentions = []
    for mention in mention_rows:
        mentioned_name = ''
        if mention.mentioned_student:
            mentioned_name = mention.mentioned_student.full_name
        if not mentioned_name:
            mentioned_name = mention.mentioned_user.get_full_name().strip() or mention.mentioned_user.username
        mentions.append(
            {
                'user_id': mention.mentioned_user_id,
                'username': mention.mentioned_user.username,
                'name': mentioned_name,
            }
        )
    topic_choices = dict(CommunityPost.Topic.choices)
    return {
        'id': post.id,
        'content': post.content,
        'image_url': post.image.url if post.image else '',
        'channel_id': post.channel_id,
        'channel_name': post.channel.name if post.channel_id else '',
        'topic_key': post.topic_key,
        'topic_label': topic_choices.get(post.topic_key, post.topic_key),
        'created_at': post.created_at.isoformat(),
        'updated_at': post.updated_at.isoformat(),
        'parent_id': post.parent_id,
        'reply_count': int(getattr(post, 'reply_count', 0)),
        'mentions': mentions,
        'can_delete': _can_manage_post(request_user, post) if request_user else False,
        'author': {
            'user_id': post.author_id,
            'username': post.author.username,
            'student_id': author_student.id if author_student else None,
            'name': author_name,
            'photo_url': author_photo_url,
            'role': _resolve_primary_role(post.author),
            'is_super_admin': bool(post.author.is_superuser),
            'position_title': _resolve_manual_position(post.author, student=author_student),
        },
    }


def _parse_community_topic_key(raw_value, *, allow_all=False):
    value = (raw_value or '').strip().lower()
    if not value:
        return None
    if allow_all and value == 'all':
        return 'all'
    if value not in set(CommunityPost.Topic.values):
        raise ValueError('topic yanlışdır.')
    return value


def _community_topic_items(qs):
    counts = {
        row['topic_key']: int(row['total'])
        for row in qs.values('topic_key').annotate(total=Count('id'))
    }
    items = []
    total_count = sum(counts.values())
    items.append({'key': 'all', 'label': 'Hamısı', 'count': total_count})
    for key, label in CommunityPost.Topic.choices:
        items.append({'key': key, 'label': label, 'count': counts.get(key, 0)})
    return items


def _serialize_community_channel(channel, *, request_user=None):
    payload = {
        'id': channel.id,
        'name': channel.name,
        'slug': channel.slug,
        'description': channel.description or '',
        'is_locked': bool(channel.access_code_hash),
    }
    if request_user and _is_admin_user(request_user):
        payload['access_code_admin'] = channel.access_code_plain or ''
    return payload


def _matrix_call_base_url():
    return (getattr(settings, 'MATRIX_CALL_BASE_URL', '') or 'https://meet.jit.si').strip().rstrip('/')


def _matrix_chat_upload_max_bytes():
    return max(int(getattr(settings, 'MATRIX_CHAT_UPLOAD_MAX_BYTES', 20 * 1024 * 1024)), 1024 * 1024)


def _matrix_msgtype_for_upload(content_type, kind='file'):
    normalized_kind = (kind or '').strip().lower()
    if normalized_kind == 'voice':
        return 'm.audio'
    mime = (content_type or '').strip().lower()
    if mime.startswith('image/'):
        return 'm.image'
    if mime.startswith('video/'):
        return 'm.video'
    if mime.startswith('audio/'):
        return 'm.audio'
    return 'm.file'


def _serialize_matrix_workspace(item, *, request_user=None):
    creator_name = ''
    if item.created_by_id and item.created_by:
        creator_name = item.created_by.get_full_name().strip() or item.created_by.username
    payload = {
        'id': item.id,
        'kind': item.kind,
        'matrix_room_id': item.matrix_room_id,
        'name': item.name,
        'topic': item.topic or '',
        'is_private': bool(item.is_private),
        'is_locked': bool(item.is_private and item.access_code_hash),
        'is_active': bool(item.is_active),
        'created_at': item.created_at.isoformat() if item.created_at else '',
        'updated_at': item.updated_at.isoformat() if item.updated_at else '',
        'created_by': {
            'user_id': item.created_by_id,
            'name': creator_name,
            'username': item.created_by.username if item.created_by_id and item.created_by else '',
        } if item.created_by_id else None,
    }
    if request_user and request_user.is_authenticated:
        payload['my_role'] = _matrix_workspace_role_for_user(request_user, item) or ''
        payload['can_manage_workspace'] = bool(_can_edit_delete_workspace(request_user, item))
    return payload


def _create_matrix_workspace(*, user, name, topic='', kind=MatrixWorkspaceRoom.Kind.CHANNEL, is_private=None, access_code=''):
    workspace_name = (name or '').strip()
    if not workspace_name:
        raise ValueError('name mütləqdir.')
    if len(workspace_name) > 120:
        raise ValueError('name maksimum 120 simvol olmalıdır.')
    workspace_topic = (topic or '').strip()[:255]
    workspace_kind = (kind or MatrixWorkspaceRoom.Kind.CHANNEL).strip()
    if workspace_kind not in set(MatrixWorkspaceRoom.Kind.values):
        raise ValueError('kind yanlışdır.')
    resolved_private = bool(is_private) if is_private is not None else False
    access_code_raw = (access_code or '').strip()
    if resolved_private:
        if not access_code_raw:
            raise ValueError('Şəxsi otaq/kanal üçün şifrə mütləqdir.')
        if len(access_code_raw) < 4:
            raise ValueError('Şifrə minimum 4 simvol olmalıdır.')
    if not resolved_private:
        access_code_raw = ''
    alias_seed = slugify(workspace_name) or 'workspace'
    alias_name = f"{alias_seed}-{secrets.token_hex(3)}"
    room = create_room(
        user,
        name=workspace_name,
        topic=workspace_topic,
        is_private=resolved_private,
        room_alias_name=alias_name,
    )

    workspace = MatrixWorkspaceRoom.objects.create(
        kind=workspace_kind,
        matrix_room_id=room['room_id'],
        name=workspace_name,
        topic=workspace_topic,
        is_private=resolved_private,
        access_code_hash=make_password(access_code_raw) if access_code_raw else '',
        created_by=user,
        is_active=True,
    )
    _ensure_workspace_membership(workspace, user, role=MatrixWorkspaceMembership.Role.OWNER)
    return workspace


def _matrix_workspace_access_granted(user, workspace, *, provided_code=''):
    if not workspace:
        return False
    if _is_admin_user(user) or workspace.created_by_id == user.id:
        return True
    membership = (
        MatrixWorkspaceMembership.objects
        .filter(workspace=workspace, user=user, is_active=True)
        .only('id')
        .first()
    )
    if membership:
        return True
    if not workspace.is_private:
        return True
    if not workspace.access_code_hash:
        return False
    code = (provided_code or '').strip()
    if not code:
        return False
    try:
        return check_password(code, workspace.access_code_hash)
    except Exception:
        return False


def _matrix_workspace_membership_active(user, workspace):
    if not workspace or not user or not user.is_authenticated:
        return False
    if _is_admin_user(user) or workspace.created_by_id == user.id:
        return True
    return MatrixWorkspaceMembership.objects.filter(
        workspace=workspace,
        user=user,
        is_active=True,
    ).exists()


def _ensure_workspace_membership(workspace, user, role=MatrixWorkspaceMembership.Role.MEMBER):
    if not workspace or not user or not user.is_authenticated:
        return None
    resolved_role = role if role in set(MatrixWorkspaceMembership.Role.values) else MatrixWorkspaceMembership.Role.MEMBER
    membership, created = MatrixWorkspaceMembership.objects.get_or_create(
        workspace=workspace,
        user=user,
        defaults={'role': resolved_role, 'is_active': True},
    )
    if not created:
        fields = []
        if not membership.is_active:
            membership.is_active = True
            fields.append('is_active')
        if resolved_role == MatrixWorkspaceMembership.Role.OWNER and membership.role != MatrixWorkspaceMembership.Role.OWNER:
            membership.role = MatrixWorkspaceMembership.Role.OWNER
            fields.append('role')
        if fields:
            fields.append('updated_at')
            membership.save(update_fields=fields)
    return membership


def _invite_user_to_workspace_matrix(workspace, target_user, *, actor=None, reason=''):
    if not workspace or not target_user:
        return False
    if not is_matrix_enabled():
        return False

    actor_user = actor if actor and getattr(actor, 'is_authenticated', False) else None
    if not actor_user:
        actor_user = workspace.created_by if workspace.created_by_id else None
    if not actor_user or not getattr(actor_user, 'is_authenticated', False):
        return False

    try:
        ensure_matrix_user(target_user)
    except MatrixError:
        return False

    target_matrix_user_id = matrix_user_id_for_user(target_user)
    if not target_matrix_user_id:
        return False

    try:
        invite_room_member(
            actor_user,
            workspace.matrix_room_id,
            target_user_id=target_matrix_user_id,
            reason=(reason or '')[:255],
        )
        return True
    except MatrixError:
        return False


def _workspace_for_room_id(room_id):
    room = (room_id or '').strip()
    if not room:
        return None
    return (
        MatrixWorkspaceRoom.objects
        .filter(matrix_room_id=room, is_active=True)
        .only('id', 'created_by_id', 'matrix_room_id', 'is_private', 'access_code_hash')
        .first()
    )


def _private_workspace_access_denied(user, room_id):
    workspace = _workspace_for_room_id(room_id)
    if not workspace:
        return None
    if _matrix_workspace_membership_active(user, workspace):
        return None
    return _api_error(
        'Bu otaq üçün əvvəlcə explicit join edin.',
        status=403,
        code='workspace_access_denied',
    )


def _try_join_workspace_room_if_allowed(user, room_id):
    return False


def _matrix_workspace_role_for_user(user, workspace):
    if not user or not user.is_authenticated or not workspace:
        return ''
    if _is_admin_user(user):
        return MatrixWorkspaceMembership.Role.OWNER
    if workspace.created_by_id == user.id:
        return MatrixWorkspaceMembership.Role.OWNER
    membership = (
        MatrixWorkspaceMembership.objects
        .filter(workspace=workspace, user=user, is_active=True)
        .only('role')
        .first()
    )
    return (membership.role if membership else '') or ''


def _can_edit_delete_workspace(user, workspace):
    if not user or not user.is_authenticated or not workspace:
        return False
    if _is_admin_user(user):
        return True
    if workspace.created_by_id == user.id:
        return True
    return _matrix_workspace_role_for_user(user, workspace) == MatrixWorkspaceMembership.Role.OWNER


def _normalize_workspace_role(raw_role, *, allow_custom=False):
    role = (raw_role or '').strip().lower()
    if not role:
        return ''
    role = re.sub(r'[^a-z0-9_]+', '_', role).strip('_')
    if not role:
        return ''
    if len(role) > 20:
        role = role[:20].rstrip('_')
    allowed_roles = set(MatrixWorkspaceMembership.Role.values) | {'admin'}
    if role in allowed_roles:
        return role
    if allow_custom:
        return role
    return ''


_WORKSPACE_PERMISSION_KEYS = (
    'can_manage_workspace',
    'can_manage_roles',
    'can_review_requests',
    'can_invite_members',
    'can_moderate',
)


def _default_workspace_permissions(role):
    normalized = _normalize_workspace_role(role, allow_custom=True)
    if normalized in {MatrixWorkspaceMembership.Role.OWNER, 'admin'}:
        return {key: True for key in _WORKSPACE_PERMISSION_KEYS}
    if normalized == MatrixWorkspaceMembership.Role.MODERATOR:
        return {
            'can_manage_workspace': False,
            'can_manage_roles': False,
            'can_review_requests': True,
            'can_invite_members': True,
            'can_moderate': True,
        }
    return {key: False for key in _WORKSPACE_PERMISSION_KEYS}


def _serialize_workspace_role_policy(item):
    return {
        'id': item.id,
        'workspace_id': item.workspace_id,
        'role_key': item.role_key,
        'is_active': bool(item.is_active),
        'can_manage_workspace': bool(item.can_manage_workspace),
        'can_manage_roles': bool(item.can_manage_roles),
        'can_review_requests': bool(item.can_review_requests),
        'can_invite_members': bool(item.can_invite_members),
        'can_moderate': bool(item.can_moderate),
    }


def _workspace_permission_map_for_role(workspace, role):
    normalized = _normalize_workspace_role(role, allow_custom=True)
    return _default_workspace_permissions(normalized)


def _workspace_permissions_for_user(user, workspace):
    if _is_admin_user(user):
        return {key: True for key in _WORKSPACE_PERMISSION_KEYS}
    if not user or not user.is_authenticated or not workspace:
        return {key: False for key in _WORKSPACE_PERMISSION_KEYS}
    if workspace.created_by_id == user.id:
        return {key: True for key in _WORKSPACE_PERMISSION_KEYS}
    role = _matrix_workspace_role_for_user(user, workspace)
    return _workspace_permission_map_for_role(workspace, role)


def _normalize_workspace_permissions_payload(payload):
    raw = payload if isinstance(payload, dict) else {}
    return {key: _parse_bool(raw.get(key), default=False) for key in _WORKSPACE_PERMISSION_KEYS}


def _upsert_workspace_role_policy(workspace, role_key, permissions, updated_by):
    return None


def _can_moderate_matrix_room(user, room_id):
    if _is_admin_user(user):
        return True
    workspace = _workspace_for_room_id(room_id)
    if not workspace:
        return False
    role = _matrix_workspace_role_for_user(user, workspace)
    return role in {MatrixWorkspaceMembership.Role.OWNER, MatrixWorkspaceMembership.Role.MODERATOR}


def _resolve_matrix_target_user_id(identifier):
    raw = (identifier or '').strip()
    if not raw:
        return ''
    if raw.startswith('@') and ':' in raw:
        return raw
    user = _find_user_by_identifier(raw)
    if not user:
        return ''
    return matrix_user_id_for_user(user)


def _channel_access_granted(user, channel, *, provided_code=''):
    if not channel:
        return False
    if _is_admin_user(user):
        return True
    if not channel.access_code_hash:
        return True
    code = (provided_code or '').strip()
    if not code:
        return False
    try:
        return check_password(code, channel.access_code_hash)
    except Exception:
        return False


def _rate_limit_cache_key(scope, user_id):
    return f'api:ratelimit:{scope}:user:{user_id}'


def _is_rate_limited(*, scope, user_id, limit, ttl_seconds):
    if not user_id:
        return False
    key = _rate_limit_cache_key(scope, user_id)
    current = cache.get(key)
    if current is None:
        cache.set(key, 1, ttl_seconds)
        return False
    try:
        count = int(current)
    except (TypeError, ValueError):
        count = 0
    if count >= limit:
        return True
    cache.set(key, count + 1, ttl_seconds)
    return False


def _join_guard_cache_key(*, scope, user_id, target):
    return f'api:join_guard:{scope}:user:{user_id}:target:{target}'


def _is_join_guarded(*, scope, user_id, target, ttl_seconds):
    if not user_id:
        return False
    key = _join_guard_cache_key(scope=scope, user_id=user_id, target=target)
    created = cache.add(key, 1, max(int(ttl_seconds or 0), 1))
    return not created


def _can_review_workspace_requests(user, workspace):
    if _is_admin_user(user):
        return True
    if not workspace:
        return False
    perms = _workspace_permissions_for_user(user, workspace)
    return bool(perms.get('can_review_requests'))


def _can_invite_workspace_members(user, workspace):
    if _is_admin_user(user):
        return True
    if not workspace:
        return False
    perms = _workspace_permissions_for_user(user, workspace)
    return bool(perms.get('can_invite_members'))


def _serialize_workspace_access_request(item):
    requested_user = item.requested_by
    reviewer = item.reviewed_by
    requested_label = requested_user.get_full_name().strip() if requested_user else ''
    reviewer_label = reviewer.get_full_name().strip() if reviewer else ''
    return {
        'id': item.id,
        'workspace_id': item.workspace_id,
        'workspace_name': item.workspace.name if item.workspace_id and item.workspace else '',
        'workspace_kind': item.workspace.kind if item.workspace_id and item.workspace else '',
        'workspace_room_id': item.workspace.matrix_room_id if item.workspace_id and item.workspace else '',
        'requested_by': {
            'id': item.requested_by_id,
            'username': requested_user.username if requested_user else '',
            'display_name': requested_label or (requested_user.username if requested_user else ''),
        },
        'note': item.note or '',
        'status': item.status,
        'decision_note': item.decision_note or '',
        'reviewed_by': {
            'id': item.reviewed_by_id,
            'username': reviewer.username if reviewer else '',
            'display_name': reviewer_label or (reviewer.username if reviewer else ''),
        } if item.reviewed_by_id else None,
        'reviewed_at': item.reviewed_at.isoformat() if item.reviewed_at else '',
        'created_at': item.created_at.isoformat() if item.created_at else '',
    }


def _serialize_workspace_invite(item):
    invited_by = item.invited_by
    invited_user = item.invited_user
    by_name = invited_by.get_full_name().strip() if invited_by else ''
    user_name = invited_user.get_full_name().strip() if invited_user else ''
    return {
        'id': item.id,
        'workspace_id': item.workspace_id,
        'workspace_name': item.workspace.name if item.workspace_id and item.workspace else '',
        'workspace_kind': item.workspace.kind if item.workspace_id and item.workspace else '',
        'workspace_room_id': item.workspace.matrix_room_id if item.workspace_id and item.workspace else '',
        'status': item.status,
        'note': item.note or '',
        'decision_note': item.decision_note or '',
        'invited_by': {
            'id': item.invited_by_id,
            'username': invited_by.username if invited_by else '',
            'display_name': by_name or (invited_by.username if invited_by else ''),
        } if item.invited_by_id else None,
        'invited_user': {
            'id': item.invited_user_id,
            'username': invited_user.username if invited_user else '',
            'display_name': user_name or (invited_user.username if invited_user else ''),
        } if item.invited_user_id else None,
        'decided_at': item.decided_at.isoformat() if item.decided_at else '',
        'created_at': item.created_at.isoformat() if item.created_at else '',
    }


def _serialize_student_submission(item):
    owner_name = item.submitted_by.get_full_name().strip() or item.submitted_by.username
    moderated_by_name = ''
    if item.moderated_by:
        moderated_by_name = item.moderated_by.get_full_name().strip() or item.moderated_by.username
    return {
        'id': item.id,
        'submission_type': item.submission_type,
        'title': item.title,
        'summary': item.summary or '',
        'content': item.content or '',
        'category_name': item.category_name or '',
        'cover_url': item.cover.url if item.cover else '',
        'status': item.status,
        'moderation_note': item.moderation_note or '',
        'created_at': item.created_at.isoformat() if item.created_at else '',
        'updated_at': item.updated_at.isoformat() if item.updated_at else '',
        'moderated_at': item.moderated_at.isoformat() if item.moderated_at else '',
        'owner': {
            'user_id': item.submitted_by_id,
            'name': owner_name,
            'username': item.submitted_by.username,
        },
        'moderated_by': {
            'user_id': item.moderated_by_id,
            'name': moderated_by_name,
        } if item.moderated_by_id else None,
    }


def _serialize_community_report(item):
    reporter_name = item.reporter.get_full_name().strip() or item.reporter.username
    resolved_name = ''
    if item.resolved_by:
        resolved_name = item.resolved_by.get_full_name().strip() or item.resolved_by.username
    return {
        'id': item.id,
        'post_id': item.post_id,
        'category': item.category,
        'reason_text': item.reason_text or '',
        'status': item.status,
        'created_at': item.created_at.isoformat() if item.created_at else '',
        'resolved_at': item.resolved_at.isoformat() if item.resolved_at else '',
        'reporter': {
            'user_id': item.reporter_id,
            'name': reporter_name,
            'username': item.reporter.username,
        },
        'resolved_by': {
            'user_id': item.resolved_by_id,
            'name': resolved_name,
        } if item.resolved_by_id else None,
    }


def _serialize_moderation_queue_item(item):
    target_summary = {'id': item.target_id, 'type': item.target_type}
    if item.target_type == ModerationQueueItem.TargetType.STUDENT_SUBMISSION:
        submission = StudentSubmission.objects.select_related('submitted_by').filter(pk=item.target_id).first()
        if submission:
            target_summary = {
                'id': submission.id,
                'type': item.target_type,
                'title': submission.title,
                'status': submission.status,
                'submitted_by': submission.submitted_by.get_full_name().strip() or submission.submitted_by.username,
            }
    elif item.target_type == ModerationQueueItem.TargetType.COMMUNITY_REPORT:
        report = CommunityReport.objects.select_related('post', 'reporter').filter(pk=item.target_id).first()
        if report:
            target_summary = {
                'id': report.id,
                'type': item.target_type,
                'post_id': report.post_id,
                'category': report.category,
                'status': report.status,
                'reported_by': report.reporter.get_full_name().strip() or report.reporter.username,
            }

    assignee_name = ''
    if item.assignee:
        assignee_name = item.assignee.get_full_name().strip() or item.assignee.username
    reporter_name = ''
    if item.reported_by:
        reporter_name = item.reported_by.get_full_name().strip() or item.reported_by.username

    actions = []
    action_rows = getattr(item, '_action_rows', None)
    if action_rows is not None:
        actions = [
            {
                'id': row.id,
                'actor_id': row.actor_id,
                'actor_name': (row.actor.get_full_name().strip() or row.actor.username) if row.actor_id else '',
                'action': row.action,
                'from_status': row.from_status,
                'to_status': row.to_status,
                'reason_text': row.reason_text or '',
                'created_at': row.created_at.isoformat() if row.created_at else '',
            }
            for row in action_rows
        ]

    return {
        'id': item.id,
        'target_type': item.target_type,
        'target_id': item.target_id,
        'status': item.status,
        'priority': item.priority,
        'reason_code': item.reason_code or '',
        'reason_text': item.reason_text or '',
        'created_at': item.created_at.isoformat() if item.created_at else '',
        'updated_at': item.updated_at.isoformat() if item.updated_at else '',
        'resolved_at': item.resolved_at.isoformat() if item.resolved_at else '',
        'reported_by': {
            'user_id': item.reported_by_id,
            'name': reporter_name,
        } if item.reported_by_id else None,
        'assignee': {
            'user_id': item.assignee_id,
            'name': assignee_name,
        } if item.assignee_id else None,
        'target': target_summary,
        'actions': actions,
    }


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


def _ensure_default_channel():
    channel, _ = CommunityChannel.objects.get_or_create(
        slug='general',
        defaults={
            'name': 'general',
            'description': 'Ümumi müzakirə kanalı',
            'is_active': True,
        },
    )
    return channel


def _presence_cache_key(student_id):
    return f'community:presence:student:{student_id}'


def _presence_user_cache_key(user_id):
    return f'community:presence:user:{user_id}'


def _presence_visibility_cache_key(user_id):
    return f'community:presence:visible:user:{user_id}'


def _matrix_typing_cache_key(room_id):
    digest = hashlib.sha1((room_id or '').encode('utf-8')).hexdigest()
    return f'matrix:typing:room:{digest}'


def _matrix_typing_ttl_seconds():
    raw_value = getattr(settings, 'MATRIX_TYPING_TTL_SECONDS', 8)
    try:
        value = int(raw_value)
    except (TypeError, ValueError):
        value = 8
    return max(min(value, 30), 3)


def _matrix_typing_state(room_id):
    key = _matrix_typing_cache_key(room_id)
    payload = cache.get(key)
    if not isinstance(payload, dict):
        return {}
    now_ts = timezone.now().timestamp()
    normalized = {}
    for raw_user_id, raw_expires in payload.items():
        try:
            user_id = int(raw_user_id)
            expires_at = float(raw_expires)
        except (TypeError, ValueError):
            continue
        if user_id <= 0:
            continue
        if expires_at <= now_ts:
            continue
        normalized[str(user_id)] = expires_at
    return normalized


def _matrix_save_typing_state(room_id, state):
    key = _matrix_typing_cache_key(room_id)
    if not state:
        cache.delete(key)
        return
    ttl_seconds = max(_matrix_typing_ttl_seconds() * 4, 30)
    cache.set(key, state, ttl_seconds)


def _matrix_mark_typing(room_id, user_id, is_typing):
    if not room_id or not user_id:
        return
    state = _matrix_typing_state(room_id)
    key = str(int(user_id))
    if is_typing:
        state[key] = timezone.now().timestamp() + float(_matrix_typing_ttl_seconds())
    else:
        state.pop(key, None)
    _matrix_save_typing_state(room_id, state)


def _matrix_typing_user_ids(room_id, *, exclude_user_id=None):
    state = _matrix_typing_state(room_id)
    _matrix_save_typing_state(room_id, state)
    exclude = int(exclude_user_id or 0)
    user_ids = []
    for raw_user_id in state.keys():
        try:
            parsed = int(raw_user_id)
        except (TypeError, ValueError):
            continue
        if parsed <= 0 or parsed == exclude:
            continue
        user_ids.append(parsed)
    return user_ids


def _presence_ttl_seconds():
    raw_value = getattr(settings, 'COMMUNITY_PRESENCE_TTL_SECONDS', 75)
    try:
        value = int(raw_value)
    except (TypeError, ValueError):
        value = 75
    return max(value, 15)


def _presence_visibility_ttl_seconds():
    raw_value = getattr(settings, 'COMMUNITY_PRESENCE_VISIBILITY_TTL_SECONDS', 60 * 60 * 24 * 30)
    try:
        value = int(raw_value)
    except (TypeError, ValueError):
        value = 60 * 60 * 24 * 30
    return max(value, 60)


def _is_presence_visible_for_user(user_id):
    if not user_id:
        return True
    cached = cache.get(_presence_visibility_cache_key(user_id))
    if cached is None:
        return True
    return bool(cached)


def _set_presence_visible_for_user(user_id, is_visible):
    if not user_id:
        return
    cache.set(
        _presence_visibility_cache_key(user_id),
        bool(is_visible),
        _presence_visibility_ttl_seconds(),
    )


def _clear_presence_online_state(user_id=None, student_id=None):
    keys = []
    if user_id:
        keys.append(_presence_user_cache_key(user_id))
    if student_id:
        keys.append(_presence_cache_key(student_id))
    if keys:
        cache.delete_many(keys)


def _mark_student_online(student_id):
    if not student_id:
        return
    cache.set(_presence_cache_key(student_id), timezone.now().isoformat(), _presence_ttl_seconds())


def _mark_user_online(user_id):
    if not user_id:
        return
    cache.set(_presence_user_cache_key(user_id), timezone.now().isoformat(), _presence_ttl_seconds())


def _online_student_ids(student_ids):
    unique_ids = [student_id for student_id in set(student_ids or []) if student_id]
    if not unique_ids:
        return set()
    key_map = {student_id: _presence_cache_key(student_id) for student_id in unique_ids}
    cached_values = cache.get_many(key_map.values())
    return {
        student_id
        for student_id, cache_key in key_map.items()
        if cached_values.get(cache_key)
    }


def _online_user_ids(user_ids):
    unique_ids = [user_id for user_id in set(user_ids or []) if user_id]
    if not unique_ids:
        return set()
    key_map = {user_id: _presence_user_cache_key(user_id) for user_id in unique_ids}
    cached_values = cache.get_many(key_map.values())
    return {
        user_id
        for user_id, cache_key in key_map.items()
        if cached_values.get(cache_key)
    }


def _serialize_direct_message(message):
    def _name_and_photo(user, student):
        name = student.full_name if student else (user.get_full_name().strip() or user.username)
        photo_url = ''
        if student and student.photo:
            try:
                photo_url = student.photo.url
            except Exception:
                photo_url = ''
        return name, photo_url

    sender_name, sender_photo = _name_and_photo(message.sender, message.sender_student)
    recipient_name, recipient_photo = _name_and_photo(message.recipient, message.recipient_student)
    return {
        'id': message.id,
        'content': message.content,
        'image_url': message.image.url if message.image else '',
        'created_at': message.created_at.isoformat(),
        'sender': {
            'user_id': message.sender_id,
            'username': message.sender.username,
            'name': sender_name,
            'photo_url': sender_photo,
        },
        'recipient': {
            'user_id': message.recipient_id,
            'username': message.recipient.username,
            'name': recipient_name,
            'photo_url': recipient_photo,
        },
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


def _extract_quick_registration_payload(payload):
    username = (payload.get('username') or '').strip().lower()
    password = (payload.get('password') or '').strip()
    full_name = (payload.get('full_name') or '').strip()
    email = (payload.get('email') or '').strip().lower()
    first_name = (payload.get('first_name') or '').strip()
    last_name = (payload.get('last_name') or '').strip()
    if full_name and (not first_name and not last_name):
        parts = [part for part in full_name.split(' ') if part]
        if parts:
            first_name = parts[0]
            last_name = ' '.join(parts[1:]) if len(parts) > 1 else ''
    return {
        'username': username,
        'password': password,
        'email': email,
        'first_name': first_name,
        'last_name': last_name,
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

    if Student.objects.filter(student_card_number__iexact=student_card_number).exists():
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
        student = Student.objects.create(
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


def _voice_cache_key(room_id):
    room = (room_id or '').strip()
    room_hash = hashlib.sha1(room.encode('utf-8')).hexdigest()
    return f'matrix:voice:v1:{room_hash}'


def _voice_ttl_seconds():
    raw = getattr(settings, 'MATRIX_VOICE_SESSION_TTL_SECONDS', 60 * 60 * 4)
    try:
        value = int(raw)
    except (TypeError, ValueError):
        value = 60 * 60 * 4
    return max(value, 120)


def _room_voice_payload(room_id):
    room = (room_id or '').strip()
    if not room:
        return None
    payload = cache.get(_voice_cache_key(room))
    return payload if isinstance(payload, dict) else None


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
def quick_register_user(request):
    try:
        payload = json.loads(request.body.decode('utf-8') or '{}')
    except Exception:
        payload = {}
    data = _extract_quick_registration_payload(payload)
    username = data['username']
    password = data['password']
    email = data['email']
    first_name = data['first_name']
    last_name = data['last_name']

    if not username or not password:
        return _api_error('username və password mütləqdir.', status=400, code='validation_error')
    if len(username) < 3:
        return _api_error('username minimum 3 simvol olmalıdır.', status=400, code='validation_error')
    if len(password) < 6:
        return _api_error('password minimum 6 simvol olmalıdır.', status=400, code='validation_error')
    if User.objects.filter(username__iexact=username).exists():
        return _api_error('Bu username artıq istifadə olunur.', status=409, code='duplicate_username')
    if email:
        try:
            validate_email(email)
        except ValidationError:
            return _api_error('Email formatı yanlışdır.', status=400, code='validation_error')
        if User.objects.filter(email__iexact=email).exists():
            return _api_error('Bu email artıq istifadə olunur.', status=409, code='duplicate_email')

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

    login(request, user, backend='django.contrib.auth.backends.ModelBackend')
    return _api_ok({'meta': {'version': 'v1'}, 'item': _build_auth_user_payload(user)}, status=201)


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
def matrix_session(request):
    _mark_user_online(getattr(request.user, 'id', None))
    if not is_matrix_enabled():
        return _api_ok(
            {
                'meta': {'version': 'v1'},
                'item': {
                    'enabled': False,
                    'message': 'Matrix servisi deaktivdir.',
                    'is_admin': bool(_is_admin_user(request.user)),
                    'is_super_admin': bool(request.user.is_superuser),
                },
            }
        )

    ensure_user = _parse_bool(request.GET.get('ensure'), default=True)
    if not ensure_user:
        cached = get_cached_session(request.user)
        if cached:
            cached = {
                **cached,
                'is_admin': bool(_is_admin_user(request.user)),
                'is_super_admin': bool(request.user.is_superuser),
            }
            return _api_ok({'meta': {'version': 'v1'}, 'item': cached})
        return _api_ok(
            {
                'meta': {'version': 'v1'},
                'item': {
                    'enabled': False,
                    'message': 'Session tapılmadı. Matrix session yarat düyməsini istifadə edin.',
                    'is_admin': bool(_is_admin_user(request.user)),
                    'is_super_admin': bool(request.user.is_superuser),
                },
            }
        )
    try:
        session_payload = open_matrix_session(request.user, ensure_user=ensure_user)
    except MatrixConfigError as exc:
        return _api_error(str(exc), status=503, code='matrix_not_configured')
    except MatrixUnavailableError as exc:
        return _api_error(str(exc), status=502, code='matrix_unavailable')
    except MatrixError as exc:
        return _api_error(str(exc), status=502, code='matrix_error')

    session_payload = {
        **session_payload,
        'is_admin': bool(_is_admin_user(request.user)),
        'is_super_admin': bool(request.user.is_superuser),
    }
    return _api_ok({'meta': {'version': 'v1'}, 'item': session_payload})


@api_session_or_token_required
@require_POST
def matrix_bootstrap(request):
    if not is_matrix_enabled():
        return _api_ok(
            {
                'meta': {'version': 'v1'},
                'item': {
                    'enabled': False,
                    'message': 'Matrix servisi deaktivdir.',
                    'is_admin': bool(_is_admin_user(request.user)),
                    'is_super_admin': bool(request.user.is_superuser),
                },
            }
        )

    try:
        session_payload = open_matrix_session(request.user, ensure_user=True)
    except MatrixConfigError as exc:
        return _api_error(str(exc), status=503, code='matrix_not_configured')
    except MatrixUnavailableError as exc:
        return _api_error(str(exc), status=502, code='matrix_unavailable')
    except MatrixError as exc:
        return _api_error(str(exc), status=502, code='matrix_error')

    session_payload = {
        **session_payload,
        'is_admin': bool(_is_admin_user(request.user)),
        'is_super_admin': bool(request.user.is_superuser),
    }
    return _api_ok({'meta': {'version': 'v1'}, 'item': session_payload})


@api_session_or_token_required
@require_GET
def matrix_rooms(request):
    _mark_user_online(getattr(request.user, 'id', None))
    if not is_matrix_enabled():
        return _api_ok({'meta': {'version': 'v1'}, 'items': [], 'meta_info': {'enabled': False}})

    limit = _parse_int(request.GET.get('limit'), default=30)
    limit = max(min(limit, 100), 1)
    try:
        joined_items = list_joined_rooms(request.user, limit=limit)
    except MatrixConfigError as exc:
        return _api_error(str(exc), status=503, code='matrix_not_configured')
    except MatrixUnavailableError as exc:
        return _api_error(str(exc), status=502, code='matrix_unavailable')
    except MatrixError as exc:
        return _api_error(str(exc), status=502, code='matrix_error')

    joined_map = {row.get('id'): row for row in joined_items if row.get('id')}
    workspace_rows = list(
        MatrixWorkspaceRoom.objects
        .select_related('created_by')
        .filter(is_active=True, kind__in=[MatrixWorkspaceRoom.Kind.CHANNEL, MatrixWorkspaceRoom.Kind.ROOM])
        .order_by('-created_at')[:300]
    )
    workspace_ids = [row.id for row in workspace_rows if row and row.id]
    membership_workspace_ids = set(
        MatrixWorkspaceMembership.objects
        .filter(workspace_id__in=workspace_ids, user=request.user, is_active=True)
        .values_list('workspace_id', flat=True)
    )
    items = []
    seen = set()
    for workspace in workspace_rows:
        room_id = workspace.matrix_room_id
        joined = joined_map.get(room_id)
        has_membership = bool(_is_admin_user(request.user) or workspace.created_by_id == request.user.id or workspace.id in membership_workspace_ids)
        effective_joined = bool(joined and has_membership)
        my_role = _matrix_workspace_role_for_user(request.user, workspace)
        item = {
            'id': room_id,
            'name': workspace.name,
            'topic': workspace.topic or '',
            'preview': (
                (joined or {}).get('preview')
                if (not workspace.is_private or has_membership)
                else ''
            ) or (workspace.topic or ('Şəxsi otaq' if workspace.is_private else 'Public otaq')),
            'joined': effective_joined,
            'is_member': bool(has_membership),
            'workspace_id': workspace.id,
            'kind': workspace.kind,
            'is_private': bool(workspace.is_private),
            'is_locked': bool(workspace.is_private and workspace.access_code_hash),
            'my_role': my_role or '',
            'can_moderate': bool(_is_admin_user(request.user) or my_role in {MatrixWorkspaceMembership.Role.OWNER, MatrixWorkspaceMembership.Role.MODERATOR}),
            'can_manage_workspace': bool(_can_edit_delete_workspace(request.user, workspace)),
            'can_join_without_password': bool(not workspace.is_private or _matrix_workspace_membership_active(request.user, workspace)),
            'can_leave': bool(has_membership and effective_joined and not _can_edit_delete_workspace(request.user, workspace)),
        }
        items.append(item)
        seen.add(room_id)

    for joined in joined_items:
        room_id = joined.get('id')
        if not room_id or room_id in seen:
            continue
        joined['joined'] = True
        joined['workspace_id'] = None
        joined['kind'] = ''
        joined['is_private'] = False
        joined['is_locked'] = False
        joined['can_join_without_password'] = True
        items.append(joined)

    return _api_ok({'meta': {'version': 'v1', 'total': len(items)}, 'items': items})


@api_session_or_token_required
def matrix_workspace_access_requests(request, workspace_id):
    workspace = MatrixWorkspaceRoom.objects.filter(pk=workspace_id, is_active=True).first()
    if not workspace:
        return _api_error('Workspace tapılmadı.', status=404, code='not_found')

    if request.method == 'GET':
        status_filter = (request.GET.get('status') or MatrixWorkspaceAccessRequest.Status.PENDING).strip().lower()
        qs = (
            MatrixWorkspaceAccessRequest.objects
            .select_related('workspace')
            .select_related('requested_by', 'reviewed_by')
            .filter(workspace=workspace)
            .order_by('-created_at')
        )
        can_review = _can_review_workspace_requests(request.user, workspace)
        if not can_review:
            qs = qs.filter(requested_by=request.user)
        if status_filter in set(MatrixWorkspaceAccessRequest.Status.values):
            qs = qs.filter(status=status_filter)
        rows = list(qs[:100])
        return _api_ok(
            {
                'meta': {'version': 'v1', 'total': len(rows)},
                'can_review': bool(can_review),
                'items': [_serialize_workspace_access_request(row) for row in rows],
            }
        )

    if request.method != 'POST':
        return _api_error('Method not allowed', status=405, code='method_not_allowed')

    if _matrix_workspace_access_granted(request.user, workspace):
        return _api_error('Bu workspace üçün artıq giriş icazəniz var.', status=400, code='already_has_access')
    if MatrixWorkspaceAccessRequest.objects.filter(
        workspace=workspace,
        requested_by=request.user,
        status=MatrixWorkspaceAccessRequest.Status.PENDING,
    ).exists():
        return _api_error('Bu workspace üçün aktiv sorğu artıq mövcuddur.', status=409, code='request_exists')

    try:
        payload = json.loads(request.body.decode('utf-8') or '{}')
    except Exception:
        payload = {}
    note = (payload.get('note') or '').strip()[:300]
    req = MatrixWorkspaceAccessRequest.objects.create(
        workspace=workspace,
        requested_by=request.user,
        note=note,
        status=MatrixWorkspaceAccessRequest.Status.PENDING,
    )
    req = MatrixWorkspaceAccessRequest.objects.select_related('requested_by', 'reviewed_by').get(pk=req.pk)
    return _api_ok({'meta': {'version': 'v1'}, 'item': _serialize_workspace_access_request(req)}, status=201)


@api_session_or_token_required
@require_POST
def matrix_workspace_access_request_decision(request, workspace_id, request_id):
    workspace = MatrixWorkspaceRoom.objects.filter(pk=workspace_id, is_active=True).first()
    if not workspace:
        return _api_error('Workspace tapılmadı.', status=404, code='not_found')
    if not _can_review_workspace_requests(request.user, workspace):
        return _api_error('Sorğunu təsdiqləmək üçün icazəniz yoxdur.', status=403, code='permission_denied')
    req = (
        MatrixWorkspaceAccessRequest.objects
        .select_related('requested_by', 'reviewed_by')
        .filter(pk=request_id, workspace=workspace)
        .first()
    )
    if not req:
        return _api_error('Giriş sorğusu tapılmadı.', status=404, code='not_found')
    if req.status != MatrixWorkspaceAccessRequest.Status.PENDING:
        return _api_error('Bu sorğu artıq yekunlaşdırılıb.', status=400, code='already_decided')

    try:
        payload = json.loads(request.body.decode('utf-8') or '{}')
    except Exception:
        payload = {}
    action = (payload.get('action') or '').strip().lower()
    decision_note = (payload.get('note') or '').strip()[:300]
    if action not in {'approve', 'reject'}:
        return _api_error('action yalnız approve/reject ola bilər.', status=400, code='validation_error')

    if action == 'approve':
        req.status = MatrixWorkspaceAccessRequest.Status.APPROVED
        _ensure_workspace_membership(workspace, req.requested_by, role=MatrixWorkspaceMembership.Role.MEMBER)
        # Private workspace approval should also grant Matrix-side invite, so user can auto-join/send.
        if workspace.is_private:
            _invite_user_to_workspace_matrix(
                workspace,
                req.requested_by,
                actor=request.user,
                reason='Access request approved',
            )
    else:
        req.status = MatrixWorkspaceAccessRequest.Status.REJECTED
    req.reviewed_by = request.user
    req.decision_note = decision_note
    req.reviewed_at = timezone.now()
    req.save(update_fields=['status', 'reviewed_by', 'decision_note', 'reviewed_at', 'updated_at'])
    req = MatrixWorkspaceAccessRequest.objects.select_related('requested_by', 'reviewed_by').get(pk=req.pk)
    return _api_ok({'meta': {'version': 'v1'}, 'item': _serialize_workspace_access_request(req)})


@api_session_or_token_required
@require_GET
def matrix_my_access_requests(request):
    status_filter = (request.GET.get('status') or '').strip().lower()
    qs = (
        MatrixWorkspaceAccessRequest.objects
        .select_related('workspace', 'requested_by', 'reviewed_by')
        .filter(requested_by=request.user, workspace__is_active=True)
        .order_by('-created_at')
    )
    if status_filter in set(MatrixWorkspaceAccessRequest.Status.values):
        qs = qs.filter(status=status_filter)
    rows = list(qs[:200])
    return _api_ok(
        {
            'meta': {'version': 'v1', 'total': len(rows)},
            'items': [_serialize_workspace_access_request(row) for row in rows],
        }
    )


@api_session_or_token_required
@require_GET
def matrix_notifications(request):
    workspace_id = _parse_int(request.GET.get('workspace_id'), default=0)

    invites = list(
        MatrixWorkspaceInvite.objects
        .select_related('workspace', 'invited_by', 'invited_user')
        .filter(
            invited_user=request.user,
            status=MatrixWorkspaceInvite.Status.PENDING,
            workspace__is_active=True,
        )
        .order_by('-created_at')[:100]
    )

    my_requests = list(
        MatrixWorkspaceAccessRequest.objects
        .select_related('workspace', 'requested_by', 'reviewed_by')
        .filter(requested_by=request.user, workspace__is_active=True)
        .order_by('-created_at')[:200]
    )

    can_review = False
    review_rows = []
    if workspace_id > 0:
        workspace = MatrixWorkspaceRoom.objects.filter(pk=workspace_id, is_active=True).first()
        if workspace and _can_review_workspace_requests(request.user, workspace):
            can_review = True
            review_rows = list(
                MatrixWorkspaceAccessRequest.objects
                .select_related('workspace', 'requested_by', 'reviewed_by')
                .filter(workspace=workspace, status=MatrixWorkspaceAccessRequest.Status.PENDING)
                .order_by('-created_at')[:100]
            )

    return _api_ok(
        {
            'meta': {'version': 'v1'},
            'item': {
                'workspace_id': workspace_id if workspace_id > 0 else None,
                'can_review': bool(can_review),
                'invites': [_serialize_workspace_invite(row) for row in invites],
                'my_access_requests': [_serialize_workspace_access_request(row) for row in my_requests],
                'review_access_requests': [_serialize_workspace_access_request(row) for row in review_rows],
            },
        }
    )


@api_session_or_token_required
@require_POST
def matrix_workspace_topic_update(request, workspace_id):
    workspace = MatrixWorkspaceRoom.objects.filter(pk=workspace_id, is_active=True).first()
    if not workspace:
        return _api_error('Workspace tapılmadı.', status=404, code='not_found')
    if not _can_edit_delete_workspace(request.user, workspace):
        return _api_error('Bu workspace-i redaktə etmək üçün icazəniz yoxdur.', status=403, code='permission_denied')
    try:
        payload = json.loads(request.body.decode('utf-8') or '{}')
    except Exception:
        payload = {}
    topic = (payload.get('topic') or '').strip()[:255]
    workspace.topic = topic
    workspace.save(update_fields=['topic', 'updated_at'])
    workspace = MatrixWorkspaceRoom.objects.select_related('created_by').get(pk=workspace.pk)
    return _api_ok({'meta': {'version': 'v1'}, 'item': _serialize_matrix_workspace(workspace, request_user=request.user)})


@api_session_or_token_required
@require_POST
def matrix_workspace_update(request, workspace_id):
    workspace = MatrixWorkspaceRoom.objects.select_related('created_by').filter(pk=workspace_id, is_active=True).first()
    if not workspace:
        return _api_error('Workspace tapılmadı.', status=404, code='not_found')
    if not _can_edit_delete_workspace(request.user, workspace):
        return _api_error('Bu workspace-i redaktə etmək üçün icazəniz yoxdur.', status=403, code='permission_denied')
    try:
        payload = json.loads(request.body.decode('utf-8') or '{}')
    except Exception:
        payload = {}
    name = payload.get('name')
    topic = payload.get('topic')
    is_private_value = payload.get('is_private') if 'is_private' in payload else None
    access_code_value = payload.get('access_code') if 'access_code' in payload else None
    updated_fields = []

    if name is not None:
        name = (name or '').strip()
        if not name:
            return _api_error('name boş ola bilməz.', status=400, code='validation_error')
        if len(name) > 120:
            return _api_error('name maksimum 120 simvol olmalıdır.', status=400, code='validation_error')
        workspace.name = name
        updated_fields.append('name')

    if topic is not None:
        workspace.topic = (topic or '').strip()[:255]
        updated_fields.append('topic')

    if is_private_value is not None:
        next_private = _parse_bool(is_private_value, default=workspace.is_private)
        workspace.is_private = bool(next_private)
        updated_fields.append('is_private')
        if not workspace.is_private:
            workspace.access_code_hash = ''
            updated_fields.append('access_code_hash')

    if access_code_value is not None:
        next_code = (access_code_value or '').strip()
        if workspace.is_private:
            if next_code:
                if len(next_code) < 4:
                    return _api_error('Şifrə minimum 4 simvol olmalıdır.', status=400, code='validation_error')
                workspace.access_code_hash = make_password(next_code)
                updated_fields.append('access_code_hash')
            else:
                workspace.access_code_hash = ''
                updated_fields.append('access_code_hash')
        else:
            workspace.access_code_hash = ''
            updated_fields.append('access_code_hash')

    if not updated_fields:
        return _api_error('Yenilənəcək sahə göndərilməyib.', status=400, code='validation_error')

    workspace.save(update_fields=list(dict.fromkeys(updated_fields + ['updated_at'])))
    workspace = MatrixWorkspaceRoom.objects.select_related('created_by').get(pk=workspace.pk)
    return _api_ok({'meta': {'version': 'v1'}, 'item': _serialize_matrix_workspace(workspace, request_user=request.user)})


@api_session_or_token_required
@require_POST
def matrix_workspace_invite_create(request, workspace_id):
    workspace = MatrixWorkspaceRoom.objects.filter(pk=workspace_id, is_active=True).first()
    if not workspace:
        return _api_error('Workspace tapılmadı.', status=404, code='not_found')
    if not _can_invite_workspace_members(request.user, workspace):
        return _api_error('Dəvət göndərmək üçün icazəniz yoxdur.', status=403, code='permission_denied')
    try:
        payload = json.loads(request.body.decode('utf-8') or '{}')
    except Exception:
        payload = {}
    target_user_id = payload.get('user_id')
    target_username = (payload.get('username') or '').strip()
    note = (payload.get('note') or '').strip()[:300]
    target_user = None
    if target_user_id not in [None, '']:
        try:
            target_user = User.objects.filter(pk=int(target_user_id)).first()
        except (TypeError, ValueError):
            target_user = None
    if not target_user and target_username:
        target_user = _find_user_by_identifier(target_username)
    if not target_user:
        return _api_error('Hədəf istifadəçi tapılmadı.', status=404, code='not_found')
    if target_user.id == request.user.id:
        return _api_error('Özünüzə dəvət göndərə bilməzsiniz.', status=400, code='validation_error')
    if _matrix_workspace_access_granted(target_user, workspace):
        return _api_error('Bu istifadəçinin artıq bu workspace üçün girişi var.', status=400, code='already_has_access')
    if MatrixWorkspaceInvite.objects.filter(
        workspace=workspace,
        invited_user=target_user,
        status=MatrixWorkspaceInvite.Status.PENDING,
    ).exists():
        return _api_error('Bu istifadəçi üçün aktiv dəvət artıq mövcuddur.', status=409, code='invite_exists')
    invite = MatrixWorkspaceInvite.objects.create(
        workspace=workspace,
        invited_user=target_user,
        invited_by=request.user,
        note=note,
        status=MatrixWorkspaceInvite.Status.PENDING,
    )
    if workspace.is_private:
        _invite_user_to_workspace_matrix(
            workspace,
            target_user,
            actor=request.user,
            reason='Workspace invite created',
        )
    invite = MatrixWorkspaceInvite.objects.select_related('workspace', 'invited_by', 'invited_user').get(pk=invite.pk)
    return _api_ok({'meta': {'version': 'v1'}, 'item': _serialize_workspace_invite(invite)}, status=201)


@api_session_or_token_required
@require_GET
def matrix_my_invites(request):
    rows = list(
        MatrixWorkspaceInvite.objects
        .select_related('workspace', 'invited_by', 'invited_user')
        .filter(invited_user=request.user, status=MatrixWorkspaceInvite.Status.PENDING, workspace__is_active=True)
        .order_by('-created_at')[:100]
    )
    return _api_ok({'meta': {'version': 'v1', 'total': len(rows)}, 'items': [_serialize_workspace_invite(row) for row in rows]})


@api_session_or_token_required
@require_POST
def matrix_invite_decision(request, invite_id):
    invite = (
        MatrixWorkspaceInvite.objects
        .select_related('workspace', 'invited_by', 'invited_user')
        .filter(pk=invite_id, invited_user=request.user)
        .first()
    )
    if not invite:
        return _api_error('Dəvət tapılmadı.', status=404, code='not_found')
    if invite.status != MatrixWorkspaceInvite.Status.PENDING:
        return _api_error('Bu dəvət artıq yekunlaşdırılıb.', status=400, code='already_decided')
    if not invite.workspace or not invite.workspace.is_active:
        return _api_error('Workspace artıq aktiv deyil.', status=400, code='workspace_inactive')
    try:
        payload = json.loads(request.body.decode('utf-8') or '{}')
    except Exception:
        payload = {}
    action = (payload.get('action') or '').strip().lower()
    decision_note = (payload.get('note') or '').strip()[:300]
    if action not in {'accept', 'reject'}:
        return _api_error('action yalnız accept/reject ola bilər.', status=400, code='validation_error')
    if action == 'accept':
        try:
            join_room(request.user, room_id_or_alias=invite.workspace.matrix_room_id)
        except MatrixConfigError as exc:
            return _api_error(str(exc), status=503, code='matrix_not_configured')
        except MatrixUnavailableError as exc:
            return _api_error(str(exc), status=502, code='matrix_unavailable')
        except MatrixError as exc:
            return _api_error(str(exc), status=502, code='matrix_error')
        _ensure_workspace_membership(invite.workspace, request.user, role=MatrixWorkspaceMembership.Role.MEMBER)
        invite.status = MatrixWorkspaceInvite.Status.ACCEPTED
    else:
        invite.status = MatrixWorkspaceInvite.Status.REJECTED
    invite.decision_note = decision_note
    invite.decided_at = timezone.now()
    invite.save(update_fields=['status', 'decision_note', 'decided_at', 'updated_at'])
    invite = MatrixWorkspaceInvite.objects.select_related('workspace', 'invited_by', 'invited_user').get(pk=invite.pk)
    return _api_ok({'meta': {'version': 'v1'}, 'item': _serialize_workspace_invite(invite)})


@api_session_or_token_required
@require_GET
def matrix_sync(request):
    _mark_user_online(getattr(request.user, 'id', None))
    if not is_matrix_enabled():
        return _api_ok({'meta': {'version': 'v1'}, 'item': {'enabled': False, 'next_batch': '', 'rooms': []}})

    since = (request.GET.get('since') or '').strip()
    try:
        item = sync_overview(request.user, since=since)
    except MatrixConfigError as exc:
        return _api_error(str(exc), status=503, code='matrix_not_configured')
    except MatrixUnavailableError as exc:
        return _api_error(str(exc), status=502, code='matrix_unavailable')
    except MatrixError as exc:
        return _api_error(str(exc), status=502, code='matrix_error')
    return _api_ok({'meta': {'version': 'v1'}, 'item': item})


@api_session_or_token_required
@require_GET
def matrix_users(request):
    if not is_matrix_enabled():
        return _api_ok({'meta': {'version': 'v1'}, 'items': [], 'meta_info': {'enabled': False}})
    _mark_user_online(request.user.id)
    q = (request.GET.get('q') or '').strip()
    limit = max(min(_parse_int(request.GET.get('limit'), default=80), 200), 1)
    users_qs = User.objects.filter(is_active=True).order_by('username')
    if q:
        users_qs = users_qs.filter(
            Q(username__icontains=q)
            | Q(first_name__icontains=q)
            | Q(last_name__icontains=q)
            | Q(email__icontains=q)
        )
    users = list(users_qs[:limit])
    emails = [(u.email or '').strip().lower() for u in users if (u.email or '').strip()]
    student_by_email = {
        (row.email or '').strip().lower(): row
        for row in Student.objects.filter(email__in=emails, is_active=True).select_related('team')
    }
    online_ids = _online_user_ids([u.id for u in users])
    items = []
    for user in users:
        email_key = (user.email or '').strip().lower()
        student = student_by_email.get(email_key) if email_key else None
        photo_url = ''
        if student and student.photo:
            try:
                photo_url = student.photo.url
            except Exception:
                photo_url = ''
        display_name = ''
        if student and (student.full_name or '').strip():
            display_name = student.full_name.strip()
        if not display_name:
            display_name = user.get_full_name().strip() or user.username
        items.append(
            {
                'user_id': user.id,
                'username': user.username,
                'display_name': display_name,
                'email': user.email or '',
                'photo_url': photo_url,
                'is_online': bool(user.id in online_ids),
                'is_me': bool(user.id == request.user.id),
                'is_admin_account': bool(user.is_staff or user.is_superuser),
                'is_super_admin': bool(user.is_superuser),
                'platform_role_label': 'Polymath on tech' if user.is_superuser else ('Admin' if user.is_staff else ''),
                'matrix_user_id': matrix_user_id_for_user(user),
                'team_name': student.team.name if student and student.team_id else '',
            }
        )
    return _api_ok({'meta': {'version': 'v1', 'total': len(items)}, 'items': items})


def _dm_pair_for_users(user_a, user_b):
    if user_a.id <= user_b.id:
        return user_a, user_b
    return user_b, user_a


@csrf_exempt
@api_session_or_token_required
@require_POST
def matrix_dm_start(request):
    if not is_matrix_enabled():
        return _api_error('Matrix servisi deaktivdir.', status=503, code='matrix_not_configured')
    try:
        payload = json.loads(request.body.decode('utf-8') or '{}')
    except Exception:
        payload = {}

    target_user_id = payload.get('target_user_id')
    target_username = (payload.get('target_username') or '').strip()
    target_user = None
    if target_user_id not in [None, '']:
        try:
            parsed_user_id = int(target_user_id)
        except (TypeError, ValueError):
            return _api_error('target_user_id yanlışdır.', status=400, code='validation_error')
        target_user = User.objects.filter(pk=parsed_user_id, is_active=True).first()
    elif target_username:
        target_user = User.objects.filter(username__iexact=target_username, is_active=True).first()
    else:
        return _api_error('target_user_id və ya target_username mütləqdir.', status=400, code='validation_error')

    if not target_user:
        return _api_error('İstifadəçi tapılmadı.', status=404, code='not_found')
    if target_user.id == request.user.id:
        return _api_error('Özünüzlə DM başlada bilməzsiniz.', status=400, code='validation_error')

    user_low, user_high = _dm_pair_for_users(request.user, target_user)
    existing = MatrixDirectConversation.objects.filter(user_low=user_low, user_high=user_high).first()
    if existing:
        return _api_ok(
            {
                'meta': {'version': 'v1', 'created': False},
                'item': {
                    'conversation_id': existing.id,
                    'room_id': existing.matrix_room_id,
                    'target_user_id': target_user.id,
                    'target_username': target_user.username,
                },
            }
        )

    room_name = f"DM {user_low.username}-{user_high.username}"
    try:
        ensure_matrix_user(target_user)
        created_room = create_room(request.user, name=room_name, topic='Direct message', is_private=True)
        room_id = (created_room.get('room_id') or '').strip()
        if not room_id:
            return _api_error('Matrix DM otağı yaradıla bilmədi.', status=502, code='matrix_error')
        invite_room_member(
            request.user,
            room_id,
            target_user_id=matrix_user_id_for_user(target_user),
            reason='Direct message',
        )
        try:
            conversation = MatrixDirectConversation.objects.create(
                user_low=user_low,
                user_high=user_high,
                matrix_room_id=room_id,
                created_by=request.user,
            )
        except IntegrityError:
            conversation = MatrixDirectConversation.objects.get(user_low=user_low, user_high=user_high)
    except MatrixConfigError as exc:
        return _api_error(str(exc), status=503, code='matrix_not_configured')
    except MatrixUnavailableError as exc:
        return _api_error(str(exc), status=502, code='matrix_unavailable')
    except MatrixError as exc:
        return _api_error(str(exc), status=502, code='matrix_error')

    return _api_ok(
        {
            'meta': {'version': 'v1', 'created': True},
            'item': {
                'conversation_id': conversation.id,
                'room_id': conversation.matrix_room_id,
                'target_user_id': target_user.id,
                'target_username': target_user.username,
            },
        },
        status=201,
    )


@api_session_or_token_required
@require_GET
def matrix_presence(request):
    if not is_matrix_enabled():
        return _api_ok({'meta': {'version': 'v1'}, 'items': [], 'self_online': False})
    _mark_user_online(request.user.id)
    raw_ids = (request.GET.get('user_ids') or '').strip()
    user_ids = []
    if raw_ids:
        for chunk in raw_ids.split(','):
            token = (chunk or '').strip()
            if not token:
                continue
            try:
                parsed = int(token)
            except (TypeError, ValueError):
                continue
            if parsed > 0:
                user_ids.append(parsed)
    if request.user.id not in user_ids:
        user_ids.append(request.user.id)
    # Qoşulmuş istifadəçi siyahısı böyük ola bilər, presence endpoint yüngül saxlanılır.
    user_ids = list(dict.fromkeys(user_ids))[:400]
    online_ids = _online_user_ids(user_ids)
    items = [
        {
            'user_id': uid,
            'is_online': bool(uid in online_ids),
        }
        for uid in user_ids
    ]
    return _api_ok({'meta': {'version': 'v1', 'total': len(items)}, 'items': items, 'self_online': bool(request.user.id in online_ids)})


@api_session_or_token_required
@require_POST
def matrix_room_create(request):
    if not is_matrix_enabled():
        return _api_error('Matrix servisi deaktivdir.', status=503, code='matrix_not_configured')
    try:
        payload = json.loads(request.body.decode('utf-8') or '{}')
    except Exception:
        payload = {}
    name = (payload.get('name') or '').strip()
    topic = (payload.get('topic') or '').strip()
    is_private = _parse_bool(payload.get('is_private'), default=False) if 'is_private' in payload else False
    access_code = (payload.get('access_code') or '').strip()
    if not name:
        return _api_error('name mütləqdir.', status=400, code='validation_error')
    try:
        workspace = _create_matrix_workspace(
            user=request.user,
            name=name,
            topic=topic,
            kind=MatrixWorkspaceRoom.Kind.ROOM,
            is_private=is_private,
            access_code=access_code,
        )
        item = _serialize_matrix_workspace(workspace, request_user=request.user)
        item['room_id'] = workspace.matrix_room_id
    except MatrixConfigError as exc:
        return _api_error(str(exc), status=503, code='matrix_not_configured')
    except MatrixUnavailableError as exc:
        return _api_error(str(exc), status=502, code='matrix_unavailable')
    except MatrixError as exc:
        return _api_error(str(exc), status=502, code='matrix_error')
    except ValueError as exc:
        return _api_error(str(exc), status=400, code='validation_error')
    except PermissionError as exc:
        return _api_error(str(exc), status=403, code='permission_denied')
    return _api_ok({'meta': {'version': 'v1'}, 'item': item}, status=201)


@api_session_or_token_required
@require_POST
def matrix_room_join(request):
    if not is_matrix_enabled():
        return _api_error('Matrix servisi deaktivdir.', status=503, code='matrix_not_configured')
    try:
        payload = json.loads(request.body.decode('utf-8') or '{}')
    except Exception:
        payload = {}
    room_id_or_alias = (payload.get('room_id_or_alias') or payload.get('room_id') or '').strip()
    access_code = (payload.get('access_code') or '').strip()
    if not room_id_or_alias:
        return _api_error('room_id_or_alias mütləqdir.', status=400, code='validation_error')
    join_guard_seconds = int(getattr(settings, 'MATRIX_JOIN_GUARD_SECONDS', 5))
    if _is_join_guarded(
        scope='matrix_room_join',
        user_id=request.user.id,
        target=room_id_or_alias,
        ttl_seconds=join_guard_seconds,
    ):
        return _api_error(
            'Qoşulma sorğusu emal olunur. Zəhmət olmasa bir neçə saniyə gözləyin.',
            status=429,
            code='matrix_join_throttled',
        )
    workspace = MatrixWorkspaceRoom.objects.filter(matrix_room_id=room_id_or_alias, is_active=True).first()
    if workspace and not _matrix_workspace_access_granted(request.user, workspace, provided_code=access_code):
        return _api_error('Bu otağa daxil olmaq üçün şifrə tələb olunur.', status=403, code='password_required')
    try:
        item = join_room(request.user, room_id_or_alias=room_id_or_alias)
    except MatrixConfigError as exc:
        return _api_error(str(exc), status=503, code='matrix_not_configured')
    except MatrixUnavailableError as exc:
        return _api_error(str(exc), status=502, code='matrix_unavailable')
    except MatrixRequestError as exc:
        if exc.status == 429:
            return _api_error('Matrix qoşulma limiti dolub. Bir neçə saniyə sonra yenidən cəhd edin.', status=429, code='matrix_rate_limited')
        if exc.status == 403:
            return _api_error('Bu otağa qoşulmaq üçün Matrix tərəfində icazə yoxdur.', status=403, code='matrix_forbidden')
        if exc.status == 404:
            return _api_error('Otaq Matrix serverində tapılmadı.', status=404, code='matrix_room_not_found')
        return _api_error(str(exc), status=502, code='matrix_error')
    except MatrixError as exc:
        return _api_error(str(exc), status=502, code='matrix_error')
    if workspace:
        _ensure_workspace_membership(workspace, request.user, role=MatrixWorkspaceMembership.Role.MEMBER)
    return _api_ok({'meta': {'version': 'v1'}, 'item': item}, status=201)


@api_session_or_token_required
@require_POST
def matrix_room_read(request, room_id):
    if not is_matrix_enabled():
        return _api_error('Matrix servisi deaktivdir.', status=503, code='matrix_not_configured')
    try:
        payload = json.loads(request.body.decode('utf-8') or '{}')
    except Exception:
        payload = {}
    event_id = (payload.get('event_id') or '').strip()
    if not event_id:
        return _api_error('event_id mütləqdir.', status=400, code='validation_error')
    denied = _private_workspace_access_denied(request.user, room_id)
    if denied is not None:
        return denied
    try:
        item = mark_room_read(request.user, room_id, event_id=event_id)
    except MatrixConfigError as exc:
        return _api_error(str(exc), status=503, code='matrix_not_configured')
    except MatrixUnavailableError as exc:
        return _api_error(str(exc), status=502, code='matrix_unavailable')
    except MatrixError as exc:
        return _api_error(str(exc), status=502, code='matrix_error')
    return _api_ok({'meta': {'version': 'v1'}, 'item': item})


@api_session_or_token_required
def matrix_room_messages(request, room_id):
    if not is_matrix_enabled():
        if request.method == 'GET':
            return _api_ok({'meta': {'version': 'v1'}, 'items': [], 'meta_info': {'enabled': False}})
        return _api_error('Matrix servisi deaktivdir.', status=503, code='matrix_not_configured')

    room_id = (room_id or '').strip()
    if not room_id:
        return _api_error('room_id mütləqdir.', status=400, code='validation_error')
    denied = _private_workspace_access_denied(request.user, room_id)
    if denied is not None:
        return denied

    if request.method == 'GET':
        limit = _parse_int(request.GET.get('limit'), default=40)
        limit = max(min(limit, 200), 1)
        try:
            items = list_room_messages(request.user, room_id, limit=limit)
        except MatrixConfigError as exc:
            return _api_error(str(exc), status=503, code='matrix_not_configured')
        except MatrixUnavailableError as exc:
            return _api_error(str(exc), status=502, code='matrix_unavailable')
        except MatrixError as exc:
            return _api_error(str(exc), status=502, code='matrix_error')
        return _api_ok({'meta': {'version': 'v1', 'total': len(items)}, 'items': items})

    if request.method != 'POST':
        return _api_error('Method not allowed', status=405, code='method_not_allowed')

    try:
        payload = json.loads(request.body.decode('utf-8') or '{}')
    except Exception:
        payload = {}
    text = (payload.get('text') or '').strip()
    if not text:
        return _api_error('text mütləqdir.', status=400, code='validation_error')

    try:
        item = send_room_message(request.user, room_id, text=text)
    except MatrixConfigError as exc:
        return _api_error(str(exc), status=503, code='matrix_not_configured')
    except MatrixUnavailableError as exc:
        return _api_error(str(exc), status=502, code='matrix_unavailable')
    except MatrixError as exc:
        return _api_error(str(exc), status=502, code='matrix_error')
    return _api_ok({'meta': {'version': 'v1'}, 'item': item}, status=201)


@api_session_or_token_required
def matrix_room_typing(request, room_id):
    if not is_matrix_enabled():
        if request.method == 'GET':
            return _api_ok({'meta': {'version': 'v1'}, 'items': [], 'meta_info': {'enabled': False}})
        return _api_error('Matrix servisi deaktivdir.', status=503, code='matrix_not_configured')

    room_id = (room_id or '').strip()
    if not room_id:
        return _api_error('room_id mütləqdir.', status=400, code='validation_error')
    denied = _private_workspace_access_denied(request.user, room_id)
    if denied is not None:
        return denied

    if request.method == 'GET':
        user_ids = _matrix_typing_user_ids(room_id, exclude_user_id=request.user.id)
        if not user_ids:
            return _api_ok({'meta': {'version': 'v1', 'total': 0}, 'items': []})
        users = list(User.objects.filter(id__in=user_ids, is_active=True).order_by('username'))
        items = []
        for user in users:
            full_name = (user.get_full_name() or '').strip()
            items.append(
                {
                    'user_id': user.id,
                    'username': user.username,
                    'display_name': full_name or user.username,
                }
            )
        return _api_ok({'meta': {'version': 'v1', 'total': len(items)}, 'items': items})

    if request.method != 'POST':
        return _api_error('Method not allowed', status=405, code='method_not_allowed')

    try:
        payload = json.loads(request.body.decode('utf-8') or '{}')
    except Exception:
        payload = {}
    is_typing = _parse_bool(payload.get('is_typing'), default=True)
    _matrix_mark_typing(room_id, request.user.id, is_typing)
    return _api_ok(
        {
            'meta': {'version': 'v1'},
            'item': {
                'room_id': room_id,
                'is_typing': bool(is_typing),
            },
        }
    )


@api_session_or_token_required
@require_POST
def matrix_room_files(request, room_id):
    if not is_matrix_enabled():
        return _api_error('Matrix servisi deaktivdir.', status=503, code='matrix_not_configured')

    room_id = (room_id or '').strip()
    if not room_id:
        return _api_error('room_id mütləqdir.', status=400, code='validation_error')
    denied = _private_workspace_access_denied(request.user, room_id)
    if denied is not None:
        return denied

    upload = request.FILES.get('file')
    if not upload:
        return _api_error('file mütləqdir.', status=400, code='validation_error')

    max_bytes = _matrix_chat_upload_max_bytes()
    if upload.size and int(upload.size) > max_bytes:
        return _api_error(
            f'Fayl ölçüsü maksimum {max_bytes // (1024 * 1024)}MB ola bilər.',
            status=400,
            code='validation_error',
        )

    raw_name = (upload.name or 'file').strip()
    file_name = raw_name[:128] or 'file'
    content_type = (upload.content_type or '').strip() or 'application/octet-stream'
    kind = (request.POST.get('kind') or '').strip().lower()
    msgtype = _matrix_msgtype_for_upload(content_type, kind=kind)

    try:
        file_bytes = upload.read()
    except Exception:
        return _api_error('Fayl oxuna bilmədi.', status=400, code='validation_error')
    if not file_bytes:
        return _api_error('Fayl boş ola bilməz.', status=400, code='validation_error')

    try:
        item = send_room_file_message(
            request.user,
            room_id,
            file_name=file_name,
            content_type=content_type,
            file_bytes=file_bytes,
            msgtype=msgtype,
        )
    except MatrixConfigError as exc:
        return _api_error(str(exc), status=503, code='matrix_not_configured')
    except MatrixUnavailableError as exc:
        return _api_error(str(exc), status=502, code='matrix_unavailable')
    except MatrixError as exc:
        if _try_join_workspace_room_if_allowed(request.user, room_id):
            try:
                item = send_room_file_message(
                    request.user,
                    room_id,
                    file_name=file_name,
                    content_type=content_type,
                    file_bytes=file_bytes,
                    msgtype=msgtype,
                )
            except MatrixError as retry_exc:
                return _api_error(str(retry_exc), status=502, code='matrix_error')
        else:
            return _api_error(str(exc), status=502, code='matrix_error')
    return _api_ok({'meta': {'version': 'v1'}, 'item': item}, status=201)


@api_session_or_token_required
def matrix_room_voice(request, room_id):
    room_id = (room_id or '').strip()
    if not room_id:
        return _api_error('room_id mütləqdir.', status=400, code='validation_error')
    denied = _private_workspace_access_denied(request.user, room_id)
    if denied is not None:
        return denied

    if request.method == 'GET':
        payload = _room_voice_payload(room_id)
        if not payload:
            return _api_ok({'meta': {'version': 'v1'}, 'item': {'active': False, 'room_id': room_id}})
        return _api_ok({'meta': {'version': 'v1'}, 'item': payload})

    if not is_matrix_enabled():
        return _api_error('Matrix servisi deaktivdir.', status=503, code='matrix_not_configured')

    if request.method == 'POST':
        voice_payload = _room_voice_payload(room_id)
        if voice_payload and voice_payload.get('active'):
            return _api_ok({'meta': {'version': 'v1'}, 'item': voice_payload})

        alias_seed = slugify(room_id)[:48] or 'room'
        token = secrets.token_hex(4)
        join_url = f"{_matrix_call_base_url()}/voice-{alias_seed}-{token}"
        voice_payload = {
            'active': True,
            'room_id': room_id,
            'join_url': join_url,
            'started_by_user_id': request.user.id,
            'started_by': request.user.get_full_name().strip() or request.user.username,
            'started_at': timezone.now().isoformat(),
        }
        cache.set(_voice_cache_key(room_id), voice_payload, _voice_ttl_seconds())
        try:
            send_room_message(request.user, room_id, text=f"Voice chat aktivdir: {join_url}")
        except MatrixError:
            pass
        return _api_ok({'meta': {'version': 'v1'}, 'item': voice_payload}, status=201)

    return _api_error('Method not allowed', status=405, code='method_not_allowed')


@api_session_or_token_required
@require_POST
def matrix_room_voice_stop(request, room_id):
    room_id = (room_id or '').strip()
    if not room_id:
        return _api_error('room_id mütləqdir.', status=400, code='validation_error')
    denied = _private_workspace_access_denied(request.user, room_id)
    if denied is not None:
        return denied
    payload = _room_voice_payload(room_id)
    if not payload:
        return _api_ok({'meta': {'version': 'v1'}, 'item': {'active': False, 'room_id': room_id, 'stopped': False}})
    starter_id = payload.get('started_by_user_id')
    if not (_is_admin_user(request.user) or starter_id == request.user.id):
        return _api_error('Voice chat-i dayandırmaq üçün icazə yoxdur.', status=403, code='permission_denied')
    cache.delete(_voice_cache_key(room_id))
    try:
        if is_matrix_enabled():
            send_room_message(request.user, room_id, text='Voice chat dayandırıldı.')
    except MatrixError:
        pass
    return _api_ok({'meta': {'version': 'v1'}, 'item': {'active': False, 'room_id': room_id, 'stopped': True}})


@api_session_or_token_required
@require_POST
def matrix_room_voice_join(request, room_id):
    room_id = (room_id or '').strip()
    if not room_id:
        return _api_error('room_id mütləqdir.', status=400, code='validation_error')
    denied = _private_workspace_access_denied(request.user, room_id)
    if denied is not None:
        return denied
    payload = _room_voice_payload(room_id)
    if not payload or not payload.get('active'):
        return _api_error('Aktiv voice chat tapılmadı.', status=404, code='voice_not_found')
    return _api_ok({'meta': {'version': 'v1'}, 'item': payload})


@api_session_or_token_required
@require_GET
def matrix_room_members(request, room_id):
    if not is_matrix_enabled():
        return _api_ok({'meta': {'version': 'v1'}, 'items': [], 'meta_info': {'enabled': False}})
    room = (room_id or '').strip()
    if not room:
        return _api_error('room_id mütləqdir.', status=400, code='validation_error')
    denied = _private_workspace_access_denied(request.user, room)
    if denied is not None:
        return denied
    membership = (request.GET.get('membership') or 'join').strip().lower()
    limit = max(min(_parse_int(request.GET.get('limit'), default=300), 1000), 1)
    try:
        items = list_room_members(request.user, room, membership=membership, limit=limit)
    except MatrixConfigError as exc:
        return _api_error(str(exc), status=503, code='matrix_not_configured')
    except MatrixUnavailableError as exc:
        return _api_error(str(exc), status=502, code='matrix_unavailable')
    except MatrixError as exc:
        return _api_error(str(exc), status=502, code='matrix_error')
    raw_matrix_ids = [
        (row.get('user_id') or '').strip()
        for row in items
        if (row.get('user_id') or '').strip()
    ]
    parsed_user_ids = []
    for matrix_id in raw_matrix_ids:
        match = re.match(r'^@u(\d+)_', matrix_id)
        if not match:
            continue
        try:
            parsed_user_ids.append(int(match.group(1)))
        except (TypeError, ValueError):
            continue
    users_by_id = {
        row.id: row
        for row in User.objects.filter(id__in=list(set(parsed_user_ids)), is_active=True)
    }
    online_ids = _online_user_ids(list(users_by_id.keys()))
    email_keys = [(u.email or '').strip().lower() for u in users_by_id.values() if (u.email or '').strip()]
    student_by_email = {
        (row.email or '').strip().lower(): row
        for row in Student.objects.filter(email__in=email_keys, is_active=True)
    }
    service_user_id = (getattr(settings, 'MATRIX_SERVICE_USER_ID', '') or '').strip()
    normalized = []
    for item in items:
        user_id = (item.get('user_id') or '').strip()
        if user_id and service_user_id and user_id == service_user_id and not _is_admin_user(request.user):
            continue
        parsed_user_id = None
        match = re.match(r'^@u(\d+)_', user_id) if user_id else None
        if match:
            try:
                parsed_user_id = int(match.group(1))
            except (TypeError, ValueError):
                parsed_user_id = None
        resolved_user = users_by_id.get(parsed_user_id) if parsed_user_id else None
        resolved_student = None
        if resolved_user and (resolved_user.email or '').strip():
            resolved_student = student_by_email.get((resolved_user.email or '').strip().lower())
        display_name = (item.get('display_name') or '').strip() or normalize_user_id(user_id)
        if resolved_student and (resolved_student.full_name or '').strip():
            display_name = resolved_student.full_name.strip()
        elif resolved_user:
            display_name = resolved_user.get_full_name().strip() or resolved_user.username
        username = resolved_user.username if resolved_user else normalize_user_id(user_id)
        normalized.append(
            {
                **item,
                'display_name': display_name,
                'username': username,
                'user_pk': resolved_user.id if resolved_user else None,
                'is_online': bool(resolved_user and resolved_user.id in online_ids),
                'is_admin_account': bool(resolved_user and (resolved_user.is_staff or resolved_user.is_superuser)),
                'platform_role_label': 'Polymath on tech' if (resolved_user and resolved_user.is_superuser) else ('Admin' if (resolved_user and resolved_user.is_staff) else ''),
                'is_self': bool(user_id and user_id == matrix_user_id_for_user(request.user)),
            }
        )
    return _api_ok({'meta': {'version': 'v1', 'total': len(normalized)}, 'items': normalized})


def normalize_user_id(user_id):
    raw = (user_id or '').strip()
    if not raw:
        return ''
    if not raw.startswith('@'):
        return raw
    core = raw[1:].split(':', 1)[0]
    return core.replace('_', ' ')


def _serialize_workspace_membership(item):
    display_name = ''
    username = ''
    if item.user_id and item.user:
        username = item.user.username
        display_name = item.user.get_full_name().strip() or username
    return {
        'id': item.id,
        'workspace_id': item.workspace_id,
        'user_id': item.user_id,
        'username': username,
        'display_name': display_name,
        'role': item.role,
        'is_active': bool(item.is_active),
        'created_at': item.created_at.isoformat() if item.created_at else '',
        'updated_at': item.updated_at.isoformat() if item.updated_at else '',
    }


def _can_manage_workspace_roles(user, workspace):
    if _is_admin_user(user):
        return True
    perms = _workspace_permissions_for_user(user, workspace)
    return bool(perms.get('can_manage_roles'))


def _serialize_workspace_archive_entry(item):
    deleted_by_name = ''
    deleted_by_username = ''
    if item.deleted_by_id and item.deleted_by:
        deleted_by_username = item.deleted_by.username
        deleted_by_name = item.deleted_by.get_full_name().strip() or deleted_by_username
    return {
        'id': item.id,
        'workspace_id': item.workspace_id,
        'matrix_room_id': item.matrix_room_id,
        'kind': item.kind,
        'name': item.name,
        'topic': item.topic or '',
        'is_private': bool(item.is_private),
        'reason': item.reason or '',
        'deleted_at': item.deleted_at.isoformat() if item.deleted_at else '',
        'deleted_by': {
            'user_id': item.deleted_by_id,
            'username': deleted_by_username,
            'display_name': deleted_by_name,
        } if item.deleted_by_id else None,
    }


@api_session_or_token_required
@require_POST
def matrix_room_kick(request, room_id):
    if not is_matrix_enabled():
        return _api_error('Matrix servisi deaktivdir.', status=503, code='matrix_not_configured')
    room = (room_id or '').strip()
    if not room:
        return _api_error('room_id mütləqdir.', status=400, code='validation_error')
    if not _can_moderate_matrix_room(request.user, room):
        return _api_error('Bu otaqda moderasiya icazəniz yoxdur.', status=403, code='permission_denied')
    try:
        payload = json.loads(request.body.decode('utf-8') or '{}')
    except Exception:
        payload = {}
    target_id = _resolve_matrix_target_user_id(payload.get('target_user_id') or payload.get('target_user') or payload.get('username'))
    reason = (payload.get('reason') or '').strip()
    if not target_id:
        return _api_error('target_user_id (və ya username) mütləqdir.', status=400, code='validation_error')
    if target_id == matrix_user_id_for_user(request.user):
        return _api_error('Özünüzü kick edə bilməzsiniz.', status=400, code='validation_error')
    try:
        item = kick_room_member(request.user, room, target_user_id=target_id, reason=reason)
    except MatrixConfigError as exc:
        return _api_error(str(exc), status=503, code='matrix_not_configured')
    except MatrixUnavailableError as exc:
        return _api_error(str(exc), status=502, code='matrix_unavailable')
    except MatrixError as exc:
        return _api_error(str(exc), status=502, code='matrix_error')
    return _api_ok({'meta': {'version': 'v1'}, 'item': item}, status=201)


@api_session_or_token_required
@require_POST
def matrix_room_ban(request, room_id):
    if not is_matrix_enabled():
        return _api_error('Matrix servisi deaktivdir.', status=503, code='matrix_not_configured')
    room = (room_id or '').strip()
    if not room:
        return _api_error('room_id mütləqdir.', status=400, code='validation_error')
    if not _can_moderate_matrix_room(request.user, room):
        return _api_error('Bu otaqda moderasiya icazəniz yoxdur.', status=403, code='permission_denied')
    try:
        payload = json.loads(request.body.decode('utf-8') or '{}')
    except Exception:
        payload = {}
    target_id = _resolve_matrix_target_user_id(payload.get('target_user_id') or payload.get('target_user') or payload.get('username'))
    reason = (payload.get('reason') or '').strip()
    if not target_id:
        return _api_error('target_user_id (və ya username) mütləqdir.', status=400, code='validation_error')
    if target_id == matrix_user_id_for_user(request.user):
        return _api_error('Özünüzü ban edə bilməzsiniz.', status=400, code='validation_error')
    try:
        item = ban_room_member(request.user, room, target_user_id=target_id, reason=reason)
    except MatrixConfigError as exc:
        return _api_error(str(exc), status=503, code='matrix_not_configured')
    except MatrixUnavailableError as exc:
        return _api_error(str(exc), status=502, code='matrix_unavailable')
    except MatrixError as exc:
        return _api_error(str(exc), status=502, code='matrix_error')
    return _api_ok({'meta': {'version': 'v1'}, 'item': item}, status=201)


@api_session_or_token_required
@require_POST
def matrix_room_unban(request, room_id):
    if not is_matrix_enabled():
        return _api_error('Matrix servisi deaktivdir.', status=503, code='matrix_not_configured')
    room = (room_id or '').strip()
    if not room:
        return _api_error('room_id mütləqdir.', status=400, code='validation_error')
    if not _can_moderate_matrix_room(request.user, room):
        return _api_error('Bu otaqda moderasiya icazəniz yoxdur.', status=403, code='permission_denied')
    try:
        payload = json.loads(request.body.decode('utf-8') or '{}')
    except Exception:
        payload = {}
    target_id = _resolve_matrix_target_user_id(payload.get('target_user_id') or payload.get('target_user') or payload.get('username'))
    reason = (payload.get('reason') or '').strip()
    if not target_id:
        return _api_error('target_user_id (və ya username) mütləqdir.', status=400, code='validation_error')
    try:
        item = unban_room_member(request.user, room, target_user_id=target_id, reason=reason)
    except MatrixConfigError as exc:
        return _api_error(str(exc), status=503, code='matrix_not_configured')
    except MatrixUnavailableError as exc:
        return _api_error(str(exc), status=502, code='matrix_unavailable')
    except MatrixError as exc:
        return _api_error(str(exc), status=502, code='matrix_error')
    return _api_ok({'meta': {'version': 'v1'}, 'item': item}, status=201)


@api_session_or_token_required
@require_GET
def matrix_workspace_memberships(request, workspace_id):
    workspace = MatrixWorkspaceRoom.objects.filter(pk=workspace_id, is_active=True).first()
    if not workspace:
        return _api_error('Workspace tapılmadı.', status=404, code='not_found')
    my_role = _matrix_workspace_role_for_user(request.user, workspace)
    if not (_is_admin_user(request.user) or my_role):
        return _api_error('Bu workspace üçün icazəniz yoxdur.', status=403, code='permission_denied')
    rows = list(
        MatrixWorkspaceMembership.objects
        .select_related('user')
        .filter(workspace=workspace, is_active=True)
        .order_by('-created_at')[:300]
    )
    if workspace.created_by_id and not any(row.user_id == workspace.created_by_id for row in rows):
        owner_user = User.objects.filter(pk=workspace.created_by_id).first()
        if owner_user:
            rows.insert(
                0,
                MatrixWorkspaceMembership(
                    id=0,
                    workspace_id=workspace.id,
                    user=owner_user,
                    user_id=owner_user.id,
                    role=MatrixWorkspaceMembership.Role.OWNER,
                    is_active=True,
                ),
            )
    my_permissions = _workspace_permissions_for_user(request.user, workspace)
    return _api_ok(
        {
            'meta': {'version': 'v1', 'total': len(rows)},
            'my_role': my_role or '',
            'can_manage_roles': bool(_can_manage_workspace_roles(request.user, workspace)),
            'my_permissions': my_permissions,
            'builtin_roles': list(MatrixWorkspaceMembership.Role.values),
            'role_policies': [],
            'items': [_serialize_workspace_membership(row) for row in rows],
        }
    )


@api_session_or_token_required
@require_POST
def matrix_workspace_membership_upsert(request, workspace_id):
    workspace = MatrixWorkspaceRoom.objects.filter(pk=workspace_id, is_active=True).first()
    if not workspace:
        return _api_error('Workspace tapılmadı.', status=404, code='not_found')
    if not _can_manage_workspace_roles(request.user, workspace):
        return _api_error('Role idarəetməsi üçün icazəniz yoxdur.', status=403, code='permission_denied')
    try:
        payload = json.loads(request.body.decode('utf-8') or '{}')
    except Exception:
        payload = {}
    target_user_id = payload.get('user_id')
    target_username = (payload.get('username') or '').strip()
    role_raw = payload.get('role')
    allow_custom_roles = bool(_is_admin_user(request.user))
    role = _normalize_workspace_role(role_raw, allow_custom=allow_custom_roles)
    is_active = _parse_bool(payload.get('is_active'), default=True)
    if not role:
        return _api_error('role yanlışdır.', status=400, code='validation_error')
    target_user = None
    if target_user_id not in [None, '']:
        try:
            target_user = User.objects.filter(pk=int(target_user_id)).first()
        except (TypeError, ValueError):
            target_user = None
    if not target_user and target_username:
        target_user = _find_user_by_identifier(target_username)
    if not target_user:
        return _api_error('Hədəf istifadəçi tapılmadı.', status=404, code='not_found')
    if workspace.created_by_id == target_user.id and role != MatrixWorkspaceMembership.Role.OWNER:
        return _api_error('Workspace yaradıcısının owner rolu dəyişdirilə bilməz.', status=400, code='validation_error')
    membership, _ = MatrixWorkspaceMembership.objects.get_or_create(
        workspace=workspace,
        user=target_user,
        defaults={'role': role, 'is_active': is_active},
    )
    membership.role = role
    membership.is_active = is_active
    membership.save(update_fields=['role', 'is_active', 'updated_at'])
    permissions_payload = payload.get('permissions')
    policy = None
    if isinstance(permissions_payload, dict):
        policy = _upsert_workspace_role_policy(workspace, role, permissions_payload, request.user)
    membership = MatrixWorkspaceMembership.objects.select_related('user').get(pk=membership.pk)
    body = {'meta': {'version': 'v1'}, 'item': _serialize_workspace_membership(membership)}
    if policy:
        body['role_policy'] = _serialize_workspace_role_policy(policy)
    return _api_ok(body, status=201)


@api_session_or_token_required
def matrix_workspaces(request):
    if not is_matrix_enabled():
        if request.method == 'GET':
            return _api_ok({'meta': {'version': 'v1'}, 'items': [], 'meta_info': {'enabled': False}})
        return _api_error('Matrix servisi deaktivdir.', status=503, code='matrix_not_configured')

    if request.method == 'GET':
        kind = (request.GET.get('kind') or '').strip().lower()
        qs = MatrixWorkspaceRoom.objects.select_related('created_by').filter(is_active=True)
        if kind:
            if kind not in set(MatrixWorkspaceRoom.Kind.values):
                return _api_error('kind yanlışdır.', status=400, code='validation_error')
            qs = qs.filter(kind=kind)
        rows = list(qs.order_by('-created_at')[:100])
        return _api_ok({'meta': {'version': 'v1', 'total': len(rows)}, 'items': [_serialize_matrix_workspace(row, request_user=request.user) for row in rows]})

    if request.method != 'POST':
        return _api_error('Method not allowed', status=405, code='method_not_allowed')

    try:
        payload = json.loads(request.body.decode('utf-8') or '{}')
    except Exception:
        payload = {}
    name = (payload.get('name') or '').strip()
    topic = (payload.get('topic') or '').strip()
    kind = (payload.get('kind') or MatrixWorkspaceRoom.Kind.CHANNEL).strip()
    is_private = _parse_bool(payload.get('is_private'), default=False) if 'is_private' in payload else None
    access_code = (payload.get('access_code') or '').strip()
    if kind not in {MatrixWorkspaceRoom.Kind.CHANNEL, MatrixWorkspaceRoom.Kind.ROOM}:
        return _api_error('kind yalnız room və ya channel ola bilər.', status=400, code='validation_error')

    try:
        workspace = _create_matrix_workspace(
            user=request.user,
            name=name,
            topic=topic,
            kind=kind,
            is_private=is_private,
            access_code=access_code,
        )
    except ValueError as exc:
        return _api_error(str(exc), status=400, code='validation_error')
    except PermissionError as exc:
        return _api_error(str(exc), status=403, code='permission_denied')
    except MatrixConfigError as exc:
        return _api_error(str(exc), status=503, code='matrix_not_configured')
    except MatrixUnavailableError as exc:
        return _api_error(str(exc), status=502, code='matrix_unavailable')
    except MatrixError as exc:
        return _api_error(str(exc), status=502, code='matrix_error')

    workspace = MatrixWorkspaceRoom.objects.select_related('created_by').get(pk=workspace.pk)
    return _api_ok({'meta': {'version': 'v1'}, 'item': _serialize_matrix_workspace(workspace, request_user=request.user)}, status=201)


@api_session_or_token_required
@require_GET
def matrix_mentor_calls(request):
    if not is_matrix_enabled():
        return _api_ok({'meta': {'version': 'v1'}, 'items': [], 'meta_info': {'enabled': False}})
    only_mine = _parse_bool(request.GET.get('mine'), default=False)
    qs = (
        MatrixWorkspaceRoom.objects
        .select_related('created_by')
        .filter(kind=MatrixWorkspaceRoom.Kind.MENTOR_CALL, is_active=True)
        .order_by('-created_at')
    )
    if only_mine:
        qs = qs.filter(created_by=request.user)
    rows = list(qs[:100])
    return _api_ok({'meta': {'version': 'v1', 'total': len(rows)}, 'items': [_serialize_matrix_workspace(row, request_user=request.user) for row in rows]})


@api_session_or_token_required
@require_POST
def matrix_mentor_call_create(request):
    if not is_matrix_enabled():
        return _api_error('Matrix servisi deaktivdir.', status=503, code='matrix_not_configured')
    try:
        payload = json.loads(request.body.decode('utf-8') or '{}')
    except Exception:
        payload = {}
    name = (payload.get('name') or payload.get('title') or '').strip()
    topic = (payload.get('topic') or 'Mentorlarla video zəng otağı').strip()
    access_code = (payload.get('access_code') or '').strip()
    try:
        workspace = _create_matrix_workspace(
            user=request.user,
            name=name,
            topic=topic,
            kind=MatrixWorkspaceRoom.Kind.MENTOR_CALL,
            is_private=True,
            access_code=access_code,
        )
    except ValueError as exc:
        return _api_error(str(exc), status=400, code='validation_error')
    except PermissionError as exc:
        return _api_error(str(exc), status=403, code='permission_denied')
    except MatrixConfigError as exc:
        return _api_error(str(exc), status=503, code='matrix_not_configured')
    except MatrixUnavailableError as exc:
        return _api_error(str(exc), status=502, code='matrix_unavailable')
    except MatrixError as exc:
        return _api_error(str(exc), status=502, code='matrix_error')

    workspace = MatrixWorkspaceRoom.objects.select_related('created_by').get(pk=workspace.pk)
    return _api_ok({'meta': {'version': 'v1'}, 'item': _serialize_matrix_workspace(workspace, request_user=request.user)}, status=201)


@api_session_or_token_required
@require_POST
def matrix_workspace_join(request, workspace_id):
    if not is_matrix_enabled():
        return _api_error('Matrix servisi deaktivdir.', status=503, code='matrix_not_configured')
    workspace = MatrixWorkspaceRoom.objects.filter(pk=workspace_id, is_active=True).first()
    if not workspace:
        return _api_error('Workspace tapılmadı.', status=404, code='not_found')
    try:
        payload = json.loads(request.body.decode('utf-8') or '{}')
    except Exception:
        payload = {}
    access_code = (payload.get('access_code') or '').strip()
    if not _matrix_workspace_access_granted(request.user, workspace, provided_code=access_code):
        return _api_error('Şifrə yanlışdır. Düzgün shared code daxil edin.', status=403, code='password_required')

    if workspace.is_private:
        _invite_user_to_workspace_matrix(
            workspace,
            request.user,
            actor=workspace.created_by,
            reason='Workspace join access code verified',
        )

    item = None
    last_request_error = None
    max_attempts = 2 if workspace.is_private else 1
    for attempt in range(max_attempts):
        if attempt > 0 and workspace.is_private:
            _invite_user_to_workspace_matrix(
                workspace,
                request.user,
                actor=workspace.created_by,
                reason='Workspace join retry after forbidden',
            )
        try:
            item = join_room(request.user, room_id_or_alias=workspace.matrix_room_id)
            last_request_error = None
            break
        except MatrixRequestError as exc:
            last_request_error = exc
            if workspace.is_private and exc.status == 403 and attempt < max_attempts - 1:
                continue
            break
        except MatrixConfigError as exc:
            return _api_error(str(exc), status=503, code='matrix_not_configured')
        except MatrixUnavailableError as exc:
            return _api_error(str(exc), status=502, code='matrix_unavailable')
        except MatrixError as exc:
            return _api_error(str(exc), status=502, code='matrix_error')

    if item is None and last_request_error is not None:
        exc = last_request_error
        if exc.status == 429:
            return _api_error(
                'Matrix qoşulma limiti dolub. Bir neçə saniyə sonra yenidən cəhd edin.',
                status=429,
                code='matrix_rate_limited',
            )
        if exc.status == 404:
            return _api_error('Workspace Matrix serverində tapılmadı.', status=404, code='matrix_room_not_found')
        if exc.status == 403:
            if workspace.is_private:
                return _api_error(
                    'Şifrə doğrudur, amma otağa qoşulma icazəsi alınmadı. Yenidən cəhd edin və ya adminə bildirin.',
                    status=403,
                    code='matrix_forbidden',
                )
            return _api_error('Bu workspace üçün Matrix qoşulma icazəsi yoxdur.', status=403, code='matrix_forbidden')
        return _api_error(str(exc), status=502, code='matrix_error')

    _ensure_workspace_membership(workspace, request.user, role=MatrixWorkspaceMembership.Role.MEMBER)
    return _api_ok({'meta': {'version': 'v1'}, 'item': {'workspace_id': workspace.id, **item}})


@api_session_or_token_required
@require_POST
def matrix_workspace_close(request, workspace_id):
    workspace = MatrixWorkspaceRoom.objects.select_related('created_by').filter(pk=workspace_id, is_active=True).first()
    if not workspace:
        return _api_error('Workspace tapılmadı.', status=404, code='not_found')
    if not _can_edit_delete_workspace(request.user, workspace):
        return _api_error('Bu workspace-i bağlamaq üçün icazə yoxdur.', status=403, code='permission_denied')
    try:
        payload = json.loads(request.body.decode('utf-8') or '{}')
    except Exception:
        payload = {}
    reason = (payload.get('reason') or '').strip()[:300]
    MatrixWorkspaceArchiveEntry.objects.create(
        workspace=workspace,
        matrix_room_id=workspace.matrix_room_id,
        kind=workspace.kind,
        name=workspace.name,
        topic=workspace.topic or '',
        is_private=workspace.is_private,
        deleted_by=request.user,
        reason=reason,
    )
    workspace.is_active = False
    workspace.save(update_fields=['is_active', 'updated_at'])
    return _api_ok({'meta': {'version': 'v1'}, 'item': {'id': workspace.id, 'closed': True, 'reason': reason}})


@api_session_or_token_required
@require_POST
def matrix_workspace_leave(request, workspace_id):
    if not is_matrix_enabled():
        return _api_error('Matrix servisi deaktivdir.', status=503, code='matrix_not_configured')
    workspace = MatrixWorkspaceRoom.objects.filter(pk=workspace_id, is_active=True).first()
    if not workspace:
        return _api_error('Workspace tapılmadı.', status=404, code='not_found')
    if _can_edit_delete_workspace(request.user, workspace):
        return _api_error('Yaradıcı/admin bu workspace üçün ayrılmaq əvəzinə silə bilər.', status=400, code='validation_error')
    membership = (
        MatrixWorkspaceMembership.objects
        .filter(workspace=workspace, user=request.user, is_active=True)
        .first()
    )
    if not membership:
        return _api_error('Bu workspace üçün aktiv üzvlük tapılmadı.', status=404, code='not_found')
    try:
        item = leave_room(request.user, room_id=workspace.matrix_room_id)
    except MatrixConfigError as exc:
        return _api_error(str(exc), status=503, code='matrix_not_configured')
    except MatrixUnavailableError as exc:
        return _api_error(str(exc), status=502, code='matrix_unavailable')
    except MatrixError as exc:
        return _api_error(str(exc), status=502, code='matrix_error')
    membership.is_active = False
    membership.save(update_fields=['is_active', 'updated_at'])
    return _api_ok({'meta': {'version': 'v1'}, 'item': {'workspace_id': workspace.id, **item}})


@api_session_or_token_required
@require_GET
def matrix_workspace_archived(request):
    if not _is_admin_user(request.user):
        return _api_error('Arxiv siyahısını görmək üçün admin icazəsi tələb olunur.', status=403, code='permission_denied')
    rows = list(
        MatrixWorkspaceArchiveEntry.objects
        .select_related('workspace', 'deleted_by')
        .order_by('-deleted_at')[:300]
    )
    return _api_ok({'meta': {'version': 'v1', 'total': len(rows)}, 'items': [_serialize_workspace_archive_entry(row) for row in rows]})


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

    if request.user.is_authenticated:
        _mark_user_online(request.user.id)
        current_student = _resolve_student_for_user(request.user)
        if current_student:
            _mark_student_online(current_student.id)

    try:
        spotlight = HomeSpotlight.objects.filter(is_active=True).order_by('-updated_at', '-id').first()
    except (OperationalError, ProgrammingError):
        spotlight = None
    limit, _ = parse_limit_offset(request.GET.get('limit'), 0, default_limit=20, max_limit=60)

    student_rows = list(
        Student.objects
        .filter(is_active=True)
        .select_related('team')
        .order_by('full_name')[:limit]
    )
    student_emails = [(row.email or '').strip().lower() for row in student_rows if (row.email or '').strip()]
    users_by_email = {
        (user.email or '').strip().lower(): user
        for user in User.objects.filter(email__in=student_emails).prefetch_related('groups')
    }
    mapped_user_ids = [user.id for user in users_by_email.values() if user and user.id]
    student_online_ids = _online_student_ids([row.id for row in student_rows])
    user_online_ids = _online_user_ids(mapped_user_ids)

    members = []
    seen_user_ids = set()
    for student in student_rows:
        email_key = (student.email or '').strip().lower()
        user = users_by_email.get(email_key) if email_key else None
        if user and user.id:
            seen_user_ids.add(user.id)
        is_online = bool(student.id in student_online_ids or (user and user.id in user_online_ids))
        members.append(
            {
                'id': f'student-{student.id}',
                'member_type': 'student',
                'user_id': user.id if user else None,
                'username': user.username if user else '',
                'student_id': student.id,
                'full_name': student.full_name,
                'role': _resolve_primary_role(user) if user else ROLE_STUDENT,
                'is_super_admin': bool(user and user.is_superuser),
                'position_title': _resolve_manual_position(user, student=student) if user else '',
                'is_online': is_online,
                'status_label': 'online' if is_online else 'offline',
                'photo_url': student.photo.url if student.photo else '',
            }
        )

    admin_users = list(
        User.objects
        .filter(is_active=True)
        .filter(Q(is_superuser=True) | Q(is_staff=True) | Q(groups__name=ROLE_ADMIN))
        .distinct()
        .prefetch_related('groups')
        .order_by('username')
    )
    admin_online_ids = _online_user_ids([user.id for user in admin_users])
    for user in admin_users:
        if user.id in seen_user_ids:
            continue
        full_name = user.get_full_name().strip() or user.username
        is_online = user.id in admin_online_ids
        members.append(
            {
                'id': f'admin-{user.id}',
                'member_type': 'admin',
                'user_id': user.id,
                'username': user.username,
                'student_id': None,
                'full_name': full_name,
                'role': _resolve_primary_role(user),
                'is_super_admin': bool(user.is_superuser),
                'position_title': _resolve_manual_position(user),
                'is_online': is_online,
                'status_label': 'online' if is_online else 'offline',
                'photo_url': '',
            }
        )

    members.sort(key=lambda row: (not row.get('is_online', False), row.get('role', ''), row.get('full_name', '')))
    online_total = sum(1 for row in members if row.get('is_online'))

    return _api_ok(
        {
            'meta': {'version': 'v1', 'total_members': len(members), 'online_members': online_total},
            'item': _serialize_home_spotlight(spotlight),
            'members': members,
        }
    )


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


@csrf_exempt
@api_session_or_token_required
def community_profile_me(request):
    if not can_api_read(request.user):
        return _api_error('Bu əməliyyat üçün icazə yoxdur.', status=403, code='permission_denied')
    student = _resolve_or_create_student_for_user(request.user)

    if request.method == 'GET':
        return _api_ok({'meta': {'version': 'v1'}, 'item': _serialize_student_profile_extended(student, request=request, owner_user=request.user)})

    if request.method != 'PATCH':
        return _api_error('Method not allowed', status=405, code='method_not_allowed')

    try:
        payload = json.loads(request.body.decode('utf-8') or '{}')
    except Exception:
        payload = {}

    if 'full_name' in payload:
        full_name = _clamp_profile_text(payload.get('full_name'), max_len=160)
        if not full_name:
            return _api_error('full_name boş ola bilməz.', status=400, code='validation_error')
        student.full_name = full_name
    if 'father_name' in payload:
        student.father_name = _clamp_profile_text(payload.get('father_name'), max_len=160)
    if 'phone' in payload:
        student.phone = _clamp_profile_text(payload.get('phone'), max_len=40)
    if 'faculty' in payload:
        student.faculty = _clamp_profile_text(payload.get('faculty'), max_len=160)
    if 'bio' in payload:
        student.bio = _clamp_profile_text(payload.get('bio'), max_len=2000)
    if 'location' in payload:
        student.location = _clamp_profile_text(payload.get('location'), max_len=120)
    if 'looking_for_role' in payload:
        student.looking_for_role = _clamp_profile_text(payload.get('looking_for_role'), max_len=120)
    if 'availability_status' in payload:
        value = (payload.get('availability_status') or '').strip().lower()
        allowed = {choice for choice, _ in Student.AvailabilityStatus.choices}
        if value and value not in allowed:
            return _api_error('availability_status yanlışdır.', status=400, code='validation_error')
        if value:
            student.availability_status = value
    if 'github_url' in payload:
        student.github_url = _clamp_profile_text(payload.get('github_url'), max_len=200)
    if 'linkedin_url' in payload:
        student.linkedin_url = _clamp_profile_text(payload.get('linkedin_url'), max_len=200)
    if 'website_url' in payload:
        student.website_url = _clamp_profile_text(payload.get('website_url'), max_len=200)
    if 'interest_tags' in payload:
        normalized_tags = _normalize_interest_tags(payload.get('interest_tags'))
        student.interest_tags = ','.join(normalized_tags)[:255]
    if 'profile_visibility' in payload:
        visibility = _parse_profile_visibility(payload.get('profile_visibility'))
        if visibility is None:
            return _api_error('profile_visibility yanlışdır.', status=400, code='validation_error')
        student.profile_visibility = visibility

    student.profile_embedding = compute_student_embedding(student)
    student.profile_embedding_updated_at = timezone.now()
    student.save()
    return _api_ok({'meta': {'version': 'v1'}, 'item': _serialize_student_profile_extended(student, request=request, owner_user=request.user)})


@api_session_or_token_required
@require_GET
def community_profiles(request):
    if not can_api_read(request.user):
        return _api_error('Bu əməliyyat üçün icazə yoxdur.', status=403, code='permission_denied')
    _mark_user_online(request.user.id)
    current_student = _resolve_student_for_user(request.user)
    if current_student:
        _mark_student_online(current_student.id)

    q = (request.GET.get('q') or '').strip()
    skill_q = (request.GET.get('skill') or '').strip()
    role_q = (request.GET.get('looking_for_role') or '').strip()
    availability_q = (request.GET.get('availability_status') or '').strip().lower()
    limit, offset = parse_limit_offset(request.GET.get('limit'), request.GET.get('offset'))
    qs = (
        Student.objects
        .filter(is_active=True)
        .select_related('team', 'user')
        .prefetch_related('skills__skill', 'roles')
        .order_by('full_name')
    )
    if q:
        qs = qs.filter(
            Q(full_name__icontains=q)
            | Q(faculty__icontains=q)
            | Q(bio__icontains=q)
            | Q(location__icontains=q)
            | Q(skills__skill__name__icontains=q)
        ).distinct()
    if skill_q:
        qs = qs.filter(skills__skill__name__icontains=skill_q).distinct()
    if role_q:
        qs = qs.filter(looking_for_role__icontains=role_q)
    if availability_q:
        qs = qs.filter(availability_status=availability_q)

    total = qs.count()
    rows = list(qs[offset: offset + limit])
    online_ids = _online_student_ids([row.id for row in rows])
    items = []
    for row in rows:
        owner_user = row.user if row.user_id else _primary_user_for_student(row)
        if not _can_view_student_profile(request.user, row, owner_user=owner_user):
            continue
        payload = _serialize_student_profile_extended(row, request=request, owner_user=owner_user)
        payload['is_online'] = row.id in online_ids
        items.append(payload)
    return _api_ok({
        'meta': {'version': 'v1', 'limit': limit, 'offset': offset, 'total': total, 'visible_total': len(items)},
        'items': items,
    })


@api_session_or_token_required
@require_GET
def community_matches(request):
    if not can_api_read(request.user):
        return _api_error('Bu əməliyyat üçün icazə yoxdur.', status=403, code='permission_denied')

    source = _resolve_student_for_user(request.user)
    if not source:
        return _api_error('Profil tapılmadı. Əvvəl profilinizi tamamlayın.', status=404, code='profile_not_found')

    limit, _ = parse_limit_offset(request.GET.get('limit'), 0, default_limit=20, max_limit=100)
    candidates = (
        Student.objects
        .filter(is_active=True)
        .exclude(pk=source.pk)
        .select_related('team', 'user')
        .prefetch_related('skills__skill', 'roles')
        .order_by('full_name')
    )

    scored = []
    for candidate in candidates:
        owner_user = candidate.user if candidate.user_id else _primary_user_for_student(candidate)
        if not _can_view_student_profile(request.user, candidate, owner_user=owner_user):
            continue
        score, reasons = _match_score_between_students(source, candidate)
        if score <= 0:
            continue
        payload = _serialize_student_profile_extended(candidate, request=request, owner_user=owner_user)
        payload['match_score'] = int(score)
        payload['match_reasons'] = reasons[:4]
        scored.append(payload)

    scored.sort(key=lambda row: (-int(row.get('match_score', 0)), row.get('full_name', '')))
    items = scored[:limit]
    return _api_ok({'meta': {'version': 'v1', 'total': len(items), 'limit': limit}, 'items': items})


@api_session_or_token_required
@require_GET
def community_students(request):
    if not can_api_read(request.user):
        return _api_error('Bu əməliyyat üçün icazə yoxdur.', status=403, code='permission_denied')
    _mark_user_online(request.user.id)
    current_student = _resolve_student_for_user(request.user)
    if current_student:
        _mark_student_online(current_student.id)

    q = (request.GET.get('q') or '').strip()
    limit, offset = parse_limit_offset(request.GET.get('limit'), request.GET.get('offset'))
    qs = (
        Student.objects
        .filter(is_active=True)
        .select_related('team')
        .prefetch_related('skills__skill', 'roles')
        .order_by('full_name')
    )
    if q:
        qs = qs.filter(
            Q(full_name__icontains=q)
            | Q(faculty__icontains=q)
            | Q(email__icontains=q)
            | Q(skills__skill__name__icontains=q)
        ).distinct()

    total = qs.count()
    rows = list(qs[offset: offset + limit])
    row_emails = [(row.email or '').strip().lower() for row in rows if (row.email or '').strip()]
    users_by_email = {
        (user.email or '').strip().lower(): user
        for user in User.objects.filter(email__in=row_emails).prefetch_related('groups')
    }
    online_ids = _online_student_ids([row.id for row in rows])
    items = []
    for student in rows:
        email_key = (student.email or '').strip().lower()
        user = users_by_email.get(email_key) if email_key else None
        payload = _serialize_student_profile(student, request=request)
        payload['is_online'] = student.id in online_ids
        payload['user_id'] = user.id if user else None
        payload['username'] = user.username if user else ''
        payload['platform_role'] = _resolve_primary_role(user) if user else ROLE_STUDENT
        payload['is_super_admin'] = bool(user and user.is_superuser)
        if user and not payload.get('position_title'):
            payload['position_title'] = _resolve_manual_position(user, student=student)
        items.append(payload)
    return _api_ok({
        'meta': {'version': 'v1', 'limit': limit, 'offset': offset, 'total': total},
        'items': items,
    })


@api_session_or_token_required
def community_forum_posts(request):
    if not can_api_read(request.user):
        return _api_error('Bu əməliyyat üçün icazə yoxdur.', status=403, code='permission_denied')
    _mark_user_online(request.user.id)
    current_student = _resolve_student_for_user(request.user)
    if current_student:
        _mark_student_online(current_student.id)

    if request.method == 'GET':
        limit, offset = parse_limit_offset(request.GET.get('limit'), request.GET.get('offset'))
        raw_channel_id = (request.GET.get('channel_id') or '').strip()
        raw_channel_access_code = (request.GET.get('channel_access_code') or '').strip()
        raw_topic = request.GET.get('topic')
        channel_id = None
        if raw_channel_id:
            try:
                channel_id = int(raw_channel_id)
            except (TypeError, ValueError):
                return _api_error('channel_id yanlışdır.', status=400, code='validation_error')
        try:
            topic_key = _parse_community_topic_key(raw_topic, allow_all=True)
        except ValueError:
            return _api_error('topic yanlışdır.', status=400, code='validation_error')
        mention_prefetch = Prefetch(
            'mention_notifications',
            queryset=CommunityMentionNotification.objects.select_related('mentioned_user', 'mentioned_student').order_by('id'),
        )
        qs = (
            CommunityPost.objects
            .select_related('author', 'author_student', 'channel')
            .prefetch_related(mention_prefetch)
            .filter(parent__isnull=True)
            .annotate(reply_count=Count('replies'))
            .order_by('-created_at')
        )
        if channel_id is not None:
            channel = CommunityChannel.objects.filter(pk=channel_id, is_active=True).first()
            if not channel:
                return _api_error('Kanal tapılmadı.', status=404, code='not_found')
            if not _channel_access_granted(request.user, channel, provided_code=raw_channel_access_code):
                return _api_error(
                    'Bu otağa daxil olmaq üçün kanal şifrəsi lazımdır.',
                    status=403,
                    code='channel_access_denied',
                )
            qs = qs.filter(channel_id=channel_id)
        else:
            default_channel = _ensure_default_channel()
            if not _channel_access_granted(request.user, default_channel, provided_code=raw_channel_access_code):
                return _api_error(
                    'Bu otağa daxil olmaq üçün kanal şifrəsi lazımdır.',
                    status=403,
                    code='channel_access_denied',
                )
            qs = qs.filter(Q(channel_id=default_channel.id) | Q(channel__isnull=True))
        if topic_key and topic_key != 'all':
            qs = qs.filter(topic_key=topic_key)

        total = qs.count()
        rows = list(qs[offset: offset + limit])
        top_level_ids = [row.id for row in rows]
        replies = (
            CommunityPost.objects
            .select_related('author', 'author_student', 'channel')
            .prefetch_related(mention_prefetch)
            .filter(parent_id__in=top_level_ids)
            .order_by('created_at')
        )
        reply_map = {}
        for reply in replies:
            reply_map.setdefault(reply.parent_id, []).append(
                _serialize_community_post(reply, request_user=request.user)
            )

        items = []
        for row in rows:
            payload = _serialize_community_post(row, request_user=request.user)
            payload['replies'] = reply_map.get(row.id, [])
            items.append(payload)

        return _api_ok({
            'meta': {
                'version': 'v1',
                'limit': limit,
                'offset': offset,
                'total': total,
                'topic': topic_key or 'all',
            },
            'items': items,
        })

    if request.method != 'POST':
        return _api_error('Method not allowed', status=405, code='method_not_allowed')

    payload = {}
    image_file = None
    content_type = (request.META.get('CONTENT_TYPE') or '').lower()
    if content_type.startswith('application/json'):
        try:
            payload = json.loads(request.body.decode('utf-8') or '{}')
        except Exception:
            payload = {}
    else:
        payload = request.POST
        image_file = request.FILES.get('image')

    content = (payload.get('content') or '').strip()
    parent_id = payload.get('parent_id')
    raw_channel_id = payload.get('channel_id')
    raw_topic_key = payload.get('topic_key')
    raw_channel_access_code = (payload.get('channel_access_code') or '').strip()
    if not content and not image_file:
        return _api_error('Mətn və ya şəkil mütləqdir.', status=400, code='validation_error')
    if len(content) > 2000:
        return _api_error('Mətn 2000 simvoldan çox ola bilməz.', status=400, code='validation_error')

    parent = None
    if parent_id is not None:
        try:
            parent_id = int(parent_id)
        except (TypeError, ValueError):
            return _api_error('parent_id yanlışdır.', status=400, code='validation_error')
        parent = CommunityPost.objects.filter(pk=parent_id).first()
        if not parent:
            return _api_error('Cavab verilən post tapılmadı.', status=404, code='not_found')
        if parent.parent_id:
            return _api_error('Yalnız əsas posta cavab yaza bilərsiniz.', status=400, code='validation_error')

    channel = _ensure_default_channel()
    topic_key = CommunityPost.Topic.GENERAL
    if raw_topic_key not in [None, '']:
        try:
            parsed_topic_key = _parse_community_topic_key(raw_topic_key)
        except ValueError:
            return _api_error('topic_key yanlışdır.', status=400, code='validation_error')
        if parsed_topic_key:
            topic_key = parsed_topic_key
    if raw_channel_id not in [None, '']:
        try:
            raw_channel_id = int(raw_channel_id)
        except (TypeError, ValueError):
            return _api_error('channel_id yanlışdır.', status=400, code='validation_error')
        channel = CommunityChannel.objects.filter(pk=raw_channel_id, is_active=True).first()
        if not channel:
            return _api_error('Kanal tapılmadı.', status=404, code='not_found')
    elif parent and parent.channel_id:
        channel = parent.channel
    if parent and parent.topic_key:
        topic_key = parent.topic_key
    if not _channel_access_granted(request.user, channel, provided_code=raw_channel_access_code):
        return _api_error(
            'Bu otağa daxil olmaq üçün kanal şifrəsi lazımdır.',
            status=403,
            code='channel_access_denied',
        )

    author_student = _resolve_student_for_user(request.user)
    post = CommunityPost.objects.create(
        author=request.user,
        author_student=author_student,
        channel=channel,
        topic_key=topic_key,
        content=content,
        image=image_file,
        parent=parent,
    )
    _create_mentions_for_post(post)
    post = (
        CommunityPost.objects
        .select_related('author', 'author_student', 'channel')
        .prefetch_related(
            Prefetch(
                'mention_notifications',
                queryset=CommunityMentionNotification.objects.select_related('mentioned_user', 'mentioned_student').order_by('id'),
            )
        )
        .get(pk=post.pk)
    )
    return _api_ok(
        {
            'meta': {'version': 'v1'},
            'item': _serialize_community_post(post, request_user=request.user),
        },
        status=201,
    )


@csrf_exempt
@api_session_or_token_required
def community_forum_post_detail(request, post_id):
    if request.method != 'DELETE':
        return _api_error('Method not allowed', status=405, code='method_not_allowed')
    if not can_api_read(request.user):
        return _api_error('Bu əməliyyat üçün icazə yoxdur.', status=403, code='permission_denied')

    post = CommunityPost.objects.select_related('author').filter(pk=post_id).first()
    if not post:
        return _api_error('Post tapılmadı.', status=404, code='not_found')
    if not _can_manage_post(request.user, post):
        return _api_error('Bu postu silmək üçün icazə yoxdur.', status=403, code='permission_denied')

    post.delete()
    return _api_ok({'meta': {'version': 'v1'}, 'item': {'id': post_id, 'deleted': True}})


@api_session_or_token_required
def community_channels(request):
    if not can_api_read(request.user):
        return _api_error('Bu əməliyyat üçün icazə yoxdur.', status=403, code='permission_denied')

    _ensure_default_channel()

    if request.method == 'GET':
        channels = list(CommunityChannel.objects.filter(is_active=True).order_by('name'))
        return _api_ok({
            'meta': {'version': 'v1', 'total': len(channels)},
            'items': [_serialize_community_channel(channel, request_user=request.user) for channel in channels],
        })

    if request.method != 'POST':
        return _api_error('Method not allowed', status=405, code='method_not_allowed')

    try:
        payload = json.loads(request.body.decode('utf-8') or '{}')
    except Exception:
        payload = {}

    name = (payload.get('name') or '').strip()
    description = (payload.get('description') or '').strip()
    access_code = (payload.get('access_code') or '').strip()
    if not name:
        return _api_error('Kanal adı mütləqdir.', status=400, code='validation_error')
    if len(name) > 120:
        return _api_error('Kanal adı çox uzundur.', status=400, code='validation_error')
    if access_code and len(access_code) < 4:
        return _api_error('Kanal şifrəsi minimum 4 simvol olmalıdır.', status=400, code='validation_error')
    if len(access_code) > 64:
        return _api_error('Kanal şifrəsi çox uzundur.', status=400, code='validation_error')

    base_slug = slugify(name) or 'channel'
    slug_candidate = base_slug
    counter = 1
    while CommunityChannel.objects.filter(slug=slug_candidate).exists():
        counter += 1
        slug_candidate = f'{base_slug}-{counter}'

    channel = CommunityChannel.objects.create(
        name=name,
        slug=slug_candidate,
        description=description,
        access_code_hash=make_password(access_code) if access_code else '',
        access_code_plain=access_code if access_code else '',
        created_by=request.user,
        is_active=True,
    )
    return _api_ok(
        {'meta': {'version': 'v1'}, 'item': _serialize_community_channel(channel, request_user=request.user)},
        status=201,
    )


@api_session_or_token_required
def community_channel_detail(request, channel_id):
    if request.method not in {'PATCH', 'DELETE'}:
        return _api_error('Method not allowed', status=405, code='method_not_allowed')
    if not can_api_read(request.user):
        return _api_error('Bu əməliyyat üçün icazə yoxdur.', status=403, code='permission_denied')
    if not _is_admin_user(request.user):
        return _api_error('Bu əməliyyat yalnız admin üçündür.', status=403, code='permission_denied')

    channel = CommunityChannel.objects.filter(pk=channel_id, is_active=True).first()
    if not channel:
        return _api_error('Kanal tapılmadı.', status=404, code='not_found')

    if request.method == 'DELETE':
        channel.delete()
        _ensure_default_channel()
        return _api_ok({'meta': {'version': 'v1'}, 'item': {'id': channel_id, 'deleted': True}})

    try:
        payload = json.loads(request.body.decode('utf-8') or '{}')
    except Exception:
        payload = {}

    if 'name' in payload:
        name = (payload.get('name') or '').strip()
        if not name:
            return _api_error('Kanal adı boş ola bilməz.', status=400, code='validation_error')
        if len(name) > 120:
            return _api_error('Kanal adı çox uzundur.', status=400, code='validation_error')
        if CommunityChannel.objects.exclude(pk=channel.id).filter(name__iexact=name).exists():
            return _api_error('Bu kanal adı artıq istifadə olunur.', status=409, code='duplicate_name')
        channel.name = name

    if 'description' in payload:
        channel.description = (payload.get('description') or '').strip()[:255]

    if 'slug' in payload:
        raw_slug = (payload.get('slug') or '').strip()
        if raw_slug:
            slug_candidate = slugify(raw_slug) or f'channel-{channel.id}'
            if CommunityChannel.objects.exclude(pk=channel.id).filter(slug=slug_candidate).exists():
                return _api_error('Bu slug artıq istifadə olunur.', status=409, code='duplicate_slug')
            channel.slug = slug_candidate
        else:
            channel.slug = slugify(channel.name) or f'channel-{channel.id}'

    if 'access_code' in payload:
        access_code = (payload.get('access_code') or '').strip()
        if access_code and len(access_code) < 4:
            return _api_error('Kanal şifrəsi minimum 4 simvol olmalıdır.', status=400, code='validation_error')
        if len(access_code) > 64:
            return _api_error('Kanal şifrəsi çox uzundur.', status=400, code='validation_error')
        channel.access_code_hash = make_password(access_code) if access_code else ''
        channel.access_code_plain = access_code if access_code else ''

    channel.save()
    return _api_ok({'meta': {'version': 'v1'}, 'item': _serialize_community_channel(channel, request_user=request.user)})


@api_session_or_token_required
@require_GET
def community_topics(request):
    if not can_api_read(request.user):
        return _api_error('Bu əməliyyat üçün icazə yoxdur.', status=403, code='permission_denied')

    raw_channel_id = (request.GET.get('channel_id') or '').strip()
    raw_channel_access_code = (request.GET.get('channel_access_code') or '').strip()
    channel_id = None
    if raw_channel_id:
        try:
            channel_id = int(raw_channel_id)
        except (TypeError, ValueError):
            return _api_error('channel_id yanlışdır.', status=400, code='validation_error')

    qs = CommunityPost.objects.filter(parent__isnull=True)
    if channel_id is not None:
        channel = CommunityChannel.objects.filter(pk=channel_id, is_active=True).first()
        if not channel:
            return _api_error('Kanal tapılmadı.', status=404, code='not_found')
        if not _channel_access_granted(request.user, channel, provided_code=raw_channel_access_code):
            return _api_error(
                'Bu otağa daxil olmaq üçün kanal şifrəsi lazımdır.',
                status=403,
                code='channel_access_denied',
            )
        qs = qs.filter(channel_id=channel_id)
    else:
        default_channel = _ensure_default_channel()
        if not _channel_access_granted(request.user, default_channel, provided_code=raw_channel_access_code):
            return _api_error(
                'Bu otağa daxil olmaq üçün kanal şifrəsi lazımdır.',
                status=403,
                code='channel_access_denied',
            )
        qs = qs.filter(Q(channel_id=default_channel.id) | Q(channel__isnull=True))

    items = _community_topic_items(qs)
    return _api_ok({
        'meta': {'version': 'v1', 'total': len(items)},
        'items': items,
    })


@api_session_or_token_required
@require_GET
def community_mentions(request):
    if not can_api_read(request.user):
        return _api_error('Bu əməliyyat üçün icazə yoxdur.', status=403, code='permission_denied')

    limit, offset = parse_limit_offset(request.GET.get('limit'), request.GET.get('offset'), default_limit=20, max_limit=60)
    unread_only = _parse_bool(request.GET.get('unread_only'), default=False)
    base_qs = (
        CommunityMentionNotification.objects
        .select_related('mentioned_user', 'mentioned_student', 'source_post', 'source_author', 'source_author_student', 'channel')
        .filter(mentioned_user=request.user)
        .order_by('-created_at')
    )
    unread_total = base_qs.filter(is_read=False).count()
    qs = base_qs
    if unread_only:
        qs = qs.filter(is_read=False)
    total = qs.count()
    rows = list(qs[offset: offset + limit])
    return _api_ok(
        {
            'meta': {
                'version': 'v1',
                'limit': limit,
                'offset': offset,
                'total': total,
                'unread_total': unread_total,
            },
            'items': [_serialize_mention_notification(row) for row in rows],
        }
    )


@csrf_exempt
@api_session_or_token_required
@require_POST
def community_mentions_read_all(request):
    if not can_api_read(request.user):
        return _api_error('Bu əməliyyat üçün icazə yoxdur.', status=403, code='permission_denied')
    now = timezone.now()
    updated = (
        CommunityMentionNotification.objects
        .filter(mentioned_user=request.user, is_read=False)
        .update(is_read=True, read_at=now)
    )
    return _api_ok(
        {
            'meta': {'version': 'v1'},
            'item': {
                'marked_read': int(updated),
                'unread_total': 0,
            },
        }
    )


@api_session_or_token_required
def community_teams(request):
    if not can_api_read(request.user):
        return _api_error('Bu əməliyyat üçün icazə yoxdur.', status=403, code='permission_denied')

    if request.method == 'GET':
        q = (request.GET.get('q') or '').strip()
        limit, offset = parse_limit_offset(request.GET.get('limit'), request.GET.get('offset'), default_limit=30, max_limit=120)
        qs = (
            Team.objects
            .filter(is_active=True)
            .select_related('category')
            .annotate(student_count=Count('students'))
            .order_by('name')
        )
        if q:
            qs = qs.filter(Q(name__icontains=q) | Q(startup_names__icontains=q) | Q(description__icontains=q))
        total = qs.count()
        rows = list(qs[offset: offset + limit])
        return _api_ok(
            {
                'meta': {'version': 'v1', 'limit': limit, 'offset': offset, 'total': total},
                'items': [_serialize_community_team(row) for row in rows],
            }
        )

    if request.method != 'POST':
        return _api_error('Method not allowed', status=405, code='method_not_allowed')
    if not _is_admin_user(request.user):
        return _api_error('Bu əməliyyat yalnız admin üçündür.', status=403, code='permission_denied')

    try:
        payload = json.loads(request.body.decode('utf-8') or '{}')
    except Exception:
        payload = {}

    name = (payload.get('name') or '').strip()
    if not name:
        return _api_error('Komanda adı mütləqdir.', status=400, code='validation_error')
    if len(name) > 120:
        return _api_error('Komanda adı çox uzundur.', status=400, code='validation_error')
    if Team.objects.filter(name__iexact=name).exists():
        return _api_error('Bu komanda adı artıq mövcuddur.', status=409, code='duplicate_name')

    score_percent = _parse_int(payload.get('score_percent'), default=0)
    if score_percent not in {0, 25, 50, 75, 100}:
        score_percent = 0

    team = Team.objects.create(
        name=name,
        description=(payload.get('description') or '').strip(),
        startup_names=(payload.get('startup_names') or '').strip()[:255],
        color_hex=_sanitize_color_hex(payload.get('color_hex')),
        score_percent=score_percent,
        is_active=True,
    )
    team = Team.objects.select_related('category').annotate(student_count=Count('students')).get(pk=team.pk)
    return _api_ok({'meta': {'version': 'v1'}, 'item': _serialize_community_team(team)}, status=201)


@api_session_or_token_required
def community_direct_messages(request):
    if not can_api_read(request.user):
        return _api_error('Bu əməliyyat üçün icazə yoxdur.', status=403, code='permission_denied')
    _mark_user_online(request.user.id)
    current_student = _resolve_student_for_user(request.user)
    if current_student:
        _mark_student_online(current_student.id)

    if request.method == 'GET':
        with_user_id = (request.GET.get('with_user_id') or '').strip()
        if not with_user_id:
            return _api_error('with_user_id mütləqdir.', status=400, code='validation_error')
        try:
            with_user_id = int(with_user_id)
        except (TypeError, ValueError):
            return _api_error('with_user_id yanlışdır.', status=400, code='validation_error')
        other_user = User.objects.filter(pk=with_user_id).first()
        if not other_user:
            return _api_error('İstifadəçi tapılmadı.', status=404, code='not_found')
        limit, offset = parse_limit_offset(request.GET.get('limit'), request.GET.get('offset'))
        qs = (
            CommunityDirectMessage.objects
            .select_related('sender', 'recipient', 'sender_student', 'recipient_student')
            .filter(
                (Q(sender=request.user, recipient=other_user) | Q(sender=other_user, recipient=request.user))
            )
            .order_by('-created_at')
        )
        total = qs.count()
        rows = list(qs[offset: offset + limit])
        items = [_serialize_direct_message(row) for row in reversed(rows)]
        return _api_ok({
            'meta': {
                'version': 'v1',
                'limit': limit,
                'offset': offset,
                'total': total,
                'deprecated': True,
                'replacement': '/api/v1/matrix/dm/start/',
            },
            'items': items,
        })

    if request.method != 'POST':
        return _api_error('Method not allowed', status=405, code='method_not_allowed')

    payload = {}
    image_file = None
    content_type = (request.META.get('CONTENT_TYPE') or '').lower()
    if content_type.startswith('application/json'):
        try:
            payload = json.loads(request.body.decode('utf-8') or '{}')
        except Exception:
            payload = {}
    else:
        payload = request.POST
        image_file = request.FILES.get('image')

    recipient_user_id = payload.get('recipient_user_id')
    content = (payload.get('content') or '').strip()
    if not recipient_user_id:
        return _api_error('recipient_user_id mütləqdir.', status=400, code='validation_error')
    try:
        recipient_user_id = int(recipient_user_id)
    except (TypeError, ValueError):
        return _api_error('recipient_user_id yanlışdır.', status=400, code='validation_error')
    recipient_user = User.objects.filter(pk=recipient_user_id).first()
    if not recipient_user:
        return _api_error('İstifadəçi tapılmadı.', status=404, code='not_found')
    if recipient_user.id == request.user.id:
        return _api_error('Özünüzə mesaj göndərə bilməzsiniz.', status=400, code='validation_error')
    if not content and not image_file:
        return _api_error('Mesaj məzmunu və ya şəkil mütləqdir.', status=400, code='validation_error')

    message = CommunityDirectMessage.objects.create(
        sender=request.user,
        recipient=recipient_user,
        sender_student=_resolve_student_for_user(request.user),
        recipient_student=_resolve_student_for_user(recipient_user),
        content=content,
        image=image_file,
    )
    message = CommunityDirectMessage.objects.select_related(
        'sender', 'recipient', 'sender_student', 'recipient_student'
    ).get(pk=message.pk)
    return _api_ok(
        {
            'meta': {
                'version': 'v1',
                'deprecated': True,
                'replacement': '/api/v1/matrix/dm/start/',
            },
            'item': _serialize_direct_message(message),
        },
        status=201,
    )


@csrf_exempt
@api_session_or_token_required
@require_POST
def community_presence_heartbeat(request):
    if not can_api_read(request.user):
        return _api_error('Bu əməliyyat üçün icazə yoxdur.', status=403, code='permission_denied')

    student = _resolve_student_for_user(request.user)
    student_id = None
    if student:
        student_id = student.id
    is_visible = _is_presence_visible_for_user(request.user.id)
    if is_visible:
        _mark_user_online(request.user.id)
        if student:
            _mark_student_online(student.id)
    else:
        _clear_presence_online_state(request.user.id, student_id)

    return _api_ok(
        {
            'meta': {'version': 'v1'},
            'item': {
                'user_id': request.user.id,
                'student_id': student_id,
                'is_online': bool(is_visible),
                'is_visible': bool(is_visible),
                'ttl_seconds': _presence_ttl_seconds(),
            },
        }
    )


@csrf_exempt
@api_session_or_token_required
@require_POST
def community_presence_visibility(request):
    if not can_api_read(request.user):
        return _api_error('Bu əməliyyat üçün icazə yoxdur.', status=403, code='permission_denied')

    content_type = (request.META.get('CONTENT_TYPE') or '').lower()
    if content_type.startswith('application/json'):
        try:
            payload = json.loads(request.body.decode('utf-8') or '{}')
        except Exception:
            payload = {}
    else:
        payload = request.POST

    is_visible = _parse_bool(payload.get('is_visible'), default=True)
    _set_presence_visible_for_user(request.user.id, is_visible)

    student = _resolve_student_for_user(request.user)
    student_id = student.id if student else None
    if is_visible:
        _mark_user_online(request.user.id)
        if student:
            _mark_student_online(student.id)
    else:
        _clear_presence_online_state(request.user.id, student_id)

    return _api_ok(
        {
            'meta': {'version': 'v1'},
            'item': {
                'user_id': request.user.id,
                'student_id': student_id,
                'is_visible': bool(is_visible),
                'is_online': bool(is_visible),
            },
        }
    )


@csrf_exempt
@api_session_or_token_required
def student_submissions(request):
    if not can_api_read(request.user):
        return _api_error('Bu əməliyyat üçün icazə yoxdur.', status=403, code='permission_denied')

    if request.method == 'GET':
        limit, offset = parse_limit_offset(request.GET.get('limit'), request.GET.get('offset'), default_limit=20, max_limit=120)
        status_filter = (request.GET.get('status') or '').strip().lower()
        submission_type = (request.GET.get('submission_type') or '').strip().lower()
        include_all = _parse_bool(request.GET.get('include_all'), default=False)

        qs = StudentSubmission.objects.select_related('submitted_by', 'moderated_by').order_by('-created_at')
        if not (_is_admin_user(request.user) and include_all):
            qs = qs.filter(submitted_by=request.user)
        if status_filter:
            if status_filter not in {StudentSubmission.Status.PENDING, StudentSubmission.Status.APPROVED, StudentSubmission.Status.REJECTED}:
                return _api_error('status yanlışdır.', status=400, code='validation_error')
            qs = qs.filter(status=status_filter)
        if submission_type:
            if submission_type not in {
                StudentSubmission.SubmissionType.NEWS,
                StudentSubmission.SubmissionType.EVENT,
                StudentSubmission.SubmissionType.RESOURCE,
                StudentSubmission.SubmissionType.HELP,
            }:
                return _api_error('submission_type yanlışdır.', status=400, code='validation_error')
            qs = qs.filter(submission_type=submission_type)

        total = qs.count()
        rows = list(qs[offset: offset + limit])
        return _api_ok(
            {
                'meta': {'version': 'v1', 'limit': limit, 'offset': offset, 'total': total},
                'items': [_serialize_student_submission(row) for row in rows],
            }
        )

    if request.method != 'POST':
        return _api_error('Method not allowed', status=405, code='method_not_allowed')

    if _is_rate_limited(scope='submission_create', user_id=request.user.id, limit=5, ttl_seconds=60):
        return _api_error('Çox tez-tez müraciət göndərirsiniz. Bir az sonra yenidən cəhd edin.', status=429, code='rate_limited')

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

    submission_type = (payload.get('submission_type') or StudentSubmission.SubmissionType.NEWS).strip().lower()
    if submission_type not in {
        StudentSubmission.SubmissionType.NEWS,
        StudentSubmission.SubmissionType.EVENT,
        StudentSubmission.SubmissionType.RESOURCE,
        StudentSubmission.SubmissionType.HELP,
    }:
        return _api_error('submission_type yanlışdır.', status=400, code='validation_error')

    title = (payload.get('title') or '').strip()
    if not title:
        return _api_error('Başlıq mütləqdir.', status=400, code='validation_error')
    if len(title) > 220:
        return _api_error('Başlıq çox uzundur.', status=400, code='validation_error')

    summary = (payload.get('summary') or '').strip()
    content = (payload.get('content') or '').strip()
    if len(summary) > 320:
        return _api_error('Qısa mətn 320 simvoldan çox ola bilməz.', status=400, code='validation_error')
    if len(content) > 8000:
        return _api_error('Mətn 8000 simvoldan çox ola bilməz.', status=400, code='validation_error')
    if not summary and not content and not cover_file:
        return _api_error('Ən azı qısa mətn, məzmun və ya şəkil olmalıdır.', status=400, code='validation_error')

    student = _resolve_student_for_user(request.user)
    submission = StudentSubmission.objects.create(
        submitted_by=request.user,
        submitted_student=student,
        submission_type=submission_type,
        title=title,
        summary=summary,
        content=content,
        category_name=(payload.get('category_name') or '').strip()[:120],
        cover=cover_file,
        status=StudentSubmission.Status.PENDING,
    )
    queue_item = ModerationQueueItem.objects.create(
        target_type=ModerationQueueItem.TargetType.STUDENT_SUBMISSION,
        target_id=submission.id,
        status=ModerationQueueItem.Status.PENDING,
        priority=60,
        reported_by=request.user,
        reason_code='student_submission',
    )
    ModerationActionLog.objects.create(
        queue_item=queue_item,
        actor=request.user,
        action='submit',
        from_status='',
        to_status=ModerationQueueItem.Status.PENDING,
    )
    submission = StudentSubmission.objects.select_related('submitted_by', 'moderated_by').get(pk=submission.pk)
    return _api_ok({'meta': {'version': 'v1'}, 'item': _serialize_student_submission(submission)}, status=201)


@csrf_exempt
@api_session_or_token_required
def community_reports(request):
    if not can_api_read(request.user):
        return _api_error('Bu əməliyyat üçün icazə yoxdur.', status=403, code='permission_denied')

    if request.method == 'GET':
        if not _is_admin_user(request.user):
            return _api_error('Bu əməliyyat yalnız admin üçündür.', status=403, code='permission_denied')
        limit, offset = parse_limit_offset(request.GET.get('limit'), request.GET.get('offset'), default_limit=30, max_limit=120)
        status_filter = (request.GET.get('status') or '').strip().lower()
        qs = CommunityReport.objects.select_related('reporter', 'resolved_by').order_by('-created_at')
        if status_filter:
            if status_filter not in {CommunityReport.Status.OPEN, CommunityReport.Status.RESOLVED, CommunityReport.Status.IGNORED}:
                return _api_error('status yanlışdır.', status=400, code='validation_error')
            qs = qs.filter(status=status_filter)
        total = qs.count()
        rows = list(qs[offset: offset + limit])
        return _api_ok(
            {
                'meta': {'version': 'v1', 'limit': limit, 'offset': offset, 'total': total},
                'items': [_serialize_community_report(row) for row in rows],
            }
        )

    if request.method != 'POST':
        return _api_error('Method not allowed', status=405, code='method_not_allowed')

    if _is_rate_limited(scope='community_report_create', user_id=request.user.id, limit=8, ttl_seconds=120):
        return _api_error('Çox tez-tez report göndərirsiniz. Bir az sonra yenidən cəhd edin.', status=429, code='rate_limited')

    try:
        payload = json.loads(request.body.decode('utf-8') or '{}')
    except Exception:
        payload = {}

    raw_post_id = payload.get('post_id')
    try:
        post_id = int(raw_post_id)
    except (TypeError, ValueError):
        return _api_error('post_id yanlışdır.', status=400, code='validation_error')

    post = CommunityPost.objects.filter(pk=post_id).first()
    if not post:
        return _api_error('Post tapılmadı.', status=404, code='not_found')
    if post.author_id == request.user.id:
        return _api_error('Öz postunuzu report edə bilməzsiniz.', status=400, code='validation_error')

    category = (payload.get('category') or CommunityReport.Category.OTHER).strip().lower()
    if category not in {
        CommunityReport.Category.SPAM,
        CommunityReport.Category.HARASSMENT,
        CommunityReport.Category.ILLEGAL,
        CommunityReport.Category.OFFTOPIC,
        CommunityReport.Category.OTHER,
    }:
        return _api_error('category yanlışdır.', status=400, code='validation_error')

    report, created = CommunityReport.objects.get_or_create(
        reporter=request.user,
        post=post,
        defaults={
            'category': category,
            'reason_text': (payload.get('reason_text') or '').strip()[:320],
            'status': CommunityReport.Status.OPEN,
        },
    )
    if not created:
        return _api_error('Bu post artıq report edilib.', status=409, code='duplicate_report')

    queue_item = ModerationQueueItem.objects.create(
        target_type=ModerationQueueItem.TargetType.COMMUNITY_REPORT,
        target_id=report.id,
        status=ModerationQueueItem.Status.PENDING,
        priority=80,
        reported_by=request.user,
        reason_code=report.category,
        reason_text=report.reason_text,
    )
    ModerationActionLog.objects.create(
        queue_item=queue_item,
        actor=request.user,
        action='report',
        from_status='',
        to_status=ModerationQueueItem.Status.PENDING,
        reason_text=report.reason_text,
    )
    report = CommunityReport.objects.select_related('reporter', 'resolved_by').get(pk=report.pk)
    return _api_ok({'meta': {'version': 'v1'}, 'item': _serialize_community_report(report)}, status=201)


@api_session_or_token_required
@require_GET
def moderation_queue(request):
    if not _is_admin_user(request.user):
        return _api_error('Bu əməliyyat yalnız admin üçündür.', status=403, code='permission_denied')

    limit, offset = parse_limit_offset(request.GET.get('limit'), request.GET.get('offset'), default_limit=30, max_limit=200)
    status_filter = (request.GET.get('status') or '').strip().lower()
    target_type = (request.GET.get('target_type') or '').strip().lower()
    qs = ModerationQueueItem.objects.select_related('assignee', 'reported_by').order_by('-priority', 'created_at')
    if status_filter:
        if status_filter not in {
            ModerationQueueItem.Status.PENDING,
            ModerationQueueItem.Status.APPROVED,
            ModerationQueueItem.Status.REJECTED,
        }:
            return _api_error('status yanlışdır.', status=400, code='validation_error')
        qs = qs.filter(status=status_filter)
    if target_type:
        if target_type not in {
            ModerationQueueItem.TargetType.STUDENT_SUBMISSION,
            ModerationQueueItem.TargetType.COMMUNITY_REPORT,
        }:
            return _api_error('target_type yanlışdır.', status=400, code='validation_error')
        qs = qs.filter(target_type=target_type)

    total = qs.count()
    rows = list(qs[offset: offset + limit])
    for row in rows:
        row._action_rows = list(row.actions.select_related('actor').order_by('-created_at')[:10])
    return _api_ok(
        {
            'meta': {'version': 'v1', 'limit': limit, 'offset': offset, 'total': total},
            'items': [_serialize_moderation_queue_item(row) for row in rows],
        }
    )


@csrf_exempt
@api_session_or_token_required
@require_POST
def moderation_queue_action(request, item_id):
    if not _is_admin_user(request.user):
        return _api_error('Bu əməliyyat yalnız admin üçündür.', status=403, code='permission_denied')

    item = ModerationQueueItem.objects.select_related('assignee', 'reported_by').filter(pk=item_id).first()
    if not item:
        return _api_error('Queue elementi tapılmadı.', status=404, code='not_found')

    try:
        payload = json.loads(request.body.decode('utf-8') or '{}')
    except Exception:
        payload = {}

    action = (payload.get('action') or '').strip().lower()
    reason_text = (payload.get('reason_text') or '').strip()
    from_status = item.status

    if action not in {'approve', 'reject', 'assign'}:
        return _api_error('action yanlışdır.', status=400, code='validation_error')

    if action == 'assign':
        assignee_id = payload.get('assignee_id')
        if assignee_id in [None, '']:
            item.assignee = None
        else:
            try:
                assignee_id = int(assignee_id)
            except (TypeError, ValueError):
                return _api_error('assignee_id yanlışdır.', status=400, code='validation_error')
            assignee = User.objects.filter(pk=assignee_id).first()
            if not assignee:
                return _api_error('assignee tapılmadı.', status=404, code='not_found')
            item.assignee = assignee
        item.save(update_fields=['assignee', 'updated_at'])
        ModerationActionLog.objects.create(
            queue_item=item,
            actor=request.user,
            action='assign',
            from_status=from_status,
            to_status=item.status,
            reason_text=reason_text,
        )
        item._action_rows = list(item.actions.select_related('actor').order_by('-created_at')[:10])
        return _api_ok({'meta': {'version': 'v1'}, 'item': _serialize_moderation_queue_item(item)})

    next_status = ModerationQueueItem.Status.APPROVED if action == 'approve' else ModerationQueueItem.Status.REJECTED
    item.status = next_status
    item.reason_text = reason_text[:2000]
    item.resolved_at = timezone.now()
    item.save(update_fields=['status', 'reason_text', 'resolved_at', 'updated_at'])

    if item.target_type == ModerationQueueItem.TargetType.STUDENT_SUBMISSION:
        submission = StudentSubmission.objects.filter(pk=item.target_id).first()
        if submission:
            submission.status = (
                StudentSubmission.Status.APPROVED
                if next_status == ModerationQueueItem.Status.APPROVED
                else StudentSubmission.Status.REJECTED
            )
            submission.moderation_note = reason_text[:2000]
            submission.moderated_by = request.user
            submission.moderated_at = timezone.now()
            submission.save(update_fields=['status', 'moderation_note', 'moderated_by', 'moderated_at', 'updated_at'])
    elif item.target_type == ModerationQueueItem.TargetType.COMMUNITY_REPORT:
        report = CommunityReport.objects.filter(pk=item.target_id).first()
        if report:
            report.status = (
                CommunityReport.Status.RESOLVED
                if next_status == ModerationQueueItem.Status.APPROVED
                else CommunityReport.Status.IGNORED
            )
            report.resolved_by = request.user
            report.resolved_at = timezone.now()
            report.save(update_fields=['status', 'resolved_by', 'resolved_at'])

    ModerationActionLog.objects.create(
        queue_item=item,
        actor=request.user,
        action=action,
        from_status=from_status,
        to_status=next_status,
        reason_text=reason_text,
    )
    item._action_rows = list(item.actions.select_related('actor').order_by('-created_at')[:10])
    return _api_ok({'meta': {'version': 'v1'}, 'item': _serialize_moderation_queue_item(item)})
