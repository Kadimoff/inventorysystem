"""Space and equipment reservation requests (SRS: ADNSU İnnovasiya Platforması, faza 1).

A reservation is a ``StudentApplication`` of category ``reservation`` with a
``ReservationDetails`` row. It may come from a portal account or from a person
without one, who proves the email with a code first and then follows the
application through a personal, expiring link (only its SHA-256 is stored).

Status changes, the timeline, notifications and audit still go through
``student_applications``; this module validates the form, creates the rows and
owns the email code and tracking links.
"""

import hashlib
import logging
import re
import secrets
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.core import signing
from django.core.exceptions import ValidationError
from django.core.mail import send_mail
from django.core.validators import URLValidator, validate_email
from django.db import transaction
from django.db.models import F, Sum
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from . import mail_outbox
from . import student_applications as application_service
from .models import (
    ApplicationEmailChallenge,
    ApplicationTrackingToken,
    Center,
    InventoryBalance,
    Product,
    RequestedSlot,
    ReservationDetails,
    ReservationItem,
    ReservationMember,
    StudentApplication,
    WorkArea,
)


logger = logging.getLogger(__name__)

Status = StudentApplication.Status
VERIFICATION_SALT = 'warehouse.reservations.email'
PHONE_RE = re.compile(r'^\+?[0-9][0-9\s\-()]{4,38}$')

TEXT_LIMITS = {
    'full_name': 200,
    'email': 254,
    'phone': 40,
    'affiliation': 200,
    'faculty': 160,
    'program': 180,
    'group_number': 80,
    'team_name': 160,
    'title': 200,
    'description': 5000,
    'objective': 3000,
    'expected_outcome': 3000,
    'project_link': 500,
    'other_needs': 2000,
}
MAX_TEAM_SIZE = 50
MAX_ITEMS = 30
MAX_SLOTS = 10
MAX_SLOT_HOURS = 12
MAX_DAYS_AHEAD = 180

REQUIRED = 'Bu sahə mütləqdir.'


class ReservationError(Exception):
    """A request the API answers with ``code``/``message`` (and optional ``fields``)."""

    def __init__(self, code, message, *, status=400, fields=None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status
        self.fields = fields or {}


def _setting(name, default):
    return getattr(settings, name, default)


def otp_ttl_seconds():
    return int(_setting('RESERVATION_OTP_TTL_SECONDS', 600))


def otp_max_attempts():
    return int(_setting('RESERVATION_OTP_MAX_ATTEMPTS', 5))


def otp_cooldown_seconds():
    return int(_setting('RESERVATION_OTP_COOLDOWN_SECONDS', 60))


def verification_max_age():
    return int(_setting('RESERVATION_VERIFICATION_MAX_AGE_SECONDS', 1800))


def tracking_ttl():
    return timedelta(days=int(_setting('RESERVATION_TRACKING_TTL_DAYS', 30)))


def consent_version():
    return str(_setting('RESERVATION_CONSENT_VERSION', '2026-12-18'))


def _hash(value):
    return hashlib.sha256(f'{settings.SECRET_KEY}:{value}'.encode()).hexdigest()


def _token_hash(raw):
    return hashlib.sha256(raw.encode()).hexdigest()


def frontend_url(path):
    base = getattr(settings, 'FRONTEND_PUBLIC_URL', '').rstrip('/')
    return f'{base}{path}' if base else path


# ---------------------------------------------------------------- catalog

def active_centers():
    return Center.objects.filter(is_active=True).select_related('location')


def stock_by_product(center):
    """``{product_id: quantity}`` on hand at the center's inventory location."""
    if not center.location_id:
        return {}
    rows = (
        InventoryBalance.objects.filter(
            location_id=center.location_id, quantity__gt=0, product__is_active=True, product__reservable=True,
        )
        .values('product_id')
        .annotate(total=Sum('quantity'))
    )
    return {row['product_id']: row['total'] for row in rows}


def catalog(center):
    """Devices, consumables and work areas a person may ask for at ``center``."""
    stock = stock_by_product(center)
    products = Product.objects.filter(pk__in=stock.keys()).select_related('category').order_by('name')
    devices, consumables = [], []
    for product in products:
        row = {
            'id': product.id,
            'name': product.name,
            'description': product.description,
            'category': product.category.name if product.category_id else '',
            'unit': product.unit,
            'available': int(stock[product.id]),
            'training_required': product.training_required,
            'usage_instructions': product.usage_instructions,
            'kind': 'device' if product.tracking_mode == Product.TrackingMode.DEVICE else 'consumable',
        }
        (devices if row['kind'] == 'device' else consumables).append(row)
    work_areas = [
        {
            'id': area.id,
            'name': area.name,
            'kind': area.kind,
            'kind_label': area.get_kind_display(),
            'capacity': area.capacity,
            'description': area.description,
        }
        for area in center.work_areas.filter(is_active=True)
    ]
    return {'devices': devices, 'consumables': consumables, 'work_areas': work_areas}


# ---------------------------------------------------------------- email code (guests)

def request_email_code(email, *, ip_address=None):
    """Create a challenge and send the code. Returns ``(challenge, otp, sent)``."""
    email = _clean_email(email)
    now = timezone.now()
    recent = (
        ApplicationEmailChallenge.objects.filter(email__iexact=email, used_at__isnull=True, expires_at__gt=now)
        .order_by('-created_at')
        .first()
    )
    if recent and (now - recent.created_at).total_seconds() < otp_cooldown_seconds():
        raise ReservationError('otp_cooldown', 'Yeni kod üçün bir qədər gözləyin.', status=429)
    otp = f'{secrets.randbelow(1_000_000):06d}'
    challenge = ApplicationEmailChallenge.objects.create(
        email=email,
        otp_hash=_hash(otp),
        expires_at=now + timedelta(seconds=otp_ttl_seconds()),
        ip_address=ip_address,
    )
    minutes = max(1, otp_ttl_seconds() // 60)
    try:
        send_mail(
            'ADNSU İnnovasiya Platforması · təsdiq kodu',
            f'Müraciət üçün təsdiq kodunuz: {otp}\n\nKod {minutes} dəqiqə etibarlıdır. '
            'Bu kodu siz istəməmisinizsə, məktubu nəzərə almayın.',
            settings.DEFAULT_FROM_EMAIL,
            [email],
        )
        sent = True
    except Exception:
        logger.warning('reservation email code failed', exc_info=True, extra={'challenge_id': challenge.pk})
        sent = False
    return challenge, otp, sent


def verify_email_code(challenge_id, otp):
    """Check the code; returns a signed verification token for ``create_reservation``."""
    challenge = ApplicationEmailChallenge.objects.filter(pk=challenge_id if str(challenge_id).isdigit() else None).first()
    if not challenge:
        raise ReservationError('otp_not_found', 'Təsdiq sorğusu tapılmadı.', status=404)
    if challenge.used_at or challenge.verified_at:
        raise ReservationError('otp_already_used', 'Bu kod artıq istifadə olunub.')
    if challenge.expires_at <= timezone.now():
        raise ReservationError('otp_expired', 'Kodun müddəti bitib. Yeni kod istəyin.')
    # One conditional UPDATE spends the attempt before the comparison (parallel guesses can't share a count).
    spent = ApplicationEmailChallenge.objects.filter(
        pk=challenge.pk, attempts__lt=otp_max_attempts(), verified_at__isnull=True, used_at__isnull=True,
    ).update(attempts=F('attempts') + 1)
    if not spent:
        raise ReservationError('otp_attempts_exceeded', 'Cəhd limiti dolub. Yeni kod istəyin.', status=429)
    if not secrets.compare_digest(challenge.otp_hash, _hash(str(otp or '').strip())):
        raise ReservationError('otp_invalid', 'Təsdiq kodu yanlışdır.')
    verified = ApplicationEmailChallenge.objects.filter(
        pk=challenge.pk, verified_at__isnull=True, used_at__isnull=True,
    ).update(verified_at=timezone.now())
    if not verified:
        raise ReservationError('otp_already_used', 'Bu kod artıq istifadə olunub.')
    return signing.dumps({'challenge_id': challenge.pk}, salt=VERIFICATION_SALT, compress=True)


def _consume_verification(token):
    """Lock and spend the verified challenge behind ``token``; returns its email."""
    try:
        signed = signing.loads(str(token or ''), salt=VERIFICATION_SALT, max_age=verification_max_age())
    except signing.BadSignature:
        raise ReservationError(
            'verification_required', 'E-poçt təsdiqi tələb olunur və ya müddəti bitib.', status=401,
        ) from None
    challenge = (
        ApplicationEmailChallenge.objects.select_for_update().filter(pk=signed.get('challenge_id')).first()
    )
    if not challenge or not challenge.verified_at or challenge.used_at:
        raise ReservationError('verification_used', 'Bu e-poçt təsdiqi artıq istifadə olunub.', status=401)
    challenge.used_at = timezone.now()
    challenge.save(update_fields=['used_at'])
    return challenge.email


# ---------------------------------------------------------------- validation

def _text(data, name):
    return str(data.get(name) or '').strip()


def _clean_email(value):
    email = str(value or '').strip().lower()
    try:
        validate_email(email)
    except ValidationError:
        raise ReservationError('validation_error', 'E-poçt formatı yanlışdır.', fields={'email': ['E-poçt formatı yanlışdır.']}) from None
    return email


def _parse_moment(value):
    """ISO datetime; a value without an offset is Baku time (SRS: Asia/Baku in the UI, UTC in the DB)."""
    if not value:
        return None
    moment = parse_datetime(str(value).strip())
    if moment is None:
        return None
    if timezone.is_naive(moment):
        moment = timezone.make_aware(moment, timezone.get_default_timezone())
    return moment


def _choice(data, name, choices, errors):
    value = _text(data, name)
    if value not in choices.values:
        errors[name] = ['Seçimlərdən birini seçin.']
    return value


def _positive_int(value):
    try:
        number = int(str(value).strip())
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def clean_form(data, *, now=None):
    """Validate the whole reservation form; returns a dict of clean values or raises ``ReservationError``."""
    if not isinstance(data, dict):
        raise ReservationError('validation_error', 'Sorğu formatı yanlışdır.')
    now = now or timezone.now()
    errors = {}
    for field, limit in TEXT_LIMITS.items():
        if len(_text(data, field)) > limit:
            errors[field] = [f'Maksimum {limit} simvol ola bilər.']

    clean = {}
    center = Center.objects.filter(slug=_text(data, 'center'), is_active=True).select_related('location').first()
    if not center:
        errors['center'] = ['Məkan seçin.']
    clean['center'] = center
    clean['mode'] = _choice(data, 'mode', ReservationDetails.Mode, errors)
    clean['purpose'] = _choice(data, 'purpose', ReservationDetails.Purpose, errors)
    clean['participant_category'] = _choice(data, 'participant_category', ReservationDetails.ParticipantCategory, errors)
    clean['experience'] = _choice(data, 'experience', ReservationDetails.Experience, errors)
    clean['support_need'] = _choice(data, 'support_need', ReservationDetails.Support, errors)

    for field in ('full_name', 'phone', 'title', 'description', 'objective', 'expected_outcome'):
        clean[field] = _text(data, field)
        if not clean[field]:
            errors.setdefault(field, [REQUIRED])
    if clean['phone'] and not PHONE_RE.match(clean['phone']):
        errors['phone'] = ['Telefon nömrəsi yanlışdır (məs: +994501234567).']

    for field in ('affiliation', 'faculty', 'program', 'group_number', 'team_name', 'other_needs'):
        clean[field] = _text(data, field)
    clean['course'] = None
    if clean['participant_category'] == ReservationDetails.ParticipantCategory.STUDENT:
        clean['affiliation'] = clean['affiliation'] or 'ADNSU'
        for field in ('faculty', 'program', 'group_number'):
            if not clean[field]:
                errors.setdefault(field, [REQUIRED])
        course = _positive_int(data.get('course'))
        if not course or course > 6:
            errors['course'] = ['Kursu seçin (1–6).']
        clean['course'] = course
    elif clean['participant_category'] and not clean['affiliation']:
        errors.setdefault('affiliation', ['Universitet və ya təşkilatı yazın.'])

    link = _text(data, 'project_link')
    if link:
        try:
            URLValidator(schemes=['http', 'https'])(link)
        except ValidationError:
            errors['project_link'] = ['Link düzgün deyil (https://… ilə başlamalıdır).']
    clean['project_link'] = link

    # team (SRS AT-02: name, members and size required; size must match the members)
    clean['team_size'] = None
    clean['members'] = []
    if clean['mode'] == ReservationDetails.Mode.TEAM:
        if not clean['team_name']:
            errors.setdefault('team_name', [REQUIRED])
        members = data.get('members') if isinstance(data.get('members'), list) else []
        cleaned_members = []
        for index, member in enumerate(members[:MAX_TEAM_SIZE]):
            member = member if isinstance(member, dict) else {}
            name = str(member.get('full_name') or '').strip()[:200]
            contact = str(member.get('contact') or '').strip()[:200]
            if not name:
                errors[f'members.{index}.full_name'] = [REQUIRED]
            cleaned_members.append({'full_name': name, 'contact': contact, 'is_leader': bool(member.get('is_leader'))})
        size = _positive_int(data.get('team_size'))
        if not size or size < 2 or size > MAX_TEAM_SIZE:
            errors['team_size'] = [f'Üzv sayı 2 ilə {MAX_TEAM_SIZE} arasında olmalıdır.']
        elif size != len(cleaned_members):
            errors['members'] = [f'Üzv sayı {size}-dir, amma {len(cleaned_members)} üzv yazılıb.']
        if cleaned_members and not any(member['is_leader'] for member in cleaned_members):
            cleaned_members[0]['is_leader'] = True
        clean['team_size'] = size
        clean['members'] = cleaned_members
    else:
        clean['team_name'] = ''

    clean['items'] = _clean_items(data.get('items'), center, errors) if center else []
    if not clean['items'] and not clean['other_needs']:
        errors.setdefault('items', ['Ən azı bir avadanlıq, iş sahəsi və ya material seçin, ya da ehtiyacınızı yazın.'])
    clean['slots'] = _clean_slots(data.get('slots'), now, errors)

    if not _truthy(data.get('accept_rules')):
        errors['accept_rules'] = ['İstifadə və təhlükəsizlik qaydaları ilə razılıq məcburidir.']
    if not _truthy(data.get('accept_privacy')):
        errors['accept_privacy'] = ['Şəxsi məlumatların emalına razılıq məcburidir.']

    if errors:
        first = next(iter(errors.values()))[0]
        raise ReservationError('validation_error', first, fields=errors)
    return clean


def _truthy(value):
    if isinstance(value, bool):
        return value
    return str(value or '').strip().lower() in {'1', 'true', 'yes', 'on'}


def _clean_items(raw, center, errors):
    if raw in (None, ''):
        return []
    if not isinstance(raw, list):
        errors['items'] = ['Resurs siyahısı yanlışdır.']
        return []
    if len(raw) > MAX_ITEMS:
        errors['items'] = [f'Ən çox {MAX_ITEMS} resurs seçmək olar.']
        return []
    stock = stock_by_product(center)
    areas = {area.pk: area for area in center.work_areas.filter(is_active=True)}
    products = {product.pk: product for product in Product.objects.filter(pk__in=stock.keys())}
    items, seen = [], set()
    for index, row in enumerate(raw):
        row = row if isinstance(row, dict) else {}
        quantity = _positive_int(row.get('quantity', 1))
        product_id = _positive_int(row.get('product_id'))
        area_id = _positive_int(row.get('work_area_id'))
        key = f'items.{index}'
        if bool(product_id) == bool(area_id):
            errors[key] = ['Avadanlıq və ya iş sahəsi seçin.']
            continue
        if not quantity:
            errors[key] = ['Say ən azı 1 olmalıdır.']
            continue
        if product_id:
            product = products.get(product_id)
            if not product:
                errors[key] = ['Bu avadanlıq seçilmiş məkanda yoxdur.']
                continue
            if ('p', product_id) in seen:
                errors[key] = ['Eyni avadanlıq iki dəfə seçilib.']
                continue
            available = int(stock[product_id])
            if Decimal(quantity) > stock[product_id]:
                errors[key] = [f'Mövcud say {available}-dir.']
                continue
            seen.add(('p', product_id))
            items.append({'product': product, 'work_area': None, 'quantity': quantity})
        else:
            area = areas.get(area_id)
            if not area:
                errors[key] = ['Bu iş sahəsi seçilmiş məkanda yoxdur.']
                continue
            if ('w', area_id) in seen:
                errors[key] = ['Eyni iş sahəsi iki dəfə seçilib.']
                continue
            if quantity > area.capacity:
                errors[key] = [f'Bu sahənin tutumu {area.capacity} nəfərdir.']
                continue
            seen.add(('w', area_id))
            items.append({'product': None, 'work_area': area, 'quantity': quantity})
    return items


def _clean_slots(raw, now, errors):
    if not isinstance(raw, list) or not raw:
        errors['slots'] = ['Üstün tutulan tarix və saatı seçin.']
        return []
    if len(raw) > MAX_SLOTS:
        errors['slots'] = [f'Ən çox {MAX_SLOTS} vaxt intervalı əlavə etmək olar.']
        return []
    local_tz = timezone.get_default_timezone()
    slots = []
    for index, row in enumerate(raw):
        row = row if isinstance(row, dict) else {}
        key = f'slots.{index}'
        kind = str(row.get('kind') or RequestedSlot.Kind.PREFERRED)
        if kind not in RequestedSlot.Kind.values:
            errors[key] = ['Vaxt növü yanlışdır.']
            continue
        start, end = _parse_moment(row.get('start_at')), _parse_moment(row.get('end_at'))
        if not start or not end:
            errors[key] = ['Tarix, başlama və bitmə saatını seçin.']
            continue
        if end <= start:
            errors[key] = ['Bitmə saatı başlama saatından sonra olmalıdır.']
            continue
        if start <= now:
            errors[key] = ['Keçmiş vaxtı seçmək olmaz.']
            continue
        if start > now + timedelta(days=MAX_DAYS_AHEAD):
            errors[key] = [f'Ən çox {MAX_DAYS_AHEAD} gün sonrası üçün müraciət etmək olar.']
            continue
        if end - start > timedelta(hours=MAX_SLOT_HOURS) or start.astimezone(local_tz).date() != end.astimezone(local_tz).date():
            errors[key] = [f'Bir interval eyni gün içində və ən çox {MAX_SLOT_HOURS} saat olmalıdır.']
            continue
        slots.append({'kind': kind, 'start_at': start, 'end_at': end})
    if slots and not any(slot['kind'] == RequestedSlot.Kind.PREFERRED for slot in slots):
        errors['slots'] = ['Ən azı bir üstün tutulan vaxt seçin.']
    return slots


# ---------------------------------------------------------------- creation

def create_reservation(data, *, student=None, user=None, verification_token=None, request=None):
    """Validate and store a reservation; returns ``(application, raw_tracking_token)``.

    With ``student`` (an approved portal account) the account's email is used.
    Without it a ``verification_token`` from ``verify_email_code`` is spent.
    """
    clean = clean_form(data)
    now = timezone.now()
    with transaction.atomic():
        if student is not None:
            email = (student.email or getattr(user, 'email', '') or '').strip().lower()
            if not email:
                raise ReservationError('validation_error', 'Hesabınızda e-poçt yoxdur.', fields={'email': [REQUIRED]})
        else:
            email = _consume_verification(verification_token)
        application = StudentApplication.objects.create(
            student=student,
            category=StudentApplication.Category.RESERVATION,
            title=clean['title'],
            description=clean['description'],
            expected_outcome=clean['expected_outcome'],
            contact_email=email,
            contact_phone=clean['phone'],
            status=Status.SUBMITTED,
            submitted_at=now,
        )
        details = ReservationDetails.objects.create(
            application=application,
            center=clean['center'],
            mode=clean['mode'],
            purpose=clean['purpose'],
            participant_category=clean['participant_category'],
            full_name=clean['full_name'],
            email=email,
            email_verified_at=now,
            phone=clean['phone'],
            affiliation=clean['affiliation'],
            faculty=clean['faculty'],
            program=clean['program'],
            course=clean['course'],
            group_number=clean['group_number'],
            team_name=clean['team_name'],
            team_size=clean['team_size'],
            objective=clean['objective'],
            project_link=clean['project_link'],
            other_needs=clean['other_needs'],
            experience=clean['experience'],
            support_need=clean['support_need'],
            consent_version=consent_version(),
            rules_accepted_at=now,
            privacy_accepted_at=now,
        )
        ReservationMember.objects.bulk_create(ReservationMember(details=details, **member) for member in clean['members'])
        ReservationItem.objects.bulk_create(ReservationItem(details=details, **item) for item in clean['items'])
        RequestedSlot.objects.bulk_create(RequestedSlot(details=details, **slot) for slot in clean['slots'])
        raw_token = issue_tracking_token(application)
        application_service.record_creation(application, actor=user, request=request, notify=student is not None)
        if student is None:
            # account holders hear through the portal and their account email (record_creation)
            _email_guest(
                application,
                subject=f'Müraciətiniz qəbul edildi · {application.reference}',
                message=(
                    f'{application.reference} nömrəli müraciətiniz qəbul edildi və baxılmağı gözləyir. '
                    'Növbəti addım: TTO koordinatoru müraciətə baxacaq; nəticə bu ünvana yazılacaq.'
                ),
                raw_token=raw_token,
            )
    return application, raw_token


# ---------------------------------------------------------------- tracking links

def issue_tracking_token(application):
    raw = secrets.token_urlsafe(32)
    ApplicationTrackingToken.objects.create(
        application=application,
        token_hash=_token_hash(raw),
        expires_at=timezone.now() + tracking_ttl(),
    )
    return raw


def tracking_url(raw_token):
    return frontend_url(f'/track/{raw_token}')


def application_for_token(raw_token, *, for_update=False):
    """Return ``(application, expired)``; ``(None, False)`` when the token is unknown."""
    raw = str(raw_token or '')
    if not raw or len(raw) > 128:
        return None, False
    row = ApplicationTrackingToken.objects.filter(token_hash=_token_hash(raw)).first()
    if not row:
        return None, False
    if row.expires_at <= timezone.now():
        return None, True
    qs = StudentApplication.objects.filter(pk=row.application_id, category=StudentApplication.Category.RESERVATION)
    if for_update:
        qs = qs.select_for_update(of=('self',))
    return qs.first(), False


def resend_tracking_link(email, reference):
    """Mail a fresh link when ``email`` and ``reference`` belong together. Silent either way."""
    try:
        email = _clean_email(email)
    except ReservationError:
        return False
    application = (
        StudentApplication.objects.filter(
            reference__iexact=str(reference or '').strip(),
            category=StudentApplication.Category.RESERVATION,
            reservation__email__iexact=email,
        )
        .select_related('reservation')
        .first()
    )
    if not application:
        return False
    recent = application.tracking_tokens.order_by('-created_at').first()
    if recent and (timezone.now() - recent.created_at).total_seconds() < otp_cooldown_seconds():
        return False
    with transaction.atomic():
        raw = issue_tracking_token(application)
        _email_guest(
            application,
            subject=f'İzləmə linki · {application.reference}',
            message=f'{application.reference} nömrəli müraciətiniz üçün yeni izləmə linki.',
            raw_token=raw,
        )
    return True


def _email_guest(application, *, subject, message, raw_token=None):
    details = getattr(application, 'reservation', None)
    address = (details.email if details else application.contact_email or '').strip()
    if not address or not getattr(settings, 'STUDENT_APPLICATION_EMAILS', True):
        return
    raw_token = raw_token or issue_tracking_token(application)
    link = tracking_url(raw_token)
    days = tracking_ttl().days
    body = (
        f'{message}\n\n'
        f'Müraciətinizi izləmək üçün şəxsi linkiniz ({days} gün etibarlıdır):\n{link}\n\n'
        'Bu linki başqası ilə paylaşmayın. Müddəti bitəndə saytdan yenisini istəyə bilərsiniz.\n\n'
        'ADNSU Startap və Texnologiyaların Transferi Ofisi · İnnovasiya Platforması\n'
        'Bu məktub avtomatik göndərilib; cavab yazmağa ehtiyac yoxdur.'
    )

    def send():
        try:
            send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [address])
        except Exception:  # a mail outage must never undo the application or its status
            logger.warning('reservation guest email failed', exc_info=True, extra={'application_id': application.pk})

    mail_outbox.after_commit(send)


def notify_guest(application, message, *, title):
    """Status news for an application without an account: email with a fresh tracking link."""
    _email_guest(application, subject=f'{title} · {application.reference}'[:160], message=message)


# ---------------------------------------------------------------- serialization

def _iso(value):
    return value.isoformat() if value else None


def serialize_details(details):
    return {
        'center': {'slug': details.center.slug, 'name': details.center.name},
        'mode': details.mode,
        'mode_label': details.get_mode_display(),
        'purpose': details.purpose,
        'purpose_label': details.get_purpose_display(),
        'participant_category': details.participant_category,
        'participant_category_label': details.get_participant_category_display(),
        'full_name': details.full_name,
        'email': details.email,
        'phone': details.phone,
        'affiliation': details.affiliation,
        'faculty': details.faculty,
        'program': details.program,
        'course': details.course,
        'group_number': details.group_number,
        'team_name': details.team_name,
        'team_size': details.team_size,
        'members': [
            {'full_name': member.full_name, 'contact': member.contact, 'is_leader': member.is_leader}
            for member in details.members.all()
        ],
        'objective': details.objective,
        'project_link': details.project_link,
        'other_needs': details.other_needs,
        'experience': details.experience,
        'experience_label': details.get_experience_display(),
        'support_need': details.support_need,
        'support_need_label': details.get_support_need_display(),
        'items': [
            {
                'kind': 'work_area' if item.work_area_id else (
                    'device' if item.product.tracking_mode == Product.TrackingMode.DEVICE else 'consumable'
                ),
                'name': item.work_area.name if item.work_area_id else item.product.name,
                'product_id': item.product_id,
                'work_area_id': item.work_area_id,
                'quantity': item.quantity,
                'unit': '' if item.work_area_id else item.product.unit,
            }
            for item in details.items.select_related('product', 'work_area')
        ],
        'slots': [
            {'kind': slot.kind, 'kind_label': slot.get_kind_display(), 'start_at': _iso(slot.start_at), 'end_at': _iso(slot.end_at)}
            for slot in details.slots.all()
        ],
        'approved_start_at': _iso(details.approved_start_at),
        'approved_end_at': _iso(details.approved_end_at),
        'consent_version': details.consent_version,
    }


def serialize_tracking(application):
    details = application.reservation
    events = application.events.filter(visible_to_student=True)
    return {
        'reference': application.reference,
        'title': application.title,
        'description': application.description,
        'expected_outcome': application.expected_outcome,
        'status': application.status,
        'status_label': application_service.status_label(application.status),
        'next_step': next_step(application),
        'response_note': application.response_note,
        'submitted_at': _iso(application.submitted_at),
        'closed_at': _iso(application.closed_at),
        'reservation': serialize_details(details),
        'timeline': [
            {
                'status': event.status_to,
                'status_label': application_service.status_label(event.status_to),
                'note': event.note,
                'created_at': _iso(event.created_at),
            }
            for event in events
        ],
        'can_edit': application_service.can_student_edit(application),
        'can_submit': application_service.can_student_submit(application),
        'can_withdraw': application_service.can_student_withdraw(application),
    }


NEXT_STEPS = {
    Status.SUBMITTED: 'TTO koordinatoru müraciətinizə baxacaq. Nəticə e-poçtunuza yazılacaq.',
    Status.IN_REVIEW: 'Müraciətinizə baxılır. Lazım olsa sizdən əlavə məlumat istəniləcək.',
    Status.NEEDS_INFO: 'Koordinatorun qeydinə baxın, məlumatı tamamlayın və müraciəti yenidən göndərin.',
    Status.APPROVED: 'Rezervasiya təsdiqlənib. Təsdiqlənmiş vaxtda məkana gəlin.',
    Status.IN_PROGRESS: 'İstifadə davam edir.',
    Status.COMPLETED: 'İş tamamlanıb. Təşəkkür edirik.',
    Status.REJECTED: 'Müraciət rədd edilib. Səbəbi koordinatorun qeydindədir; yeni müraciət göndərə bilərsiniz.',
    Status.CANCELLED: 'Müraciət ləğv edilib.',
    Status.NO_SHOW: 'Təsdiqlənmiş vaxtda gəlmədiyiniz qeyd edilib.',
    Status.WITHDRAWN: 'Müraciəti geri çəkmisiniz.',
}


def next_step(application):
    return NEXT_STEPS.get(application.status, '')


# ---------------------------------------------------------------- applicant edits (needs_info)

EDITABLE_TEXT = ('title', 'description', 'expected_outcome', 'objective', 'other_needs', 'project_link', 'phone')


def applicant_update(application, data, *, actor=None, request=None):
    """Let the applicant complete a ``needs_info`` request (text fields only)."""
    if not application_service.can_student_edit(application):
        raise ReservationError('not_editable', 'Bu statusda müraciəti redaktə etmək mümkün deyil.', status=409)
    if not isinstance(data, dict):
        raise ReservationError('validation_error', 'Sorğu formatı yanlışdır.')
    details = application.reservation
    errors, changed = {}, {}
    for field in EDITABLE_TEXT:
        if field not in data:
            continue
        value = _text(data, field)
        limit = TEXT_LIMITS.get(field)
        if limit and len(value) > limit:
            errors[field] = [f'Maksimum {limit} simvol ola bilər.']
            continue
        if field in ('title', 'description', 'expected_outcome', 'objective', 'phone') and not value:
            errors[field] = [REQUIRED]
            continue
        if field == 'phone' and not PHONE_RE.match(value):
            errors[field] = ['Telefon nömrəsi yanlışdır (məs: +994501234567).']
            continue
        if field == 'project_link' and value:
            try:
                URLValidator(schemes=['http', 'https'])(value)
            except ValidationError:
                errors[field] = ['Link düzgün deyil (https://… ilə başlamalıdır).']
                continue
        changed[field] = value
    if errors:
        raise ReservationError('validation_error', next(iter(errors.values()))[0], fields=errors)
    with transaction.atomic():
        for field, value in changed.items():
            if field in ('title', 'description', 'expected_outcome'):
                setattr(application, field, value)
            elif field == 'phone':
                details.phone = value
                application.contact_phone = value
            else:
                setattr(details, field, value)
        application.save()
        details.save()
        from .audit import log_action

        log_action(actor, 'student_application.applicant_update', application, changes={'fields': sorted(changed)}, request=request)
    return application
