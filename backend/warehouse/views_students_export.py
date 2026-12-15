"""Operator panel: students contact CSV export (UTF-8 with BOM for Excel)."""

from django.contrib.auth.decorators import login_required
from django.db.models import Prefetch, Q
from django.http import HttpResponseForbidden
from django.utils import timezone

from .csv_utils import csv_response
from .models import Student, TeamMembership
from .permissions import ROLE_ADMIN, ROLE_OPERATOR, can_access_section, user_in_group


def _can_export_students(user):
    if hasattr(user, 'student_profile') and not (user.is_superuser or user.is_staff):
        return False
    if not can_access_section(user, 'students'):
        return False
    # Contact data (email/phone) is limited to staff, Admin and Operator accounts.
    return user.is_superuser or user.is_staff or user_in_group(user, [ROLE_ADMIN, ROLE_OPERATOR])


@login_required
def students_export_csv(request):
    if not _can_export_students(request.user):
        return HttpResponseForbidden('Bu əməliyyat üçün icazə yoxdur.')
    students = Student.objects.select_related('team').prefetch_related(
        Prefetch(
            'team_memberships',
            queryset=TeamMembership.objects.filter(is_active=True).select_related('team').order_by('-is_primary', 'id'),
            to_attr='active_memberships',
        )
    )
    q = (request.GET.get('q') or '').strip()
    faculty = (request.GET.get('faculty') or '').strip()
    specialty = (request.GET.get('specialty') or '').strip()
    account_status = (request.GET.get('account_status') or '').strip()
    if q:
        students = students.filter(
            Q(full_name__icontains=q) | Q(father_name__icontains=q)
            | Q(student_card_number__icontains=q) | Q(group_number__icontains=q)
            | Q(email__icontains=q) | Q(phone__icontains=q)
            | Q(team_memberships__team__name__icontains=q)
        ).distinct()
    if faculty:
        students = students.filter(faculty=faculty)
    if specialty:
        students = students.filter(specialty=specialty)
    if account_status in Student.AccountStatus.values:
        students = students.filter(account_status=account_status)

    header = [
        'Ad Soyad', 'Ata adı', 'Tələbə bileti', 'Email', 'Telefon', 'Fakültə', 'İxtisas', 'Qrup',
        'Hesab statusu', 'Komanda', 'Yaradılma tarixi',
    ]

    def team_names(student):
        names = [row.team.name for row in student.active_memberships]
        if not names and student.team_id:
            names = [student.team.name]
        return '; '.join(dict.fromkeys(names))

    rows = (
        [
            student.full_name,
            student.father_name,
            student.student_card_number,
            student.email,
            student.phone,
            student.faculty,
            student.specialty,
            student.group_number,
            student.get_account_status_display(),
            team_names(student),
            student.created_at,
        ]
        for student in students.order_by('full_name', 'id')
    )
    return csv_response(f'telebeler-{timezone.localdate():%Y%m%d}.csv', header, rows)
