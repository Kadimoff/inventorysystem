"""Student portal REST API v2.

This module is intentionally isolated from the operator-facing v1 API.  It exposes
only public content and data owned by the authenticated student.
"""

import hashlib
import json
import re
import secrets
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.contrib.auth import authenticate
from django.contrib.auth.models import Group, User
from django.contrib.auth.password_validation import validate_password
from django.core import signing
from django.core.exceptions import ValidationError
from django.core.mail import send_mail
from django.core.validators import validate_email
from django.db import IntegrityError, transaction
from django.db.models import Count, F, Q, Sum, Value
from django.db.models.functions import Coalesce
from django.http import FileResponse, HttpResponse
from django.utils import timezone
from django.utils.text import slugify
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from PIL import Image, UnidentifiedImageError

from .api_errors import ApiV2Error, error_response
from .audit import log_action
from .client_ip import client_ip
from .models import (
    Category,
    DeviceAssignment,
    HomeSpotlight,
    Idea,
    IdeaStageHistory,
    IncubationProgram,
    InventoryBalance,
    NewsItem,
    Notification,
    PasswordResetChallenge,
    Product,
    ProductRequest,
    ProductRequestItem,
    ProgramApplication,
    RegistrationOtpChallenge,
    RegistrationRequest,
    Skill,
    Student,
    StudentApplication,
    StudentApplicationEvent,
    StudentSkill,
    StudentRole,
    Survey,
    SurveyAnswer,
    SurveyResponse,
    Team,
    TeamMembership,
    TeamRequest,
)
from .permissions import ROLE_STUDENT
from . import application_receipts
from . import mail_outbox
from . import student_applications as application_service
from . import reservations


JWT_AUTH = [JWTAuthentication]
REGISTRATION_SALT = 'warehouse.api-v2.registration'
MAX_UPLOADS = {'business_plan': 10 * 1024 * 1024, 'pitch_deck': 25 * 1024 * 1024}


def _ok(data=None, *, status=200, meta=None):
    payload = {'data': data}
    if meta is not None:
        payload['meta'] = meta
    return Response(payload, status=status)


def _error(code, message, *, status=400, fields=None):
    return error_response(code, message, status=status, fields=fields)


def _client_ip(request):
    return client_ip(request)


def _absolute_url(request, file_field):
    if not file_field:
        return ''
    try:
        return request.build_absolute_uri(file_field.url)
    except ValueError:
        return ''


def _student(user):
    if not user or not user.is_authenticated or user.is_staff or user.is_superuser:
        return None
    try:
        return user.student_profile
    except Student.DoesNotExist:
        return None


def _approved_student(request):
    student = _student(request.user)
    if not student:
        return None, _error('student_profile_required', 'Tələbə profili tapılmadı.', status=403)
    if student.account_status != Student.AccountStatus.APPROVED:
        return None, _error(
            'account_not_approved',
            'Bu əməliyyat üçün hesab root tərəfindən təsdiqlənməlidir.',
            status=403,
        )
    return student, None


def _int_query_param(request, name, default):
    raw = (request.query_params.get(name) or '').strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        # answered as a 400 in the v2 error shape by api_errors.exception_handler
        raise ApiV2Error(
            'validation_error',
            'limit və offset tam ədəd olmalıdır.',
            fields={name: ['Tam ədəd olmalıdır.']},
        ) from None


def _pagination(request, queryset):
    limit = max(1, min(_int_query_param(request, 'limit', 20), 100))
    offset = max(0, _int_query_param(request, 'offset', 0))
    total = queryset.count()
    return queryset[offset:offset + limit], {'limit': limit, 'offset': offset, 'total': total}


REGISTRATION_TEXT_LIMITS = {
    'first_name': 120,
    'last_name': 120,
    'father_name': 160,
    'student_card_number': 64,
    'email': 254,
}
# Optional student profile fields shared by registration and ``me/`` PATCH.
PROFILE_FIELD_LIMITS = {
    'phone': 40,
    'faculty': 160,
    'specialty': 180,
    'group_number': 80,
}
PHONE_RE = re.compile(r'^\+?[0-9][0-9\s\-()]{4,38}$')


def _length_errors(data, limits):
    errors = {}
    for field, limit in limits.items():
        value = data.get(field)
        if value is not None and len(str(value).strip()) > limit:
            errors[field] = [f'Maksimum {limit} simvol ola bilər.']
    return errors


def _clean_profile_fields(data):
    """Return ``(cleaned, errors)`` for the optional profile fields present in ``data``."""
    cleaned = {}
    errors = _length_errors(data, PROFILE_FIELD_LIMITS)
    for field in PROFILE_FIELD_LIMITS:
        if field not in data or field in errors:
            continue
        value = data.get(field)
        cleaned[field] = '' if value is None else str(value).strip()
    phone = cleaned.get('phone')
    if phone and not PHONE_RE.match(phone):
        errors['phone'] = ['Telefon nömrəsi yanlışdır (məs: +994501234567).']
    return cleaned, errors


def _bool_param(value):
    if isinstance(value, bool):
        return value
    return str(value or '').strip().lower() in {'1', 'true', 'yes', 'on'}


def _cookie_kwargs():
    return {
        'httponly': True,
        'secure': settings.API_V2_COOKIE_SECURE,
        'samesite': settings.API_V2_COOKIE_SAMESITE,
        'path': '/api/v2/auth/',
        'max_age': 7 * 24 * 60 * 60,
    }


def _set_auth_cookies(response, refresh):
    csrf_token = secrets.token_urlsafe(32)
    response.set_cookie(settings.API_V2_REFRESH_COOKIE_NAME, str(refresh), **_cookie_kwargs())
    response.set_cookie(
        settings.API_V2_CSRF_COOKIE_NAME,
        csrf_token,
        httponly=False,
        secure=settings.API_V2_COOKIE_SECURE,
        samesite=settings.API_V2_COOKIE_SAMESITE,
        path='/',
        domain=settings.API_V2_CSRF_COOKIE_DOMAIN,
        max_age=7 * 24 * 60 * 60,
    )


def _clear_auth_cookies(response):
    response.delete_cookie(settings.API_V2_REFRESH_COOKIE_NAME, path='/api/v2/auth/')
    response.delete_cookie(
        settings.API_V2_CSRF_COOKIE_NAME,
        path='/',
        domain=settings.API_V2_CSRF_COOKIE_DOMAIN,
    )


def _csrf_valid(request):
    cookie = request.COOKIES.get(settings.API_V2_CSRF_COOKIE_NAME, '')
    header = request.headers.get('X-CSRFToken', '')
    origin = (request.headers.get('Origin') or '').rstrip('/')
    allowed = {item.rstrip('/') for item in getattr(settings, 'API_CORS_ALLOWED_ORIGINS', [])}
    return bool(cookie and header and secrets.compare_digest(cookie, header) and (not origin or origin in allowed))


def _auth_payload(request, user, access):
    student = _student(user)
    return {
        'access_token': str(access),
        'token_type': 'Bearer',
        'expires_in': 900,
        'user': {
            'id': user.id,
            'username': user.username,
            'email': user.email,
            'full_name': student.full_name if student else user.get_full_name() or user.username,
            'account_status': student.account_status if student else '',
            'avatar_url': _absolute_url(request, student.photo) if student else '',
        },
    }


def _issue_auth(request, user, *, status=200):
    refresh = RefreshToken.for_user(user)
    response = _ok(_auth_payload(request, user, refresh.access_token), status=status)
    _set_auth_cookies(response, refresh)
    return response


def _serialize_news(request, item, *, detail=False):
    return {
        'id': item.id,
        'slug': item.slug,
        'title': item.title,
        'summary': item.summary,
        'content': item.content if detail else '',
        'content_type': item.content_type,
        'category': item.category.name if item.category else '',
        'cover_url': _absolute_url(request, item.cover),
        'event_date': item.event_date.isoformat() if item.event_date else None,
        'event_location': item.event_location,
        'event_status': item.event_status,
        'published_at': item.published_at.isoformat() if item.published_at else None,
    }


def _own_applications(student, programs):
    """``{program_id: application}`` of the student's own applications, in one query."""
    rows = ProgramApplication.objects.filter(student=student, program__in=[p.id for p in programs])
    return {row.program_id: row for row in rows}


def _serialize_program(request, program, student=None, *, own_applications=None):
    if own_applications is not None:
        own = own_applications.get(program.id)
    else:
        own = program.applications.filter(student=student).first() if student else None
    return {
        'id': program.id,
        'slug': program.slug,
        'name': program.name,
        'summary': program.summary,
        'description': program.description,
        'cover_url': _absolute_url(request, program.cover),
        'eligibility': program.eligibility,
        'format': program.format,
        'location': program.location,
        'start_date': program.start_date.isoformat() if program.start_date else None,
        'end_date': program.end_date.isoformat() if program.end_date else None,
        'application_deadline': program.application_deadline.isoformat() if program.application_deadline else None,
        'status': program.status,
        'application_open': program.status == IncubationProgram.Status.ACTIVE and (
            not program.application_deadline or program.application_deadline >= timezone.now()
        ),
        'own_application_status': own.status if own else None,
        'own_application_id': own.id if own else None,
    }


def _serialize_profile(request, student, *, private=True):
    memberships = student.team_memberships.filter(is_active=True).select_related('team', 'role')
    payload = {
        'id': student.id,
        'full_name': student.full_name,
        'faculty': student.faculty,
        'specialty': student.specialty,
        'group_number': student.group_number,
        'bio': student.bio,
        'avatar_url': _absolute_url(request, student.photo),
        'skills': [
            {'id': row.skill_id, 'name': row.skill.name, 'level': row.level}
            for row in student.skills.select_related('skill').all()
        ],
        'teams': [
            {
                'id': row.team_id,
                'name': row.team.name,
                'role': row.role.name if row.role else '',
                'is_primary': row.is_primary,
            }
            for row in memberships
        ],
    }
    if private:
        payload.update({
            'father_name': student.father_name,
            'student_card_number': student.student_card_number,
            'email': student.email,
            'phone': student.phone,
            'account_status': student.account_status,
        })
    return payload


def _serialize_team(request, team, *, detail=False):
    memberships = team.memberships.filter(is_active=True).select_related('student', 'role')
    data = {
        'id': team.id,
        'name': team.name,
        'startup_names': team.startup_names,
        'tagline': team.tagline,
        'description': team.description,
        'industry': team.industry,
        'development_stage': team.development_stage,
        'category': team.category.name if team.category else '',
        'logo_url': _absolute_url(request, team.logo),
        'color_hex': team.color_hex,
        'is_active': team.is_active,
        'member_count': (
            team.active_member_count if hasattr(team, 'active_member_count') else memberships.count()
        ),
    }
    if detail:
        data['members'] = [
            {
                'id': row.student_id,
                'full_name': row.student.full_name,
                'avatar_url': _absolute_url(request, row.student.photo),
                'faculty': row.student.faculty,
                'specialty': row.student.specialty,
                'role': row.role.name if row.role else '',
                'responsibilities': row.responsibilities,
                'skills': [skill.skill.name for skill in row.student.skills.select_related('skill').all()],
            }
            for row in memberships
        ]
        data['devices'] = [
            {
                'id': row.id,
                'product_name': row.product_name,
                'inventory_code': row.product.inventory_code if row.product else '',
                'quantity': float(row.quantity),
                'status': row.status,
                'assigned_at': row.assigned_at.isoformat(),
            }
            for row in team.assignments.select_related('product').order_by('-assigned_at')
        ]
        data['ideas'] = [
            {'id': idea.id, 'title': idea.title, 'status': idea.status, 'score': idea.score}
            for idea in team.ideas.exclude(status=Idea.Status.DRAFT).order_by('-created_at')
        ]
    return data


@api_view(['GET'])
@authentication_classes([])
@permission_classes([AllowAny])
def health(request):
    return _ok({'status': 'ok', 'version': 'v2'})


@api_view(['GET'])
@authentication_classes([])
@permission_classes([AllowAny])
def public_bootstrap(request):
    spotlight = HomeSpotlight.objects.filter(is_active=True).order_by('-updated_at').first()
    news = NewsItem.objects.filter(
        is_published=True, content_type=NewsItem.ContentType.NEWS,
    ).select_related('category')[:4]
    events = NewsItem.objects.filter(
        is_published=True, content_type=NewsItem.ContentType.EVENT,
    ).select_related('category')[:4]
    # Same ordering as the news/events lists: pinned (priority) first, then newest.
    announcements = NewsItem.objects.filter(
        is_published=True, content_type=NewsItem.ContentType.ANNOUNCEMENT,
    ).select_related('category')[:5]
    programs = IncubationProgram.objects.filter(status=IncubationProgram.Status.ACTIVE)[:6]
    return _ok({
        'spotlight': {
            'eyebrow': spotlight.eyebrow,
            'title': spotlight.title,
            'summary': spotlight.summary,
            'content': spotlight.content,
            'media_url': _absolute_url(request, spotlight.media),
            'link_url': spotlight.link_url,
            'link_label': spotlight.link_label or ('Ətraflı' if spotlight.link_url else ''),
        } if spotlight else None,
        'news': [_serialize_news(request, row) for row in news],
        'events': [_serialize_news(request, row) for row in events],
        'announcements': [_serialize_news(request, row) for row in announcements],
        'programs': [_serialize_program(request, row) for row in programs],
    })


@api_view(['GET'])
@authentication_classes([])
@permission_classes([AllowAny])
def public_news(request, content_type):
    qs = NewsItem.objects.filter(is_published=True, content_type=content_type).select_related('category')
    q = (request.query_params.get('q') or '').strip()
    if q:
        qs = qs.filter(Q(title__icontains=q) | Q(summary__icontains=q) | Q(content__icontains=q))
    rows, meta = _pagination(request, qs)
    return _ok([_serialize_news(request, row) for row in rows], meta=meta)


@api_view(['GET'])
@authentication_classes([])
@permission_classes([AllowAny])
def public_news_detail(request, content_type, slug):
    item = NewsItem.objects.filter(is_published=True, content_type=content_type, slug=slug).select_related('category').first()
    if not item:
        return _error('not_found', 'Məzmun tapılmadı.', status=404)
    return _ok(_serialize_news(request, item, detail=True))


@api_view(['GET'])
@authentication_classes([])
@permission_classes([AllowAny])
def public_programs(request):
    qs = IncubationProgram.objects.exclude(status=IncubationProgram.Status.DRAFT)
    rows, meta = _pagination(request, qs)
    return _ok([_serialize_program(request, row) for row in rows], meta=meta)


@api_view(['GET'])
@authentication_classes([])
@permission_classes([AllowAny])
def public_program_detail(request, slug):
    program = IncubationProgram.objects.exclude(status=IncubationProgram.Status.DRAFT).filter(slug=slug).first()
    if not program:
        return _error('not_found', 'Proqram tapılmadı.', status=404)
    return _ok(_serialize_program(request, program))


@api_view(['POST'])
@authentication_classes([])
@permission_classes([AllowAny])
def register_otp_request(request):
    data = request.data
    required = ['first_name', 'last_name', 'father_name', 'student_card_number', 'email']
    missing = {field: ['Bu sahə mütləqdir.'] for field in required if not str(data.get(field, '')).strip()}
    if missing:
        return _error('validation_error', 'Məlumatları tam daxil edin.', fields=missing)
    email = str(data['email']).strip().lower()
    card = str(data['student_card_number']).strip()
    try:
        validate_email(email)
    except ValidationError:
        return _error('validation_error', 'Email formatı yanlışdır.', fields={'email': ['Email formatı yanlışdır.']})
    length_errors = _length_errors(data, REGISTRATION_TEXT_LIMITS)
    if length_errors:
        return _error('validation_error', 'Məlumatların uzunluğu limiti keçir.', fields=length_errors)
    profile_extra, profile_errors = _clean_profile_fields(data)
    if profile_errors:
        return _error('validation_error', 'Profil məlumatları yanlışdır.', fields=profile_errors)
    if User.objects.filter(email__iexact=email).exists():
        return _error('duplicate_email', 'Bu email artıq istifadə olunur.', status=409)
    existing_student = Student.objects.filter(student_card_number__iexact=card).first()
    if existing_student and not (existing_student.user_id is None and existing_student.email.lower() == email):
        return _error('duplicate_student_card', 'Bu tələbə bileti artıq istifadə olunur.', status=409)
    now = timezone.now()
    recent = RegistrationOtpChallenge.objects.filter(
        email__iexact=email, student_card_number__iexact=card, is_used=False, expires_at__gt=now,
    ).order_by('-created_at').first()
    if recent and (now - recent.created_at).total_seconds() < settings.API_REGISTER_OTP_COOLDOWN_SECONDS:
        return _error('otp_cooldown', 'Yeni kod üçün bir qədər gözləyin.', status=429)
    otp = f'{secrets.randbelow(1_000_000):06d}'
    challenge = RegistrationOtpChallenge.objects.create(
        first_name=str(data['first_name']).strip(), last_name=str(data['last_name']).strip(),
        father_name=str(data['father_name']).strip(), email=email, student_card_number=card,
        phone=profile_extra.get('phone', ''), faculty=profile_extra.get('faculty', ''),
        specialty=profile_extra.get('specialty', ''), group_number=profile_extra.get('group_number', ''),
        otp_hash=hashlib.sha256(f'{settings.SECRET_KEY}:{otp}'.encode()).hexdigest(),
        expires_at=now + timedelta(seconds=settings.API_REGISTER_OTP_TTL_SECONDS), ip_address=_client_ip(request),
    )
    try:
        send_mail('Innovation Hub qeydiyyat kodu', f'Təsdiq kodunuz: {otp}\nKod qısa müddət etibarlıdır.', settings.DEFAULT_FROM_EMAIL, [email])
    except Exception:
        if not settings.DEBUG:
            challenge.delete()
            return _error('email_send_failed', 'Təsdiq emaili göndərilmədi.', status=503)
        payload = {
            'challenge_id': challenge.id,
            'expires_at': challenge.expires_at.isoformat(),
            'debug_otp': otp,
            'email_delivery': 'debug_fallback',
        }
        return _ok(payload, status=201)
    payload = {'challenge_id': challenge.id, 'expires_at': challenge.expires_at.isoformat()}
    if settings.DEBUG:
        payload['debug_otp'] = otp
    return _ok(payload, status=201)


@api_view(['POST'])
@authentication_classes([])
@permission_classes([AllowAny])
def register_otp_verify(request):
    challenge = RegistrationOtpChallenge.objects.filter(pk=request.data.get('challenge_id')).first()
    if not challenge:
        return _error('otp_not_found', 'Təsdiq sorğusu tapılmadı.', status=404)
    if challenge.is_used or challenge.verified_at:
        return _error('otp_already_used', 'Bu kod artıq istifadə olunub.')
    if challenge.expires_at <= timezone.now():
        return _error('otp_expired', 'Kodun müddəti bitib.')
    # Each guess spends an attempt in one conditional UPDATE before the code is
    # compared, so parallel guesses cannot read the same count and all get through.
    spent = RegistrationOtpChallenge.objects.filter(
        pk=challenge.pk, attempts__lt=settings.API_REGISTER_OTP_MAX_ATTEMPTS,
        is_used=False, verified_at__isnull=True,
    ).update(attempts=F('attempts') + 1)
    if not spent:
        return _error('otp_attempts_exceeded', 'Cəhd limiti dolub.', status=429)
    otp_hash = hashlib.sha256(f"{settings.SECRET_KEY}:{str(request.data.get('otp', '')).strip()}".encode()).hexdigest()
    if not secrets.compare_digest(challenge.otp_hash, otp_hash):
        return _error('otp_invalid', 'Təsdiq kodu yanlışdır.')
    verified = RegistrationOtpChallenge.objects.filter(
        pk=challenge.pk, is_used=False, verified_at__isnull=True,
    ).update(verified_at=timezone.now())
    if not verified:
        return _error('otp_already_used', 'Bu kod artıq istifadə olunub.')
    token = signing.dumps({'challenge_id': challenge.id}, salt=REGISTRATION_SALT, compress=True)
    return _ok({'registration_token': token, 'expires_in': 600})


@api_view(['POST'])
@authentication_classes([])
@permission_classes([AllowAny])
@transaction.atomic
def register_complete(request):
    token = str(request.data.get('registration_token', ''))
    try:
        signed = signing.loads(token, salt=REGISTRATION_SALT, max_age=600)
    except signing.BadSignature:
        return _error('registration_token_invalid', 'Qeydiyyat tokeni etibarsızdır.')
    challenge = RegistrationOtpChallenge.objects.select_for_update().filter(pk=signed.get('challenge_id')).first()
    if not challenge or not challenge.verified_at or challenge.is_used:
        return _error('registration_token_used', 'Qeydiyyat tokeni artıq istifadə olunub.')
    password = str(request.data.get('password', ''))
    if password != str(request.data.get('password_confirm', '')):
        return _error('validation_error', 'Şifrələr uyğun deyil.', fields={'password_confirm': ['Şifrələr uyğun deyil.']})
    try:
        validate_password(password)
    except ValidationError as exc:
        return _error('validation_error', 'Şifrə təhlükəsizlik tələblərinə uyğun deyil.', fields={'password': list(exc.messages)})
    if User.objects.filter(email__iexact=challenge.email).exists():
        return _error('duplicate_email', 'Bu email artıq istifadə olunur.', status=409)
    with transaction.atomic():
        username_base = slugify(challenge.student_card_number) or 'student'
        username = username_base
        n = 1
        while User.objects.filter(username=username).exists():
            n += 1
            username = f'{username_base}-{n}'
        user = User.objects.create_user(
            username=username, email=challenge.email, password=password,
            first_name=challenge.first_name, last_name=challenge.last_name,
        )
        group, _ = Group.objects.get_or_create(name=ROLE_STUDENT)
        user.groups.add(group)
        student = Student.objects.filter(
            student_card_number__iexact=challenge.student_card_number,
            email__iexact=challenge.email,
            user__isnull=True,
        ).first()
        profile_extra = {
            field: getattr(challenge, field)
            for field in PROFILE_FIELD_LIMITS
            if getattr(challenge, field)
        }
        if student:
            student.user = user
            student.full_name = f'{challenge.first_name} {challenge.last_name}'.strip()
            student.father_name = challenge.father_name
            student.account_status = Student.AccountStatus.PENDING
            student.is_active = True
            # Only overwrite operator-entered profile data when the student supplied a value.
            for field, value in profile_extra.items():
                setattr(student, field, value)
            student.save(update_fields=[
                'user', 'full_name', 'father_name', 'account_status', 'is_active', *profile_extra.keys(),
            ])
        else:
            student = Student.objects.create(
                user=user, full_name=f'{challenge.first_name} {challenge.last_name}'.strip(),
                father_name=challenge.father_name, student_card_number=challenge.student_card_number,
                email=challenge.email, account_status=Student.AccountStatus.PENDING,
                **profile_extra,
            )
        RegistrationRequest.objects.create(
            first_name=challenge.first_name, last_name=challenge.last_name,
            father_name=challenge.father_name, email=challenge.email,
            student_card_number=challenge.student_card_number,
            phone=challenge.phone, faculty=challenge.faculty,
            specialty=challenge.specialty, group_number=challenge.group_number,
            status=RegistrationRequest.Status.PENDING, note='Portal API v2 qeydiyyatı',
            created_user=user, student=student,
        )
        challenge.is_used = True
        challenge.save(update_fields=['is_used'])
    return _issue_auth(request, user, status=201)


@api_view(['POST'])
@authentication_classes([])
@permission_classes([AllowAny])
def login(request):
    identifier = str(request.data.get('identifier', '')).strip()
    password = str(request.data.get('password', ''))
    user = User.objects.filter(Q(username__iexact=identifier) | Q(email__iexact=identifier)).first()
    if not user:
        student = Student.objects.filter(student_card_number__iexact=identifier).select_related('user').first()
        user = student.user if student else None
    # Unknown identifiers still go through authenticate(): Django's ModelBackend then
    # hashes the password once anyway, so the response time does not reveal accounts.
    authenticated = authenticate(request, username=user.username if user else identifier, password=password)
    if not authenticated or authenticated.is_staff or authenticated.is_superuser or not _student(authenticated):
        return _error('authentication_failed', 'Giriş məlumatları yanlışdır.', status=401)
    return _issue_auth(request, authenticated)


@api_view(['POST'])
@authentication_classes([])
@permission_classes([AllowAny])
def refresh(request):
    if not _csrf_valid(request):
        return _error('csrf_failed', 'Sorğunun təhlükəsizlik yoxlaması uğursuz oldu.', status=403)
    raw = request.COOKIES.get(settings.API_V2_REFRESH_COOKIE_NAME)
    if not raw:
        return _error('refresh_required', 'Refresh sessiyası tapılmadı.', status=401)
    try:
        old = RefreshToken(raw)
        user = User.objects.filter(pk=old.get('user_id'), is_active=True).first()
        if not user or user.is_staff or user.is_superuser or not _student(user):
            raise TokenError('invalid user')
        old.blacklist()
        return _issue_auth(request, user)
    except TokenError:
        response = _error('refresh_invalid', 'Sessiyanın müddəti bitib.', status=401)
        _clear_auth_cookies(response)
        return response


@api_view(['POST'])
@authentication_classes([])
@permission_classes([AllowAny])
def logout(request):
    if not _csrf_valid(request):
        return _error('csrf_failed', 'Sorğunun təhlükəsizlik yoxlaması uğursuz oldu.', status=403)
    raw = request.COOKIES.get(settings.API_V2_REFRESH_COOKIE_NAME)
    if raw:
        try:
            RefreshToken(raw).blacklist()
        except TokenError:
            pass
    response = _ok({'logged_out': True})
    _clear_auth_cookies(response)
    return response


@api_view(['POST'])
@authentication_classes([])
@permission_classes([AllowAny])
def password_forgot(request):
    identifier = str(request.data.get('identifier', '')).strip()
    payload = {'message': 'Hesab mövcuddursa, şifrə yeniləmə linki emailə göndərildi.'}
    user = User.objects.filter(Q(email__iexact=identifier) | Q(username__iexact=identifier)).first()
    if not user:
        student = Student.objects.filter(student_card_number__iexact=identifier).select_related('user').first()
        user = student.user if student else None
    if not (user and _student(user) and user.email):
        return _ok(payload, status=202)
    now = timezone.now()
    cooldown = timedelta(seconds=settings.API_V2_PASSWORD_RESET_COOLDOWN_SECONDS)
    with transaction.atomic():
        # one link per user per cooldown: repeated requests must not flood the inbox
        User.objects.select_for_update().filter(pk=user.pk).first()
        if PasswordResetChallenge.objects.filter(user=user, created_at__gt=now - cooldown).exists():
            return _ok(payload, status=202)
        raw = secrets.token_urlsafe(48)
        PasswordResetChallenge.objects.create(
            user=user, token_hash=hashlib.sha256(raw.encode()).hexdigest(),
            expires_at=now + timedelta(seconds=settings.API_V2_PASSWORD_RESET_TTL_SECONDS),
            requested_ip=_client_ip(request),
        )
    url = f'{settings.FRONTEND_PUBLIC_URL}/reset-password?token={raw}'
    recipient = user.email

    def send():
        send_mail(
            'Innovation Hub şifrə yeniləmə',
            f'Şifrənizi yeniləmək üçün link:\n{url}\n\nLink 30 dəqiqə və yalnız bir istifadə üçün etibarlıdır.',
            settings.DEFAULT_FROM_EMAIL, [recipient],
        )

    if settings.DEBUG:
        # local development: show the link (the SMTP account may not work there)
        try:
            send()
        except Exception:
            payload['email_delivery'] = 'debug_fallback'
        payload['debug_reset_url'] = url
    else:
        # sent after the response's transaction, off the request thread: the
        # answer and its timing do not reveal whether the account exists
        mail_outbox.after_commit(send)
    return _ok(payload, status=202)


def _blacklist_user_tokens(user):
    from rest_framework_simplejwt.token_blacklist.models import OutstandingToken, BlacklistedToken
    for outstanding in OutstandingToken.objects.filter(user=user):
        BlacklistedToken.objects.get_or_create(token=outstanding)


@api_view(['POST'])
@authentication_classes([])
@permission_classes([AllowAny])
def password_reset(request):
    raw = str(request.data.get('token', ''))
    token_hash = hashlib.sha256(raw.encode()).hexdigest()
    challenge = PasswordResetChallenge.objects.select_related('user').filter(
        token_hash=token_hash, used_at__isnull=True, expires_at__gt=timezone.now(),
    ).first()
    if not challenge:
        return _error('reset_token_invalid', 'Şifrə yeniləmə linki etibarsızdır və ya müddəti bitib.')
    password = str(request.data.get('password', ''))
    if password != str(request.data.get('password_confirm', '')):
        return _error('validation_error', 'Şifrələr uyğun deyil.', fields={'password_confirm': ['Şifrələr uyğun deyil.']})
    try:
        validate_password(password, challenge.user)
    except ValidationError as exc:
        return _error('validation_error', 'Şifrə təhlükəsizlik tələblərinə uyğun deyil.', fields={'password': list(exc.messages)})
    with transaction.atomic():
        # spend the link first, under a row lock: of parallel requests with one
        # link, exactly one sets the password
        spent = PasswordResetChallenge.objects.filter(
            pk=challenge.pk, used_at__isnull=True, expires_at__gt=timezone.now(),
        ).update(used_at=timezone.now())
        if not spent:
            return _error('reset_token_invalid', 'Şifrə yeniləmə linki etibarsızdır və ya müddəti bitib.')
        challenge.user.set_password(password)
        challenge.user.save(update_fields=['password'])
        PasswordResetChallenge.objects.filter(user=challenge.user, used_at__isnull=True).exclude(pk=challenge.pk).delete()
        _blacklist_user_tokens(challenge.user)
    send_mail('Innovation Hub şifrəniz yeniləndi', 'Hesabınızın şifrəsi uğurla yeniləndi.', settings.DEFAULT_FROM_EMAIL, [challenge.user.email], fail_silently=True)
    return _ok({'password_reset': True})


@api_view(['POST'])
@authentication_classes(JWT_AUTH)
@permission_classes([IsAuthenticated])
def password_change(request):
    student, error = _approved_student(request)
    if error:
        return error
    if not request.user.check_password(str(request.data.get('current_password', ''))):
        return _error('current_password_invalid', 'Cari şifrə yanlışdır.', fields={'current_password': ['Cari şifrə yanlışdır.']})
    password = str(request.data.get('password', ''))
    if password != str(request.data.get('password_confirm', '')):
        return _error('validation_error', 'Şifrələr uyğun deyil.')
    try:
        validate_password(password, request.user)
    except ValidationError as exc:
        return _error('validation_error', 'Yeni şifrə uyğun deyil.', fields={'password': list(exc.messages)})
    request.user.set_password(password)
    request.user.save(update_fields=['password'])
    _blacklist_user_tokens(request.user)
    return _ok({'password_changed': True})


@api_view(['GET', 'PATCH'])
@authentication_classes(JWT_AUTH)
@permission_classes([IsAuthenticated])
def me(request):
    student = _student(request.user)
    if not student:
        return _error('student_profile_required', 'Tələbə profili tapılmadı.', status=403)
    if request.method == 'PATCH':
        profile_fields, profile_errors = _clean_profile_fields(request.data)
        if profile_errors:
            return _error('validation_error', 'Profil məlumatları yanlışdır.', fields=profile_errors)
        for field, value in profile_fields.items():
            setattr(student, field, value)
        if 'bio' in request.data:
            student.bio = str(request.data.get('bio') or '').strip()
        if 'avatar' in request.FILES:
            upload = request.FILES['avatar']
            allowed_images = {'image/jpeg', 'image/png', 'image/webp'}
            if upload.size > 5 * 1024 * 1024 or upload.content_type not in allowed_images:
                return _error('invalid_upload', 'Şəkil JPG, PNG və ya WebP, maksimum 5 MB olmalıdır.')
            try:
                image = Image.open(upload)
                image.verify()
                if image.format not in {'JPEG', 'PNG', 'WEBP'}:
                    raise UnidentifiedImageError
                upload.seek(0)
            except (UnidentifiedImageError, OSError, SyntaxError):
                return _error('invalid_upload', 'Şəkil faylının məzmunu etibarsızdır.')
            student.photo = upload
        student.save()
        log_action(request.user, 'portal.profile.update', student, request=request)
    return _ok(_serialize_profile(request, student))


@api_view(['PUT'])
@authentication_classes(JWT_AUTH)
@permission_classes([IsAuthenticated])
def me_skills(request):
    student, error = _approved_student(request)
    if error:
        return error
    rows = request.data.get('skills')
    if not isinstance(rows, list):
        return _error('validation_error', 'skills siyahı olmalıdır.')
    valid_levels = {value for value, _ in StudentSkill.Level.choices}
    with transaction.atomic():
        student.skills.all().delete()
        for row in rows[:30]:
            name = str(row.get('name', '')).strip()
            level = str(row.get('level', StudentSkill.Level.INTERMEDIATE))
            if not name or level not in valid_levels:
                continue
            skill, _ = Skill.objects.get_or_create(name=name)
            StudentSkill.objects.create(student=student, skill=skill, level=level)
    return _ok(_serialize_profile(request, student))


@api_view(['GET'])
@authentication_classes(JWT_AUTH)
@permission_classes([IsAuthenticated])
def me_pdf(request):
    student, error = _approved_student(request)
    if error:
        return error
    from .views import _student_pdf_response
    return _student_pdf_response(student=student)


@api_view(['GET'])
@authentication_classes(JWT_AUTH)
@permission_classes([IsAuthenticated])
def dashboard(request):
    student, error = _approved_student(request)
    if error:
        return error
    memberships = student.team_memberships.filter(is_active=True)
    team_ids = memberships.values_list('team_id', flat=True)
    ideas = Idea.objects.filter(Q(owner=student) | Q(team_id__in=team_ids)).distinct()
    notifications = Notification.objects.filter(recipient=request.user)
    activities = [
        {
            'id': row.id, 'type': row.notification_type or 'info',
            'title': row.title or row.message, 'message': row.message,
            'action_url': row.action_url, 'created_at': row.created_at.isoformat(),
        }
        for row in notifications[:6]
    ]
    return _ok({
        'stats': {
            'teams': memberships.count(), 'active_ideas': ideas.exclude(status=Idea.Status.COMPLETED).count(),
            'unread_notifications': notifications.filter(is_read=False).count(),
            'pending_applications': student.program_applications.filter(status=ProgramApplication.Status.PENDING).count(),
        },
        'recent_activity': activities,
    })


@api_view(['GET'])
@authentication_classes(JWT_AUTH)
@permission_classes([IsAuthenticated])
def teams(request):
    student, error = _approved_student(request)
    if error:
        return error
    qs = Team.objects.filter(is_active=True).select_related('category').annotate(
        active_member_count=Count('memberships', filter=Q(memberships__is_active=True)),
    )
    q = (request.query_params.get('q') or '').strip()
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(description__icontains=q) | Q(industry__icontains=q))
    rows, meta = _pagination(request, qs)
    own = set(student.team_memberships.filter(is_active=True).values_list('team_id', flat=True))
    data = []
    for row in rows:
        item = _serialize_team(request, row)
        item['is_member'] = row.id in own
        data.append(item)
    return _ok(data, meta=meta)


@api_view(['GET'])
@authentication_classes(JWT_AUTH)
@permission_classes([IsAuthenticated])
def team_detail(request, pk):
    student, error = _approved_student(request)
    if error:
        return error
    team = Team.objects.filter(pk=pk, is_active=True).select_related('category').first()
    if not team:
        return _error('not_found', 'Komanda tapılmadı.', status=404)
    return _ok(_serialize_team(request, team, detail=True))


@api_view(['GET', 'POST'])
@authentication_classes(JWT_AUTH)
@permission_classes([IsAuthenticated])
def team_requests(request):
    student, error = _approved_student(request)
    if error:
        return error
    if request.method == 'POST':
        name = str(request.data.get('name', '')).strip()
        if not name:
            return _error('validation_error', 'Komanda adı mütləqdir.', fields={'name': ['Bu sahə mütləqdir.']})
        row = TeamRequest.objects.create(
            name=name, startup_names=str(request.data.get('startup_names', '')).strip(),
            description=str(request.data.get('description', '')).strip(), requested_by=request.user,
            student_names=request.data.get('student_names') if isinstance(request.data.get('student_names'), list) else [],
        )
        return _ok({'id': row.id, 'status': row.status}, status=201)
    qs = TeamRequest.objects.filter(requested_by=request.user)
    rows, meta = _pagination(request, qs)
    return _ok([{
        'id': row.id, 'name': row.name, 'description': row.description, 'status': row.status,
        'review_note': row.review_note, 'created_at': row.created_at.isoformat(),
    } for row in rows], meta=meta)


def _serialize_idea(idea):
    return {
        'id': idea.id, 'title': idea.title, 'description': idea.description, 'problem': idea.problem,
        'solution': idea.solution, 'target_audience': idea.target_audience,
        'value_proposition': idea.value_proposition, 'tags': idea.tags, 'priority': idea.priority,
        'score': idea.score, 'status': idea.status, 'team': {'id': idea.team_id, 'name': idea.team.name} if idea.team else None,
        'owner_id': idea.owner_id, 'created_at': idea.created_at.isoformat(),
    }


@api_view(['GET', 'POST'])
@authentication_classes(JWT_AUTH)
@permission_classes([IsAuthenticated])
def ideas(request):
    student, error = _approved_student(request)
    if error:
        return error
    if request.method == 'POST':
        title = str(request.data.get('title', '')).strip()
        if not title:
            return _error('validation_error', 'İdeya başlığı mütləqdir.', fields={'title': ['Bu sahə mütləqdir.']})
        team = None
        if request.data.get('team_id'):
            team = Team.objects.filter(pk=request.data.get('team_id'), memberships__student=student, memberships__is_active=True).first()
            if not team:
                return _error('invalid_team', 'Yalnız üzv olduğunuz komandanı seçə bilərsiniz.')
        idea = Idea.objects.create(
            title=title, description=str(request.data.get('description', '')).strip(),
            problem=str(request.data.get('problem', '')).strip(), solution=str(request.data.get('solution', '')).strip(),
            target_audience=str(request.data.get('target_audience', '')).strip(),
            value_proposition=str(request.data.get('value_proposition', '')).strip(),
            tags=str(request.data.get('tags', '')).strip(), team=team, owner=student, status=Idea.Status.DRAFT,
        )
        return _ok(_serialize_idea(idea), status=201)
    qs = Idea.objects.select_related('team').filter(Q(owner=student) | ~Q(status=Idea.Status.DRAFT)).distinct()
    rows, meta = _pagination(request, qs)
    return _ok([_serialize_idea(row) for row in rows], meta=meta)


@api_view(['GET', 'PATCH', 'DELETE'])
@authentication_classes(JWT_AUTH)
@permission_classes([IsAuthenticated])
def idea_detail(request, pk):
    student, error = _approved_student(request)
    if error:
        return error
    idea = Idea.objects.select_related('team').filter(pk=pk).first()
    if not idea or (idea.status == Idea.Status.DRAFT and idea.owner_id != student.id):
        return _error('not_found', 'İdeya tapılmadı.', status=404)
    if request.method in {'PATCH', 'DELETE'} and (idea.owner_id != student.id or idea.status != Idea.Status.DRAFT):
        return _error('draft_only', 'Yalnız öz qaralama ideyanızı dəyişə bilərsiniz.', status=403)
    if request.method == 'DELETE':
        idea.delete()
        return _ok({'deleted': True})
    if request.method == 'PATCH':
        for field in ['title', 'description', 'problem', 'solution', 'target_audience', 'value_proposition', 'tags']:
            if field in request.data:
                setattr(idea, field, str(request.data.get(field, '')).strip())
        idea.save()
    return _ok(_serialize_idea(idea))


@api_view(['POST'])
@authentication_classes(JWT_AUTH)
@permission_classes([IsAuthenticated])
def idea_submit(request, pk):
    student, error = _approved_student(request)
    if error:
        return error
    idea = Idea.objects.filter(pk=pk, owner=student, status=Idea.Status.DRAFT).first()
    if not idea:
        return _error('not_found', 'Təqdim edilə bilən qaralama tapılmadı.', status=404)
    if not idea.problem or not idea.solution:
        return _error('incomplete_idea', 'Problem və həll sahələrini doldurun.')
    IdeaStageHistory.objects.create(idea=idea, from_status=idea.status, to_status=Idea.Status.VALIDATION, changed_by=request.user)
    idea.status = Idea.Status.VALIDATION
    idea.save(update_fields=['status'])
    return _ok(_serialize_idea(idea))


def _availability(product):
    total = getattr(product, 'stock_total', None)
    if total is None:
        total = product.balances.aggregate(total=Sum('quantity'))['total']
    total = total or 0
    if total <= 0:
        return 'unavailable'
    if product.min_stock and total <= product.min_stock:
        return 'limited'
    return 'available'


@api_view(['GET'])
@authentication_classes(JWT_AUTH)
@permission_classes([IsAuthenticated])
def categories(request):
    student, error = _approved_student(request)
    if error:
        return error
    return _ok([{'id': row.id, 'name': row.name} for row in Category.objects.order_by('name')])


@api_view(['GET'])
@authentication_classes(JWT_AUTH)
@permission_classes([IsAuthenticated])
def products(request):
    student, error = _approved_student(request)
    if error:
        return error
    qs = Product.objects.filter(is_active=True).select_related('category').annotate(
        stock_total=Coalesce(Sum('balances__quantity'), Value(Decimal('0'))),
    )
    q = (request.query_params.get('q') or '').strip()
    if q:
        query = Q(name__icontains=q) | Q(sku__icontains=q)
        normalized_code = q.lower().removeprefix('i-')
        if normalized_code.isdigit():
            query |= Q(inventory_number=int(normalized_code))
        qs = qs.filter(query)
    if request.query_params.get('category_id'):
        qs = qs.filter(category_id=request.query_params['category_id'])
    rows, meta = _pagination(request, qs)
    return _ok([{
        'id': row.id, 'inventory_code': row.inventory_code, 'name': row.name,
        'description': row.description, 'category': row.category.name if row.category else '',
        'tracking_mode': row.tracking_mode, 'unit': row.unit, 'image_url': _absolute_url(request, row.image),
        'availability': _availability(row),
    } for row in rows], meta=meta)


@api_view(['GET'])
@authentication_classes(JWT_AUTH)
@permission_classes([IsAuthenticated])
def product_detail(request, code):
    student, error = _approved_student(request)
    if error:
        return error
    try:
        number = int(code.lower().replace('i-', ''))
    except ValueError:
        return _error('not_found', 'Məhsul tapılmadı.', status=404)
    row = Product.objects.filter(inventory_number=number, is_active=True).select_related('category').prefetch_related('balances').first()
    if not row:
        return _error('not_found', 'Məhsul tapılmadı.', status=404)
    return _ok({
        'id': row.id, 'inventory_code': row.inventory_code, 'name': row.name, 'description': row.description,
        'category': row.category.name if row.category else '', 'tracking_mode': row.tracking_mode,
        'unit': row.unit, 'image_url': _absolute_url(request, row.image), 'availability': _availability(row),
    })


def _serialize_product_request(row):
    return {
        'id': row.id, 'status': row.status, 'note': row.note, 'review_note': row.review_note,
        'requested_duration': row.requested_duration,
        'team': {'id': row.team_id, 'name': row.team.name} if row.team else None,
        'created_at': row.created_at.isoformat(),
        'items': [{'product_id': item.product_id, 'name': item.product_name, 'quantity': item.quantity} for item in row.items.all()],
    }


@api_view(['GET', 'POST'])
@authentication_classes(JWT_AUTH)
@permission_classes([IsAuthenticated])
def product_requests(request):
    student, error = _approved_student(request)
    if error:
        return error
    if request.method == 'POST':
        items = request.data.get('items')
        if not isinstance(items, list) or not items:
            return _error('validation_error', 'Ən az bir məhsul seçin.')
        team = None
        if request.data.get('team_id'):
            team = Team.objects.filter(pk=request.data.get('team_id'), memberships__student=student, memberships__is_active=True).first()
            if not team:
                return _error('invalid_team', 'Yalnız üzv olduğunuz komandanı seçə bilərsiniz.')
        duration = str(request.data.get('requested_duration', ProductRequest.RequestedDuration.SHORT))
        if duration not in dict(ProductRequest.RequestedDuration.choices):
            return _error('validation_error', 'Sorğu müddəti yanlışdır.')
        normalized = []
        for item in items:
            product = Product.objects.filter(pk=item.get('product_id'), is_active=True).first()
            try:
                quantity = int(item.get('quantity', 0))
            except (TypeError, ValueError):
                quantity = 0
            if not product or quantity < 1:
                return _error('validation_error', 'Məhsul və miqdar yanlışdır.')
            normalized.append((product, quantity))
        with transaction.atomic():
            row = ProductRequest.objects.create(
                requested_by=request.user, team=team, requested_duration=duration,
                note=str(request.data.get('justification', '')).strip(),
            )
            for product, quantity in normalized:
                ProductRequestItem.objects.create(
                    request=row, product=product, product_name=product.name, sku=product.sku, quantity=quantity,
                )
        row = ProductRequest.objects.select_related('team').prefetch_related('items').get(pk=row.pk)
        return _ok(_serialize_product_request(row), status=201)
    qs = ProductRequest.objects.filter(requested_by=request.user).select_related('team').prefetch_related('items')
    rows, meta = _pagination(request, qs)
    return _ok([_serialize_product_request(row) for row in rows], meta=meta)


@api_view(['GET'])
@authentication_classes(JWT_AUTH)
@permission_classes([IsAuthenticated])
def portal_programs(request):
    student, error = _approved_student(request)
    if error:
        return error
    qs = IncubationProgram.objects.exclude(status=IncubationProgram.Status.DRAFT)
    rows, meta = _pagination(request, qs)
    rows = list(rows)
    own = _own_applications(student, rows)
    return _ok([_serialize_program(request, row, student, own_applications=own) for row in rows], meta=meta)


def _serialize_application(row):
    return {
        'id': row.id, 'program': {'id': row.program_id, 'name': row.program.name, 'slug': row.program.slug},
        'team': {'id': row.team_id, 'name': row.team.name} if row.team else None,
        'motivation': row.motivation, 'executive_summary': row.executive_summary,
        'video_url': row.video_url, 'status': row.status, 'admin_note': row.admin_note,
        'has_business_plan': bool(row.business_plan), 'has_pitch_deck': bool(row.pitch_deck),
        'submitted_at': row.submitted_at.isoformat() if row.submitted_at else None,
        'draft_updated_at': row.draft_updated_at.isoformat(),
    }


def _validate_application_file(upload, field):
    if not upload:
        return None
    suffix = Path(upload.name).suffix.lower()
    allowed = {'.pdf'} if field == 'business_plan' else {'.pdf', '.pptx'}
    allowed_content_types = {
        'business_plan': {'application/pdf'},
        'pitch_deck': {
            'application/pdf',
            'application/vnd.openxmlformats-officedocument.presentationml.presentation',
        },
    }
    if (
        suffix not in allowed
        or upload.size > MAX_UPLOADS[field]
        or getattr(upload, 'content_type', '') not in allowed_content_types[field]
    ):
        return 'Fayl tipi və ya ölçüsü tələblərə uyğun deyil.'
    header = upload.read(8)
    upload.seek(0)
    if suffix == '.pdf' and not header.startswith(b'%PDF-'):
        return 'PDF faylının məzmunu etibarsızdır.'
    if suffix == '.pptx' and not header.startswith(b'PK'):
        return 'PPTX faylının məzmunu etibarsızdır.'
    return None


@api_view(['GET', 'POST'])
@authentication_classes(JWT_AUTH)
@permission_classes([IsAuthenticated])
def applications(request):
    student, error = _approved_student(request)
    if error:
        return error
    if request.method == 'POST':
        program = IncubationProgram.objects.filter(pk=request.data.get('program_id')).first()
        if not program or program.status != IncubationProgram.Status.ACTIVE:
            return _error('program_closed', 'Proqram müraciət qəbul etmir.')
        if program.application_deadline and program.application_deadline < timezone.now():
            return _error('deadline_passed', 'Müraciət vaxtı bitib.')
        team = None
        if request.data.get('team_id'):
            team = Team.objects.filter(pk=request.data.get('team_id'), memberships__student=student, memberships__is_active=True).first()
            if not team:
                return _error('invalid_team', 'Komanda seçimi yanlışdır.')
        try:
            row = ProgramApplication.objects.create(program=program, student=student, team=team, status=ProgramApplication.Status.DRAFT)
        except IntegrityError:
            return _error('duplicate_application', 'Bu proqrama artıq müraciət etmisiniz.', status=409)
        return _ok(_serialize_application(row), status=201)
    qs = ProgramApplication.objects.filter(student=student).select_related('program', 'team')
    rows, meta = _pagination(request, qs)
    return _ok([_serialize_application(row) for row in rows], meta=meta)


@api_view(['GET', 'PATCH'])
@authentication_classes(JWT_AUTH)
@permission_classes([IsAuthenticated])
def application_detail(request, pk):
    student, error = _approved_student(request)
    if error:
        return error
    row = ProgramApplication.objects.select_related('program', 'team').filter(pk=pk, student=student).first()
    if not row:
        return _error('not_found', 'Müraciət tapılmadı.', status=404)
    if request.method == 'PATCH':
        if row.status != ProgramApplication.Status.DRAFT:
            return _error('draft_only', 'Yalnız qaralama dəyişdirilə bilər.', status=409)
        for field in ['motivation', 'executive_summary', 'video_url']:
            if field in request.data:
                setattr(row, field, str(request.data.get(field, '')).strip())
        for field in ['business_plan', 'pitch_deck']:
            upload = request.FILES.get(field)
            validation_error = _validate_application_file(upload, field)
            if validation_error:
                return _error('invalid_upload', validation_error, fields={field: [validation_error]})
            if upload:
                setattr(row, field, upload)
        row.save()
    return _ok(_serialize_application(row))


@api_view(['POST'])
@authentication_classes(JWT_AUTH)
@permission_classes([IsAuthenticated])
def application_submit(request, pk):
    student, error = _approved_student(request)
    if error:
        return error
    row = ProgramApplication.objects.select_related('program', 'team').filter(pk=pk, student=student, status=ProgramApplication.Status.DRAFT).first()
    if not row:
        return _error('not_found', 'Qaralama müraciət tapılmadı.', status=404)
    if not row.executive_summary or not row.business_plan or not row.pitch_deck:
        return _error('application_incomplete', 'Xülasə, biznes plan və pitch deck mütləqdir.')
    row.status = ProgramApplication.Status.PENDING
    row.submitted_at = timezone.now()
    row.save(update_fields=['status', 'submitted_at', 'draft_updated_at'])
    return _ok(_serialize_application(row))


@api_view(['POST'])
@authentication_classes(JWT_AUTH)
@permission_classes([IsAuthenticated])
def application_withdraw(request, pk):
    student, error = _approved_student(request)
    if error:
        return error
    row = ProgramApplication.objects.select_related('program', 'team').filter(pk=pk, student=student, status__in=[ProgramApplication.Status.DRAFT, ProgramApplication.Status.PENDING]).first()
    if not row:
        return _error('not_found', 'Geri çəkilə bilən müraciət tapılmadı.', status=404)
    row.status = ProgramApplication.Status.WITHDRAWN
    row.save(update_fields=['status', 'draft_updated_at'])
    return _ok(_serialize_application(row))


@api_view(['GET'])
@authentication_classes(JWT_AUTH)
@permission_classes([IsAuthenticated])
def application_file(request, pk, field):
    student, error = _approved_student(request)
    if error:
        return error
    if field not in {'business_plan', 'pitch_deck'}:
        return _error('not_found', 'Fayl tapılmadı.', status=404)
    row = ProgramApplication.objects.filter(pk=pk).first()
    if not row or (row.student_id != student.id and not request.user.is_superuser):
        return _error('not_found', 'Fayl tapılmadı.', status=404)
    file_field = getattr(row, field)
    if not file_field:
        return _error('not_found', 'Fayl tapılmadı.', status=404)
    return FileResponse(file_field.open('rb'), as_attachment=True, filename=Path(file_field.name).name)


# ── Electronic student applications (StudentApplication) ──

STUDENT_APPLICATION_TEXT_LIMITS = {
    'title': 200,
    'description': 10000,
    'expected_outcome': 5000,
    'contact_email': 254,
    'contact_phone': 40,
    'note': 2000,
}


def _iso(value):
    return value.isoformat() if value else None


def _serialize_student_application(row):
    events = [event for event in row.events.all() if event.visible_to_student]
    return {
        'id': row.id,
        'reference': row.reference,
        'category': row.category,
        'category_label': application_service.category_label(row.category),
        'title': row.title,
        'description': row.description,
        'expected_outcome': row.expected_outcome,
        'team': {'id': row.team_id, 'name': row.team.name} if row.team_id else None,
        'contact_email': row.contact_email,
        'contact_phone': row.contact_phone,
        'attachment_name': (row.attachment_name or Path(row.attachment.name).name) if row.attachment else '',
        'status': row.status,
        'status_label': application_service.status_label(row.status),
        'response_note': row.response_note,
        'submitted_at': _iso(row.submitted_at),
        'reviewed_at': _iso(row.reviewed_at),
        'closed_at': _iso(row.closed_at),
        'created_at': _iso(row.created_at),
        'updated_at': _iso(row.updated_at),
        'timeline': [
            {
                'status': event.status_to,
                'status_label': application_service.status_label(event.status_to),
                'note': event.note,
                'created_at': _iso(event.created_at),
            }
            for event in events
        ],
        'can_edit': application_service.can_student_edit(row),
        'can_submit': application_service.can_student_submit(row),
        'can_withdraw': application_service.can_student_withdraw(row),
        'reservation': (
            reservations.serialize_details(row.reservation)
            if row.category == StudentApplication.Category.RESERVATION and hasattr(row, 'reservation') else None
        ),
    }


def _student_application_queryset(student):
    return (
        StudentApplication.objects.filter(student=student)
        .select_related('team', 'reservation', 'reservation__center')
        .prefetch_related('events')
    )


# Columns a student's edit may write; status, review and assignment are the office's.
STUDENT_APPLICATION_EDIT_FIELDS = [
    'category', 'title', 'description', 'expected_outcome', 'contact_email', 'contact_phone',
    'team', 'attachment', 'attachment_name', 'updated_at',
]


def _own_student_application(student, pk):
    return _student_application_queryset(student).filter(pk=pk).first()


def _apply_student_application_fields(row, data, files, student, *, creating):
    """Validate and copy student-editable fields onto ``row``; returns ``(fields_errors, code)``."""
    errors = _length_errors(data, STUDENT_APPLICATION_TEXT_LIMITS)
    if errors:
        return errors, 'validation_error'
    if creating or 'category' in data:
        category = str(data.get('category') or '').strip()
        if category not in StudentApplication.Category.values:
            return {'category': ['Kateqoriya seçin.']}, 'validation_error'
        reservation = StudentApplication.Category.RESERVATION
        if (category == reservation) != (not creating and row.category == reservation):
            # a reservation has its own form and rows (ReservationDetails); it is never made or unmade here
            return {'category': ['Rezervasiya müraciəti ayrıca forma ilə göndərilir.']}, 'validation_error'
        row.category = category
    if creating or 'title' in data:
        title = str(data.get('title') or '').strip()
        if not title:
            return {'title': ['Bu sahə mütləqdir.']}, 'validation_error'
        row.title = title
    for field in ('description', 'expected_outcome'):
        if field in data:
            setattr(row, field, str(data.get(field) or '').strip())
    if 'contact_email' in data:
        contact_email = str(data.get('contact_email') or '').strip().lower()
        if contact_email:
            try:
                validate_email(contact_email)
            except ValidationError:
                return {'contact_email': ['Email formatı yanlışdır.']}, 'validation_error'
        row.contact_email = contact_email
    if 'contact_phone' in data:
        contact_phone = str(data.get('contact_phone') or '').strip()
        if contact_phone and not PHONE_RE.match(contact_phone):
            return {'contact_phone': ['Telefon nömrəsi yanlışdır (məs: +994501234567).']}, 'validation_error'
        row.contact_phone = contact_phone
    if 'team_id' in data:
        team_id = data.get('team_id')
        if team_id in (None, '', 'null'):
            row.team = None
        else:
            team = Team.objects.filter(
                pk=team_id if str(team_id).isdigit() else None,
                memberships__student=student,
                memberships__is_active=True,
            ).first()
            if not team:
                return {'team_id': ['Yalnız üzv olduğunuz komandanı seçə bilərsiniz.']}, 'invalid_team'
            row.team = team
    upload = files.get('attachment') if files else None
    if upload:
        message = application_service.validate_attachment(upload)
        if message:
            return {'attachment': [message]}, 'invalid_upload'
        row.attachment = upload
        row.attachment_name = application_service.clean_attachment_name(upload)
    elif _bool_param(data.get('remove_attachment')) and row.attachment:
        # The old file is removed from storage by the caller after a successful save.
        row.attachment = ''
        row.attachment_name = ''
    return {}, None


@api_view(['GET'])
@authentication_classes([])
@permission_classes([AllowAny])
def application_categories(request):
    return _ok(application_service.category_rows())


@api_view(['GET', 'POST'])
@authentication_classes(JWT_AUTH)
@permission_classes([IsAuthenticated])
def student_applications(request):
    student, error = _approved_student(request)
    if error:
        return error
    if request.method == 'POST':
        if not isinstance(request.data, dict):
            return _error('validation_error', 'Sorğu formatı yanlışdır.')
        row = StudentApplication(
            student=student,
            contact_email=student.email or request.user.email or '',
            contact_phone=student.phone or '',
            status=StudentApplication.Status.DRAFT,
        )
        fields, code = _apply_student_application_fields(row, request.data, request.FILES, student, creating=True)
        if fields:
            message = next(iter(fields.values()))[0]
            return _error(code, message, fields=fields)
        submit = _bool_param(request.data.get('submit'))
        if submit:
            missing = application_service.missing_for_submit(row)
            if missing:
                return _error('application_incomplete', 'Göndərmək üçün başlıq və təsviri doldurun.', fields=missing)
            row.status = StudentApplication.Status.SUBMITTED
            row.submitted_at = timezone.now()
        with transaction.atomic():
            row.save()
            application_service.record_creation(row, actor=request.user, request=request)
        row = _own_student_application(student, row.pk)
        return _ok(_serialize_student_application(row), status=201)
    qs = _student_application_queryset(student)
    raw_status = (request.query_params.get('status') or '').strip()
    if raw_status:
        statuses = [value.strip() for value in raw_status.split(',') if value.strip()]
        invalid = [value for value in statuses if value not in StudentApplication.Status.values]
        if invalid:
            return _error('validation_error', 'Status filtri yanlışdır.', fields={'status': ['Status filtri yanlışdır.']})
        qs = qs.filter(status__in=statuses)
    rows, meta = _pagination(request, qs)
    return _ok([_serialize_student_application(row) for row in rows], meta=meta)


@api_view(['GET', 'PATCH'])
@authentication_classes(JWT_AUTH)
@permission_classes([IsAuthenticated])
def student_application_detail(request, pk):
    student, error = _approved_student(request)
    if error:
        return error
    row = _own_student_application(student, pk)
    if not row:
        return _error('not_found', 'Müraciət tapılmadı.', status=404)
    if request.method == 'PATCH':
        if not isinstance(request.data, dict):
            return _error('validation_error', 'Sorğu formatı yanlışdır.')
        not_editable = _error(
            'not_editable',
            'Müraciəti yalnız qaralama və ya əlavə məlumat tələb olunan statusda dəyişmək olar.',
            status=409,
        )
        if not application_service.can_student_edit(row):
            return not_editable
        # Lock the row (as submit/withdraw and the operator review do) and save
        # only the student's own fields, so an operator decision taken while
        # this request was in flight is never written back over.
        with transaction.atomic():
            row = StudentApplication.objects.select_for_update().filter(pk=pk, student=student).first()
            if not row:
                return _error('not_found', 'Müraciət tapılmadı.', status=404)
            if not application_service.can_student_edit(row):
                return not_editable
            old_attachment = row.attachment.name if row.attachment else ''
            fields, code = _apply_student_application_fields(row, request.data, request.FILES, student, creating=False)
            if fields:
                message = next(iter(fields.values()))[0]
                return _error(code, message, fields=fields)
            row.save(update_fields=STUDENT_APPLICATION_EDIT_FIELDS)
            log_action(request.user, 'student_application.update', row, request=request)
        new_attachment = row.attachment.name if row.attachment else ''
        if old_attachment and old_attachment != new_attachment:
            StudentApplication._meta.get_field('attachment').storage.delete(old_attachment)
        row = _own_student_application(student, row.pk)
    return _ok(_serialize_student_application(row))


@api_view(['POST'])
@authentication_classes(JWT_AUTH)
@permission_classes([IsAuthenticated])
def student_application_submit(request, pk):
    student, error = _approved_student(request)
    if error:
        return error
    with transaction.atomic():
        row = StudentApplication.objects.select_for_update().filter(pk=pk, student=student).first()
        if not row:
            return _error('not_found', 'Müraciət tapılmadı.', status=404)
        if not application_service.can_student_submit(row):
            return _error('invalid_transition', 'Bu statusda müraciəti göndərmək mümkün deyil.', status=409)
        missing = application_service.missing_for_submit(row)
        if missing:
            return _error('application_incomplete', 'Göndərmək üçün başlıq və təsviri doldurun.', fields=missing)
        application_service.student_submit(row, actor=request.user, request=request)
    return _ok(_serialize_student_application(_own_student_application(student, pk)))


@api_view(['POST'])
@authentication_classes(JWT_AUTH)
@permission_classes([IsAuthenticated])
def student_application_withdraw(request, pk):
    student, error = _approved_student(request)
    if error:
        return error
    note = str(request.data.get('note') or '').strip()
    if len(note) > STUDENT_APPLICATION_TEXT_LIMITS['note']:
        return _error('validation_error', 'Qeyd çox uzundur.', fields={'note': ['Maksimum 2000 simvol ola bilər.']})
    with transaction.atomic():
        row = StudentApplication.objects.select_for_update().filter(pk=pk, student=student).first()
        if not row:
            return _error('not_found', 'Müraciət tapılmadı.', status=404)
        if not application_service.can_student_withdraw(row):
            return _error('invalid_transition', 'Bu statusda müraciəti geri çəkmək mümkün deyil.', status=409)
        application_service.student_withdraw(row, actor=request.user, note=note, request=request)
    return _ok(_serialize_student_application(_own_student_application(student, pk)))


@api_view(['GET'])
@authentication_classes(JWT_AUTH)
@permission_classes([IsAuthenticated])
def student_application_attachment(request, pk):
    student, error = _approved_student(request)
    if error:
        return error
    row = StudentApplication.objects.filter(pk=pk, student=student).first()
    if not row or not row.attachment:
        return _error('not_found', 'Fayl tapılmadı.', status=404)
    try:
        handle = row.attachment.open('rb')
    except (FileNotFoundError, OSError):
        return _error('not_found', 'Fayl tapılmadı.', status=404)
    filename = row.attachment_name or Path(row.attachment.name).name
    return FileResponse(handle, as_attachment=True, filename=filename)


@api_view(['GET'])
@authentication_classes(JWT_AUTH)
@permission_classes([IsAuthenticated])
def student_application_receipt(request, pk):
    """The PDF receipt of the student's own submitted application."""
    student, error = _approved_student(request)
    if error:
        return error
    row = StudentApplication.objects.filter(pk=pk, student=student).select_related('student', 'team').first()
    if not row:
        return _error('not_found', 'Müraciət tapılmadı.', status=404)
    if not application_receipts.can_issue(row):
        return _error('not_submitted', 'Qəbz müraciət göndəriləndən sonra yaranır.', status=409)
    response = HttpResponse(application_receipts.render(row), content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="{application_receipts.filename(row)}"'
    return response


def _survey_allowed(survey, student):
    if not survey.program_id:
        return True
    return ProgramApplication.objects.filter(
        program_id=survey.program_id, student=student, status=ProgramApplication.Status.APPROVED,
    ).exists()


@api_view(['GET'])
@authentication_classes(JWT_AUTH)
@permission_classes([IsAuthenticated])
def surveys(request):
    student, error = _approved_student(request)
    if error:
        return error
    qs = Survey.objects.filter(status=Survey.Status.ACTIVE).select_related('program')
    admitted = set(ProgramApplication.objects.filter(
        student=student, status=ProgramApplication.Status.APPROVED,
    ).values_list('program_id', flat=True))
    answered = set(SurveyResponse.objects.filter(
        respondent=request.user, survey__status=Survey.Status.ACTIVE,
    ).values_list('survey_id', flat=True))
    data = []
    for row in qs:
        # same rule as _survey_allowed: open surveys, or the programs the student was admitted to
        if row.program_id and row.program_id not in admitted:
            continue
        data.append({
            'id': row.id, 'title': row.title, 'description': row.description,
            'program': row.program.name if row.program else '',
            'deadline': row.deadline.isoformat() if row.deadline else None,
            'completed': row.id in answered,
        })
    return _ok(data)


@api_view(['GET', 'POST'])
@authentication_classes(JWT_AUTH)
@permission_classes([IsAuthenticated])
def survey_detail(request, pk):
    student, error = _approved_student(request)
    if error:
        return error
    survey = Survey.objects.filter(pk=pk, status=Survey.Status.ACTIVE).prefetch_related('questions').first()
    if not survey or not _survey_allowed(survey, student):
        return _error('not_found', 'Sorğu tapılmadı.', status=404)
    if request.method == 'GET':
        return _ok({
            'id': survey.id, 'title': survey.title, 'description': survey.description,
            'completed': survey.responses.filter(respondent=request.user).exists(),
            'questions': [{
                'id': q.id, 'text': q.question_text, 'type': q.question_type,
                'choices': q.choices_json, 'required': q.is_required,
            } for q in survey.questions.all()],
        })
    if survey.responses.filter(respondent=request.user).exists():
        return _error('duplicate_response', 'Bu sorğunu artıq cavablandırmısınız.', status=409)
    answers = request.data.get('answers')
    if not isinstance(answers, dict):
        return _error('validation_error', 'Cavab formatı yanlışdır.')
    normalized = []
    for question in survey.questions.all():
        value = answers.get(str(question.id), answers.get(question.id))
        if question.is_required and value in [None, '', []]:
            return _error('validation_error', 'Mütləq sualları cavablandırın.', fields={str(question.id): ['Bu sual mütləqdir.']})
        if question.question_type == 'rating' and value not in [None, '']:
            try:
                if not 1 <= int(value) <= 5:
                    raise ValueError
            except (TypeError, ValueError):
                return _error('validation_error', 'Reytinq 1–5 aralığında olmalıdır.')
        if question.question_type == 'number' and value not in [None, '']:
            try:
                float(value)
            except (TypeError, ValueError):
                return _error('validation_error', 'Rəqəm sahəsinə düzgün dəyər daxil edin.')
        if question.question_type in {'radio', 'checkbox'} and value not in [None, '', []]:
            values = value if isinstance(value, list) else [value]
            if any(item not in question.choices_json for item in values):
                return _error('validation_error', 'Seçimlərdən biri yanlışdır.')
        normalized.append((question, value))
    with transaction.atomic():
        response = SurveyResponse.objects.create(survey=survey, respondent=request.user, respondent_student=student)
        for question, value in normalized:
            SurveyAnswer.objects.create(
                response=response, question=question,
                answer_json=value if isinstance(value, list) else [],
                answer_text='' if isinstance(value, list) or value is None else str(value),
            )
    return _ok({'submitted': True}, status=201)


@api_view(['GET'])
@authentication_classes(JWT_AUTH)
@permission_classes([IsAuthenticated])
def notifications(request):
    student, error = _approved_student(request)
    if error:
        return error
    qs = Notification.objects.filter(recipient=request.user)
    rows, meta = _pagination(request, qs)
    meta['unread'] = qs.filter(is_read=False).count()
    return _ok([{
        'id': row.id, 'type': row.notification_type or 'info', 'title': row.title or row.message,
        'message': row.message, 'action_url': row.action_url, 'is_read': row.is_read,
        'created_at': row.created_at.isoformat(),
    } for row in rows], meta=meta)


@api_view(['PATCH'])
@authentication_classes(JWT_AUTH)
@permission_classes([IsAuthenticated])
def notification_read(request, pk):
    row = Notification.objects.filter(pk=pk, recipient=request.user).first()
    if not row:
        return _error('not_found', 'Bildiriş tapılmadı.', status=404)
    row.is_read = True
    row.read_at = timezone.now()
    row.save(update_fields=['is_read', 'read_at'])
    return _ok({'read': True})


@api_view(['POST'])
@authentication_classes(JWT_AUTH)
@permission_classes([IsAuthenticated])
def notifications_read_all(request):
    Notification.objects.filter(recipient=request.user, is_read=False).update(is_read=True, read_at=timezone.now())
    return _ok({'read_all': True})


@api_view(['GET'])
@authentication_classes([])
@permission_classes([AllowAny])
def openapi_schema(request):
    return _ok({
        'openapi': '3.0.3', 'info': {'title': 'Innovation Hub Student API', 'version': '2.0.0'},
        'base_path': '/api/v2',
        'auth': {'type': 'http', 'scheme': 'bearer', 'bearerFormat': 'JWT'},
        'documentation': '/api/v2/',
    })
