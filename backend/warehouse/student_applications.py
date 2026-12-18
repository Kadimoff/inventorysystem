"""Service layer for electronic student applications (``StudentApplication``).

Both the student API (``api_v2``) and the operator panel (``views_applications``)
go through these helpers so status transitions, the timeline, student
notifications and audit records stay consistent.
"""

import logging
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone
from django.utils.text import get_valid_filename

from . import mail_outbox
from .audit import create_notification, log_action
from .models import StudentApplication, StudentApplicationEvent


logger = logging.getLogger(__name__)

Status = StudentApplication.Status

CATEGORY_DESCRIPTIONS = {
    StudentApplication.Category.STARTUP_SUPPORT: 'Startap ideyanız və ya komandanız üçün ümumi dəstək, konsultasiya və resurs müraciəti.',
    StudentApplication.Category.INCUBATION: 'İnkubasiya proqramına qəbul, iş yeri və inkubasiya xidmətləri üçün müraciət.',
    StudentApplication.Category.IP_PATENT: 'İxtira, faydalı model, əmtəə nişanı və ya müəllif hüququnun qorunması üçün müraciət.',
    StudentApplication.Category.TECH_TRANSFER: 'Elmi nəticənin və ya texnologiyanın kommersiyalaşdırılması, lisenziyalaşdırılması üçün müraciət.',
    StudentApplication.Category.PROTOTYPE_LAB: 'Prototip hazırlamaq üçün laboratoriya, avadanlıq və texniki dəstək müraciəti.',
    StudentApplication.Category.MENTORSHIP: 'Sahə üzrə mentor və ya ekspertlə görüş təyin edilməsi üçün müraciət.',
    StudentApplication.Category.FUNDING: 'Qrant, investisiya və ya digər maliyyələşmə imkanlarına yönləndirmə üçün müraciət.',
    StudentApplication.Category.EVENT_PARTICIPATION: 'Hakaton, müsabiqə, sərgi və ya digər tədbirdə iştirak dəstəyi üçün müraciət.',
    StudentApplication.Category.DOCUMENT_REQUEST: 'Arayış, təsdiq məktubu və ya digər rəsmi sənəd tələbi.',
    StudentApplication.Category.RESERVATION: 'İnnovasiya məkanında avadanlıq, iş sahəsi və vaxt rezervasiyası (ayrıca forma ilə).',
    StudentApplication.Category.OTHER: 'Yuxarıdakı kateqoriyalara aid olmayan digər müraciətlər.',
}

STUDENT_EDITABLE_STATUSES = {Status.DRAFT, Status.NEEDS_INFO}
STUDENT_SUBMITTABLE_STATUSES = {Status.DRAFT, Status.NEEDS_INFO}
STUDENT_WITHDRAWABLE_STATUSES = {Status.DRAFT, Status.SUBMITTED, Status.IN_REVIEW, Status.NEEDS_INFO}
CLOSED_STATUSES = {Status.REJECTED, Status.COMPLETED, Status.WITHDRAWN, Status.CANCELLED, Status.NO_SHOW}
PENDING_STATUSES = {Status.SUBMITTED, Status.IN_REVIEW}

# Status changes an operator may perform from each status.
STAFF_TRANSITIONS = {
    Status.DRAFT: set(),
    Status.SUBMITTED: {Status.IN_REVIEW, Status.NEEDS_INFO, Status.APPROVED, Status.REJECTED},
    Status.IN_REVIEW: {Status.NEEDS_INFO, Status.APPROVED, Status.REJECTED},
    Status.NEEDS_INFO: {Status.IN_REVIEW, Status.APPROVED, Status.REJECTED},
    Status.APPROVED: {Status.COMPLETED, Status.IN_REVIEW},
    Status.REJECTED: {Status.IN_REVIEW},
    Status.COMPLETED: set(),
    Status.WITHDRAWN: set(),
}

# Reservations follow the SRS status table (NEW→REVIEWING→…; REJECTED/CANCELLED/NO_SHOW/COMPLETED are final).
RESERVATION_STAFF_TRANSITIONS = {
    Status.SUBMITTED: {Status.IN_REVIEW, Status.CANCELLED},
    Status.IN_REVIEW: {Status.NEEDS_INFO, Status.APPROVED, Status.REJECTED, Status.CANCELLED},
    Status.NEEDS_INFO: {Status.IN_REVIEW, Status.CANCELLED},
    Status.APPROVED: {Status.IN_PROGRESS, Status.CANCELLED, Status.NO_SHOW},
    Status.IN_PROGRESS: {Status.COMPLETED, Status.CANCELLED},
}

STATUS_NOTIFICATION_MESSAGES = {
    Status.SUBMITTED: '{ref} nömrəli müraciətiniz qəbul edildi və baxılmağı gözləyir.',
    Status.IN_REVIEW: '{ref} nömrəli müraciətinizə baxılır.',
    Status.NEEDS_INFO: '{ref} nömrəli müraciətiniz üçün əlavə məlumat tələb olunur.',
    Status.APPROVED: '{ref} nömrəli müraciətiniz təsdiqləndi.',
    Status.REJECTED: '{ref} nömrəli müraciətiniz rədd edildi.',
    Status.COMPLETED: '{ref} nömrəli müraciətiniz tamamlandı.',
    Status.WITHDRAWN: '{ref} nömrəli müraciətiniz geri çəkildi.',
    Status.IN_PROGRESS: '{ref} nömrəli müraciət üzrə istifadə başladı.',
    Status.CANCELLED: '{ref} nömrəli müraciətiniz ləğv edildi.',
    Status.NO_SHOW: '{ref} nömrəli müraciət üzrə təsdiqlənmiş vaxtda gəlmədiyiniz qeyd edildi.',
}

ATTACHMENT_MAX_BYTES = 15 * 1024 * 1024
ATTACHMENT_EXTENSIONS = {'.pdf', '.doc', '.docx', '.ppt', '.pptx', '.xls', '.xlsx', '.png', '.jpg', '.jpeg', '.zip'}
_OLE_SIGNATURE = b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1'
_ZIP_SIGNATURES = (b'PK\x03\x04', b'PK\x05\x06')
_ATTACHMENT_SIGNATURES = {
    '.pdf': (b'%PDF-',),
    '.doc': (_OLE_SIGNATURE,),
    '.ppt': (_OLE_SIGNATURE,),
    '.xls': (_OLE_SIGNATURE,),
    '.docx': _ZIP_SIGNATURES,
    '.pptx': _ZIP_SIGNATURES,
    '.xlsx': _ZIP_SIGNATURES,
    '.zip': _ZIP_SIGNATURES,
    '.png': (b'\x89PNG\r\n\x1a\n',),
    '.jpg': (b'\xff\xd8\xff',),
    '.jpeg': (b'\xff\xd8\xff',),
}


class ApplicationTransitionError(Exception):
    pass


def status_label(value):
    if value in Status.values:
        return Status(value).label
    return value or ''


def category_label(value):
    if value in StudentApplication.Category.values:
        return StudentApplication.Category(value).label
    return value or ''


def is_reservation(application):
    return application.category == StudentApplication.Category.RESERVATION


def category_rows():
    """Categories of the general e-application form; reservations have their own form."""
    return [
        {'value': value, 'label': label, 'description': CATEGORY_DESCRIPTIONS.get(value, '')}
        for value, label in StudentApplication.Category.choices
        if value != StudentApplication.Category.RESERVATION
    ]


def can_student_edit(application):
    return application.status in STUDENT_EDITABLE_STATUSES


def can_student_submit(application):
    return application.status in STUDENT_SUBMITTABLE_STATUSES


def can_student_withdraw(application):
    return application.status in STUDENT_WITHDRAWABLE_STATUSES


def staff_allowed_statuses(application):
    transitions = RESERVATION_STAFF_TRANSITIONS if is_reservation(application) else STAFF_TRANSITIONS
    return transitions.get(application.status, set())


def validate_attachment(upload):
    """Return an error message, or ``None`` when the upload is acceptable."""
    if not upload:
        return None
    suffix = Path(upload.name or '').suffix.lower()
    if suffix not in ATTACHMENT_EXTENSIONS:
        return 'Fayl tipi dəstəklənmir. İcazə verilən formatlar: PDF, DOC, DOCX, PPT, PPTX, XLS, XLSX, PNG, JPG, ZIP.'
    if upload.size > ATTACHMENT_MAX_BYTES:
        return 'Faylın ölçüsü 15 MB-dan çox ola bilməz.'
    if upload.size == 0:
        return 'Fayl boşdur.'
    header = upload.read(8)
    upload.seek(0)
    if not any(header.startswith(signature) for signature in _ATTACHMENT_SIGNATURES[suffix]):
        return 'Faylın məzmunu seçilmiş formata uyğun deyil.'
    return None


def clean_attachment_name(upload):
    name = Path(upload.name or 'fayl').name
    try:
        name = get_valid_filename(name)
    except Exception:
        name = 'fayl' + Path(name).suffix.lower()
    return name[:255]


def missing_for_submit(application):
    missing = {}
    if not (application.title or '').strip():
        missing['title'] = ['Bu sahə mütləqdir.']
    if not (application.description or '').strip():
        missing['description'] = ['Bu sahə mütləqdir.']
    if application.category not in StudentApplication.Category.values:
        missing['category'] = ['Kateqoriya seçin.']
    return missing


def _record_event(application, *, status_from, status_to, actor, note='', visible_to_student=True):
    return StudentApplicationEvent.objects.create(
        application=application,
        status_from=status_from or '',
        status_to=status_to,
        note=note or '',
        actor=actor if actor is not None and getattr(actor, 'is_authenticated', False) else None,
        visible_to_student=visible_to_student,
    )


def _email_student(user, *, subject, message, action_url, application_id):
    """Mirror an in-app notification to the student's email once the transaction commits.

    SMTP runs off the request (``mail_outbox``): a slow mail server delays the
    email, never the review.
    """
    if not getattr(settings, 'STUDENT_APPLICATION_EMAILS', True):
        return
    address = (getattr(user, 'email', '') or '').strip()
    if not address:
        return
    base = getattr(settings, 'FRONTEND_PUBLIC_URL', '').rstrip('/')
    link = f'{base}{action_url}' if base else action_url
    body = (
        f'{message}\n\n'
        f'Müraciətə baxmaq üçün: {link}\n\n'
        'ASOIU Startap və Texnologiya Transferi Ofisi · Innovation Hub\n'
        'Bu məktub avtomatik göndərilib; cavab yazmağa ehtiyac yoxdur.'
    )

    def send():
        try:
            send_mail(f'Innovation Hub · {subject}', body, settings.DEFAULT_FROM_EMAIL, [address])
        except Exception:  # mail outage must never break the status change
            logger.warning(
                'student application email failed',
                exc_info=True,
                extra={'application_id': application_id, 'user_id': user.pk},
            )

    mail_outbox.after_commit(send)


def _notify_student(application, message, *, title):
    """In-app notice (+ email). ``title`` names what happened and to which reference,
    so a list of notices stays scannable instead of repeating one generic title.

    A reservation sent without an account has no user: it hears by email, with a
    fresh personal tracking link."""
    user = application.student.user if application.student_id else None
    if not user:
        if is_reservation(application):
            from . import reservations

            reservations.notify_guest(application, message, title=title)
        return
    title = f'{title} · {application.reference}'[:160]
    action_url = f'/portal/applications/{application.pk}'
    create_notification(
        message[:255],
        recipient=user,
        title=title,
        notification_type='student_application',
        action_url=action_url,
    )
    _email_student(
        user,
        subject=title,
        message=message,
        action_url=action_url,
        application_id=application.pk,
    )


def _notify_status(application, note=''):
    template = STATUS_NOTIFICATION_MESSAGES.get(application.status)
    if not template:
        return
    message = template.format(ref=application.reference)
    if note:
        message = f'{message} Qeyd: {note}'
    _notify_student(application, message, title=status_label(application.status))


def _apply_status(application, new_status, *, now):
    application.status = new_status
    if new_status == Status.SUBMITTED and not application.submitted_at:
        application.submitted_at = now
    if new_status in CLOSED_STATUSES:
        application.closed_at = now
    else:
        application.closed_at = None


def record_creation(application, *, actor, request=None, notify=True):
    """Timeline + audit for a freshly created application (draft or submitted).

    ``notify=False`` when the caller sends its own confirmation (a guest reservation's
    first email carries the tracking link the browser was given)."""
    _record_event(application, status_from='', status_to=application.status, actor=actor)
    log_action(
        actor,
        'student_application.create',
        application,
        changes={'reference': application.reference, 'status': application.status, 'category': application.category},
        request=request,
    )
    if notify and application.status != Status.DRAFT:
        _notify_status(application)


def student_submit(application, *, actor, request=None):
    if not can_student_submit(application):
        raise ApplicationTransitionError('Bu statusda müraciəti göndərmək mümkün deyil.')
    previous = application.status
    # SRS: a reservation completed after NEEDS_INFO goes back to REVIEWING.
    target = Status.IN_REVIEW if is_reservation(application) and previous == Status.NEEDS_INFO else Status.SUBMITTED
    with transaction.atomic():
        _apply_status(application, target, now=timezone.now())
        application.save(update_fields=['status', 'submitted_at', 'closed_at', 'updated_at'])
        _record_event(application, status_from=previous, status_to=target, actor=actor)
        log_action(
            actor,
            'student_application.submit',
            application,
            changes={'status': {'from': previous, 'to': target}},
            request=request,
        )
        _notify_status(application)
    return application


def student_withdraw(application, *, actor, note='', request=None):
    if not can_student_withdraw(application):
        raise ApplicationTransitionError('Bu statusda müraciəti geri çəkmək mümkün deyil.')
    previous = application.status
    with transaction.atomic():
        _apply_status(application, Status.WITHDRAWN, now=timezone.now())
        application.save(update_fields=['status', 'closed_at', 'updated_at'])
        _record_event(application, status_from=previous, status_to=Status.WITHDRAWN, actor=actor, note=note)
        log_action(
            actor,
            'student_application.withdraw',
            application,
            changes={'status': {'from': previous, 'to': Status.WITHDRAWN}},
            request=request,
        )
        _notify_status(application)
    return application


class ApplicationConflictError(ApplicationTransitionError):
    """The row changed after the operator's page was rendered."""


def review_version(application):
    """Token for "the application as the operator saw it": status + last change."""
    stamp = application.updated_at.isoformat() if application.updated_at else ''
    return f'{application.status}|{stamp}'


def staff_visible(queryset):
    """Applications the office may see.

    Drafts are private to the student, and so is a draft the student discarded
    (withdrawn before it was ever submitted): withdrawing is how a draft is
    thrown away, and its text and attachment must not surface in the inbox.
    """
    return queryset.exclude(status=Status.DRAFT).exclude(status=Status.WITHDRAWN, submitted_at__isnull=True)


# The office owes an answer while an application is submitted or in review
# (needs_info waits on the student). The inbox and the TTO dashboard measure
# the wait from submission, in whole days.
WAITING_THRESHOLDS = (3, 7)


def waiting_days(application, now=None):
    """Whole days the application has waited for the office, or None if it is not waiting."""
    if application.status not in PENDING_STATUSES or not application.submitted_at:
        return None
    return max(0, ((now or timezone.now()) - application.submitted_at).days)


def waiting_longer_than(queryset, days, now=None):
    """Applications the office has left unanswered for more than ``days`` days."""
    cutoff = (now or timezone.now()) - timedelta(days=days)
    return queryset.filter(status__in=PENDING_STATUSES, submitted_at__isnull=False, submitted_at__lt=cutoff)


def is_staff_visible(application):
    if application.status == Status.DRAFT:
        return False
    return not (application.status == Status.WITHDRAWN and application.submitted_at is None)


def staff_review(
    application,
    *,
    actor,
    status=None,
    response_note=None,
    priority=None,
    assigned_to=...,
    internal_note=None,
    expected_version=None,
    approved_interval=None,
    request=None,
):
    """Apply an operator review.  ``assigned_to=...`` (Ellipsis) means "unchanged".

    ``approved_interval`` is ``(start, end)`` for a reservation: required when it is
    approved, and it may move the time of an already approved one.

    The row is re-read under ``select_for_update`` so a student's concurrent
    submit/withdraw/edit (which also lock) cannot interleave, and the transition
    is checked against the locked status.  ``expected_version`` (from
    ``review_version`` when the page was rendered) refuses a save from a stale
    page with ``ApplicationConflictError``.

    Returns the list of changed field names.  Raises ``ApplicationTransitionError``
    for a status change that the transition map does not allow.
    """
    with transaction.atomic():
        locked = (
            StudentApplication.objects.select_for_update(of=('self',))
            .select_related('student', 'student__user', 'assigned_to', 'team')
            .get(pk=application.pk)
        )
        if expected_version is not None and review_version(locked) != expected_version:
            raise ApplicationConflictError(
                'Müraciət siz səhifəni açandan sonra dəyişib (tələbə cavab verib və ya başqa əməkdaş yeniləyib). '
                'Səhifəni yeniləyin və yenidən yoxlayın.'
            )
        changed = _staff_review_locked(
            locked,
            actor=actor,
            status=status,
            response_note=response_note,
            priority=priority,
            assigned_to=assigned_to,
            internal_note=internal_note,
            approved_interval=approved_interval,
            request=request,
        )
    # keep the caller's instance in step with the row
    for field in ('status', 'submitted_at', 'closed_at', 'reviewed_at', 'response_note',
                  'priority', 'internal_note', 'updated_at'):
        setattr(application, field, getattr(locked, field))
    application.assigned_to = locked.assigned_to
    return changed


def _staff_review_locked(
    application,
    *,
    actor,
    status,
    response_note,
    priority,
    assigned_to,
    internal_note,
    request,
    approved_interval=None,
):
    previous_status = application.status
    changes = {}
    update_fields = set()
    now = timezone.now()

    new_status = (status or '').strip() or previous_status
    if new_status not in Status.values:
        raise ApplicationTransitionError('Status yanlışdır.')
    status_changed = new_status != previous_status
    if status_changed and new_status not in staff_allowed_statuses(application):
        raise ApplicationTransitionError(
            f'"{status_label(previous_status)}" statusundan "{status_label(new_status)}" statusuna keçid mümkün deyil.'
        )

    note_changed = False
    if response_note is not None:
        response_note = response_note.strip()
        if response_note != (application.response_note or ''):
            changes['response_note'] = {'from': application.response_note, 'to': response_note}
            application.response_note = response_note
            update_fields.add('response_note')
            note_changed = True

    internal_changes = []
    if priority is not None and priority != application.priority:
        if priority not in StudentApplication.Priority.values:
            raise ApplicationTransitionError('Prioritet yanlışdır.')
        changes['priority'] = {'from': application.priority, 'to': priority}
        internal_changes.append(
            f'Prioritet: {StudentApplication.Priority(application.priority).label} → {StudentApplication.Priority(priority).label}'
        )
        application.priority = priority
        update_fields.add('priority')

    if assigned_to is not ... and (assigned_to.pk if assigned_to else None) != application.assigned_to_id:
        old_name = _user_label(application.assigned_to)
        new_name = _user_label(assigned_to)
        changes['assigned_to'] = {'from': old_name, 'to': new_name}
        internal_changes.append(f'Məsul şəxs: {old_name or "—"} → {new_name or "—"}')
        application.assigned_to = assigned_to
        update_fields.add('assigned_to')

    if internal_note is not None:
        internal_note = internal_note.strip()
        if internal_note != (application.internal_note or ''):
            changes['internal_note'] = {'from': application.internal_note, 'to': internal_note}
            internal_changes.append('Daxili qeyd yeniləndi.')
            application.internal_note = internal_note
            update_fields.add('internal_note')

    interval_note = ''
    details = getattr(application, 'reservation', None) if is_reservation(application) else None
    if details is not None:
        interval_note = _apply_approved_interval(
            details, approved_interval, new_status=new_status, status_changed=status_changed, changes=changes,
        )
        if interval_note and not status_changed and new_status == Status.APPROVED:
            update_fields.add('updated_at')

    if status_changed:
        _apply_status(application, new_status, now=now)
        application.reviewed_at = now
        changes['status'] = {'from': previous_status, 'to': new_status}
        update_fields.update({'status', 'submitted_at', 'closed_at', 'reviewed_at'})

    if not update_fields:
        return []

    with transaction.atomic():
        update_fields.add('updated_at')
        application.save(update_fields=sorted(update_fields))
        student_note = application.response_note if note_changed else ''
        if interval_note:
            details.save(update_fields=['approved_start_at', 'approved_end_at'])
            student_note = f'{interval_note} {student_note}'.strip()
            if not status_changed:
                _record_event(
                    application, status_from=previous_status, status_to=previous_status, actor=actor, note=student_note,
                )
                _notify_student(
                    application,
                    f'{application.reference} nömrəli rezervasiyanın vaxtı dəyişdi. {student_note}',
                    title='Rezervasiya vaxtı dəyişdi',
                )
                note_changed = False
        if status_changed:
            _record_event(
                application, status_from=previous_status, status_to=new_status, actor=actor, note=student_note,
            )
            _notify_status(application, note=student_note)
        elif note_changed and student_note:
            _record_event(
                application, status_from=previous_status, status_to=previous_status, actor=actor, note=student_note,
            )
            _notify_student(
                application,
                f'{application.reference} nömrəli müraciətinizə cavab yazıldı: {student_note}',
                title='Müraciətə cavab',
            )
        if internal_changes:
            _record_event(
                application,
                status_from=application.status,
                status_to=application.status,
                actor=actor,
                note='\n'.join(internal_changes),
                visible_to_student=False,
            )
        log_action(actor, 'student_application.review', application, changes=changes, request=request)
    return sorted(changes.keys())


def format_interval(start, end):
    local_start, local_end = timezone.localtime(start), timezone.localtime(end)
    if local_start.date() == local_end.date():
        return f"{local_start:%d.%m.%Y} {local_start:%H:%M}–{local_end:%H:%M}"
    return f"{local_start:%d.%m.%Y %H:%M} – {local_end:%d.%m.%Y %H:%M}"


def _apply_approved_interval(details, interval, *, new_status, status_changed, changes):
    """Validate/copy the approved time onto ``details``; returns the note for the applicant."""
    if interval:
        start, end = interval
        if not start or not end or end <= start:
            raise ApplicationTransitionError('Təsdiqlənmiş vaxt düzgün deyil: bitmə başlamadan sonra olmalıdır.')
        if (start, end) == (details.approved_start_at, details.approved_end_at):
            interval = None
        elif not (new_status == Status.APPROVED):
            raise ApplicationTransitionError('Vaxt yalnız təsdiqlənən və ya təsdiqlənmiş rezervasiya üçün təyin olunur.')
    if new_status == Status.APPROVED and status_changed and not interval and not details.approved_start_at:
        raise ApplicationTransitionError('Rezervasiyanı təsdiqləmək üçün təsdiqlənmiş tarix və saatı daxil edin.')
    if not interval:
        if new_status == Status.APPROVED and status_changed and details.approved_start_at:
            return f'Təsdiqlənmiş vaxt: {format_interval(details.approved_start_at, details.approved_end_at)}.'
        return ''
    start, end = interval
    changes['approved_interval'] = {
        'from': [details.approved_start_at.isoformat() if details.approved_start_at else None,
                 details.approved_end_at.isoformat() if details.approved_end_at else None],
        'to': [start.isoformat(), end.isoformat()],
    }
    details.approved_start_at, details.approved_end_at = start, end
    return f'Təsdiqlənmiş vaxt: {format_interval(start, end)}.'


def record_admin_status_change(application, *, previous_status, actor, request=None):
    """Timeline/notification/audit for a status changed directly in Django admin (no transition checks)."""
    now = timezone.now()
    fields = ['reviewed_at', 'closed_at', 'submitted_at']
    if application.status == Status.SUBMITTED and not application.submitted_at:
        application.submitted_at = now
    application.closed_at = now if application.status in CLOSED_STATUSES else None
    if application.status != Status.DRAFT:
        application.reviewed_at = now
    StudentApplication.objects.filter(pk=application.pk).update(**{field: getattr(application, field) for field in fields})
    _record_event(
        application,
        status_from=previous_status,
        status_to=application.status,
        actor=actor,
        note=application.response_note or '',
    )
    _notify_status(application, note=application.response_note or '')
    log_action(
        actor,
        'student_application.admin_status',
        application,
        changes={'status': {'from': previous_status, 'to': application.status}},
        request=request,
    )


def _user_label(user):
    if not user:
        return ''
    return user.get_full_name() or user.username
