"""Product request review: one path for every operator screen.

``/teams/`` and ``/ideas/`` each carried their own copy of the status change and
they had drifted: the ``/teams/`` copy never told the student, and the bulk
action on ``/ideas/`` changed rows with ``queryset.update()``, so nobody was
told and no per-request audit row was written. Every screen now calls
``set_status``.

Rules:
* the row is locked while it changes, so two operators cannot interleave;
* back to ``pending`` clears the reviewer, time and note;
* every save is audited (as before); the requester is notified only when the
  status or the note actually changed, so a re-save does not spam them.

Approval does not move stock: issuing items stays a separate handover.
"""

from django.db import transaction
from django.utils import timezone

from .audit import create_notification, log_action
from .models import ProductRequest


class ProductRequestReviewError(ValueError):
    """The requested status is not one of ``ProductRequest.Status``."""


def parse_id(raw):
    try:
        return int(str(raw).strip())
    except (TypeError, ValueError):
        return None


def set_status(product_request_id, *, actor, status, note=''):
    """Change one request's status. Returns ``(request, changed)``.

    Raises ``ProductRequest.DoesNotExist`` for an unknown id and
    ``ProductRequestReviewError`` for an unknown status.
    """
    if status not in ProductRequest.Status.values:
        raise ProductRequestReviewError(status)
    pk = parse_id(product_request_id)
    if pk is None:
        raise ProductRequest.DoesNotExist

    with transaction.atomic():
        row = ProductRequest.objects.select_for_update().filter(pk=pk).first()
        if row is None:
            raise ProductRequest.DoesNotExist
        before = (row.status, row.review_note)

        if status == ProductRequest.Status.PENDING:
            row.status = ProductRequest.Status.PENDING
            row.reviewed_by = None
            row.reviewed_at = None
            row.review_note = ''
        else:
            row.status = status
            row.reviewed_by = actor
            row.reviewed_at = timezone.now()
            row.review_note = (note or '').strip()
        row.save(update_fields=['status', 'reviewed_by', 'reviewed_at', 'review_note'])

        log_action(
            actor,
            'product.request.status_update',
            row,
            changes={'product_request_id': row.id, 'status': row.status, 'review_note': row.review_note},
        )
        changed = (row.status, row.review_note) != before
        if changed and row.requested_by_id:
            create_notification(
                f'Məhsul sorğusu #{row.id}: {row.get_status_display()}. {row.review_note}'.strip(),
                recipient=row.requested_by,
                title='Məhsul sorğusu yeniləndi',
                notification_type='product_request',
                action_url='/portal/resources',
            )
    return row, changed
