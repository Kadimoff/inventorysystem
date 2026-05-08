from __future__ import annotations

from django.db import transaction
from django.utils import timezone

from warehouse.models import Student, Team, TeamRequest


class TeamRequestError(ValueError):
    pass


def normalize_student_names(raw_names) -> list[str]:
    normalized = []
    seen = set()
    for raw_name in raw_names or []:
        full_name = (raw_name or '').strip()
        if not full_name:
            continue
        key = full_name.casefold()
        if key in seen:
            continue
        seen.add(key)
        normalized.append(full_name)
    return normalized


def create_team_request(
    *,
    name: str,
    startup_names: str = '',
    description: str = '',
    student_names=None,
    requested_by=None,
) -> TeamRequest:
    team_name = (name or '').strip()
    if not team_name:
        raise TeamRequestError('Komanda adı boş ola bilməz.')

    startup_value = (startup_names or '').strip()
    description_value = (description or '').strip()
    students = normalize_student_names(student_names or [])

    return TeamRequest.objects.create(
        name=team_name,
        startup_names=startup_value,
        description=description_value,
        student_names=students,
        requested_by=requested_by if requested_by and requested_by.is_authenticated else None,
        status=TeamRequest.Status.PENDING,
    )


def approve_team_request(*, team_request: TeamRequest, reviewed_by, review_note: str = '') -> tuple[TeamRequest, Team]:
    if team_request.status != TeamRequest.Status.PENDING:
        raise TeamRequestError('Sorğu artıq emal edilib.')

    if Team.objects.filter(name__iexact=team_request.name).exists():
        raise TeamRequestError('Bu adda komanda artıq mövcuddur.')

    note = (review_note or '').strip()
    with transaction.atomic():
        team = Team.objects.create(
            name=team_request.name,
            startup_names=team_request.startup_names or '',
            description=team_request.description or '',
        )

        for full_name in normalize_student_names(team_request.student_names):
            student = Student.objects.filter(full_name__iexact=full_name).order_by('id').first()
            if student:
                if student.team_id != team.id:
                    student.team = team
                    student.save(update_fields=['team'])
            else:
                Student.objects.create(
                    full_name=full_name,
                    team=team,
                    is_active=True,
                )

        team_request.status = TeamRequest.Status.APPROVED
        team_request.approved_team = team
        team_request.reviewed_by = reviewed_by if reviewed_by and reviewed_by.is_authenticated else None
        team_request.reviewed_at = timezone.now()
        team_request.review_note = note
        team_request.save(
            update_fields=[
                'status',
                'approved_team',
                'reviewed_by',
                'reviewed_at',
                'review_note',
            ]
        )
    return team_request, team


def reject_team_request(*, team_request: TeamRequest, reviewed_by, review_note: str = '') -> TeamRequest:
    if team_request.status != TeamRequest.Status.PENDING:
        raise TeamRequestError('Sorğu artıq emal edilib.')

    team_request.status = TeamRequest.Status.REJECTED
    team_request.reviewed_by = reviewed_by if reviewed_by and reviewed_by.is_authenticated else None
    team_request.reviewed_at = timezone.now()
    team_request.review_note = (review_note or '').strip()
    team_request.save(update_fields=['status', 'reviewed_by', 'reviewed_at', 'review_note'])
    return team_request
