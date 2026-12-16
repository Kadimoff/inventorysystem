"""Service layer for portal registration review.

A portal account is usable once ``Student.account_status`` is ``approved``
(``api_v2._approved_student``).  Every screen that approves or rejects a
registration (operator inbox, student profile, ``/ideas/`` actions, Django
admin) goes through these helpers so the ``RegistrationRequest``, the linked
``Student``, the student's notification/email and the audit log never drift
apart.

Lock order is always Student → RegistrationRequest, in one transaction.
"""

import logging

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone

from . import mail_outbox
from .audit import create_notification, log_action
from .models import RegistrationRequest, Student


logger = logging.getLogger(__name__)

Status = RegistrationRequest.Status
AccountStatus = Student.AccountStatus

# RegistrationRequest.Status → Student.AccountStatus (same values, separate enums).
ACCOUNT_STATUS_FOR = {
    Status.PENDING: AccountStatus.PENDING,
    Status.APPROVED: AccountStatus.APPROVED,
    Status.REJECTED: AccountStatus.REJECTED,
}


class RegistrationReviewError(ValueError):
    pass


def _status_notice(account_status, note=''):
    """(title, message, action_url) shown to the student for an account status."""
    if account_status == AccountStatus.APPROVED:
        message = 'Qeydiyyatınız təsdiqləndi. Portalın bütün bölmələri artıq sizin üçün açıqdır.'
        if note:
            message = f'{message} Qeyd: {note}'
        return 'Hesabınız təsdiqləndi', message, '/portal/dashboard'
    if account_status == AccountStatus.REJECTED:
        message = 'Qeydiyyat sorğunuz rədd edildi.'
        if note:
            message = f'{message} Səbəb: {note}'
        return 'Qeydiyyatınız rədd edildi', message, '/portal/pending'
    return (
        'Qeydiyyatınız yenidən baxışdadır',
        'Qeydiyyat sorğunuz yenidən baxılma mərhələsinə qaytarıldı.',
        '/portal/pending',
    )


def _email_user(user, *, subject, message, action_url, log_extra):
    """Mirror an in-app notice to the user's email once the transaction commits.

    Same contract as ``student_applications._email_student``: a mail outage is
    logged as a warning and never breaks the review, and SMTP runs off the
    request (``mail_outbox``) so a bulk approval does not wait on it per row.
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
        f'Portala keçid: {link}\n\n'
        'ASOIU Startap və Texnologiya Transferi Ofisi · Innovation Hub\n'
        'Bu məktub avtomatik göndərilib; cavab yazmağa ehtiyac yoxdur.'
    )

    def send():
        try:
            send_mail(f'Innovation Hub · {subject}', body, settings.DEFAULT_FROM_EMAIL, [address])
        except Exception:  # mail outage must never break the review
            logger.warning('registration review email failed', exc_info=True, extra=log_extra)

    mail_outbox.after_commit(send)


def _notify(user, account_status, note, *, log_extra):
    if not user:
        return
    title, message, action_url = _status_notice(account_status, note)
    create_notification(
        message[:255],
        recipient=user,
        title=title,
        notification_type='registration_status',
        action_url=action_url,
    )
    _email_user(user, subject=title, message=message, action_url=action_url, log_extra=log_extra)


def _actor_or_none(actor):
    return actor if actor is not None and getattr(actor, 'is_authenticated', False) else None


def _linked_student_id(registration_request):
    """The RR's student, falling back to the requesting user's student profile."""
    if registration_request.student_id:
        return registration_request.student_id
    if registration_request.created_user_id:
        return Student.objects.filter(user_id=registration_request.created_user_id).values_list('pk', flat=True).first()
    return None


def lock_linked_student(registration_request):
    """Lock the registration's student first, inside the caller's transaction.

    Callers that save the ``RegistrationRequest`` row themselves before calling
    ``review_registration`` (Django admin) must take this lock first to keep
    the Student → RegistrationRequest order and avoid a deadlock with a
    concurrent approval from the student's profile.
    """
    student_id = _linked_student_id(registration_request)
    if student_id:
        Student.objects.select_for_update().filter(pk=student_id).first()


def _review(registration_request, *, status, actor, note, request, notify):
    status = (status or '').strip()
    if status not in Status.values:
        raise RegistrationReviewError('Status yanlışdır.')
    note = (note or '').strip()
    account_status = ACCOUNT_STATUS_FOR[status]

    with transaction.atomic():
        current = RegistrationRequest.objects.filter(pk=registration_request.pk).first()
        if current is None:
            raise RegistrationReviewError('Qeydiyyat sorğusu tapılmadı.')
        student_id = _linked_student_id(current)
        student = Student.objects.select_for_update().filter(pk=student_id).first() if student_id else None
        rr = RegistrationRequest.objects.select_for_update().get(pk=registration_request.pk)
        if rr.student_id and (student is None or rr.student_id != student.pk):
            # Re-linked between the unlocked read and the lock; follow the row.
            student = Student.objects.select_for_update().filter(pk=rr.student_id).first()

        previous_status = rr.status
        previous_note = rr.review_note or ''
        previous_account = student.account_status if student else None

        rr_fields = []
        if status == Status.PENDING:
            # reopening clears the decision; a note typed with it is kept
            if previous_status != Status.PENDING or rr.reviewed_by_id or rr.reviewed_at or previous_note != note:
                rr.status = Status.PENDING
                rr.reviewed_by = None
                rr.reviewed_at = None
                rr.review_note = note
                rr_fields = ['status', 'reviewed_by', 'reviewed_at', 'review_note']
        elif previous_status != status or previous_note != note:
            rr.status = status
            rr.reviewed_by = _actor_or_none(actor)
            rr.reviewed_at = timezone.now()
            rr.review_note = note
            rr_fields = ['status', 'reviewed_by', 'reviewed_at', 'review_note']
        if rr_fields:
            rr.save(update_fields=rr_fields)

        account_changed = bool(student) and previous_account != account_status
        if account_changed:
            student.account_status = account_status
            student.save(update_fields=['account_status'])

        status_changed = previous_status != status
        if not (rr_fields or account_changed):
            changed = False
        else:
            changed = True
            log_action(
                actor,
                'registration.request.review',
                rr,
                changes={
                    'status': {'from': previous_status, 'to': rr.status},
                    'account_status': {'from': previous_account, 'to': student.account_status} if student else None,
                    'student_id': student.pk if student else None,
                    'review_note': rr.review_note,
                },
                request=request,
            )
            if notify and (status_changed or account_changed or (note and status != Status.PENDING)):
                recipient = rr.created_user if rr.created_user_id else (student.user if student and student.user_id else None)
                _notify(
                    recipient,
                    account_status,
                    rr.review_note,
                    log_extra={'registration_request_id': rr.pk, 'user_id': getattr(recipient, 'pk', None)},
                )

    # Keep the caller's instance in step with the row it handed us.
    registration_request.status = rr.status
    registration_request.reviewed_by = rr.reviewed_by
    registration_request.reviewed_at = rr.reviewed_at
    registration_request.review_note = rr.review_note
    return changed


def review_registration(registration_request, *, status, actor, note='', request=None):
    """Approve / reject / reopen one registration and sync the student's account.

    ``status`` is a ``RegistrationRequest.Status`` value.  ``pending`` clears the
    review fields.  Returns ``True`` when anything changed; a repeated identical
    review is a no-op (no notification, no audit row).
    """
    return _review(registration_request, status=status, actor=actor, note=note, request=request, notify=True)


def set_student_account_status(student, *, status, actor, note='', request=None):
    """Change a student's account status from the student's own profile.

    The student's PENDING registration requests are reviewed through
    ``review_registration`` (one notification in total); without one the
    student row is updated, notified and audited directly.  Returns ``True``
    when anything changed.
    """
    status = (status or '').strip()
    if status not in AccountStatus.values:
        raise RegistrationReviewError('Status yanlışdır.')
    note = (note or '').strip()

    with transaction.atomic():
        locked = Student.objects.select_for_update().get(pk=student.pk)
        pending_ids = list(
            RegistrationRequest.objects.filter(student_id=locked.pk, status=Status.PENDING)
            .order_by('created_at', 'id')
            .values_list('pk', flat=True)
        )
        if pending_ids:
            changed = False
            for index, rr_id in enumerate(pending_ids):
                rr = RegistrationRequest(pk=rr_id)
                changed = _review(
                    rr, status=status, actor=actor, note=note, request=request, notify=index == 0,
                ) or changed
            locked.refresh_from_db(fields=['account_status'])
        else:
            previous = locked.account_status
            changed = previous != status
            if changed:
                locked.account_status = status
                locked.save(update_fields=['account_status'])
                log_action(
                    actor,
                    'student.account_status',
                    locked,
                    changes={'account_status': {'from': previous, 'to': status}, 'note': note},
                    request=request,
                )
                recipient = locked.user if locked.user_id else None
                _notify(
                    recipient,
                    status,
                    note,
                    log_extra={'student_id': locked.pk, 'user_id': getattr(recipient, 'pk', None)},
                )

    student.account_status = locked.account_status
    return changed
