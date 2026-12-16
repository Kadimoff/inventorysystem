from datetime import timedelta

from django.contrib.auth.decorators import login_required
from django.db.models import Count, F, Q
from django.db.models.functions import TruncMonth
from django.http import HttpResponseForbidden
from django.shortcuts import render
from django.utils import timezone

from .models import (
    Idea,
    IncubationProgram,
    ProductRequest,
    ProgramApplication,
    RegistrationRequest,
    Student,
    StudentApplication,
    Team,
    TeamRequest,
)
from . import student_applications as application_service
from .permissions import role_flags


def _shift_month(year, month, delta):
    """Shift (year, month) by `delta` calendar months."""
    total = (year * 12 + (month - 1)) + delta
    new_year, new_month_zero = divmod(total, 12)
    return new_year, new_month_zero + 1


def _status_counts_for_period(model_cls, date_field, since):
    """Return {status: count} for `model_cls` filtered by `date_field >= since`."""
    rows = (
        model_cls.objects
        .filter(**{f'{date_field}__gte': since})
        .values('status')
        .annotate(total=Count('id'))
    )
    return {row['status']: row['total'] for row in rows}


def _build_flow_row(label, counts, status_groups):
    """Build a normalized row for the 'Müraciət axını' table."""
    row = {'label': label, 'total': sum(counts.values())}
    for col_key, statuses in status_groups:
        if statuses is None:
            row[col_key] = None
        else:
            row[col_key] = sum(counts.get(s, 0) for s in statuses)
    return row


@login_required
def tto_dashboard(request):
    flags = role_flags(request.user)
    if flags.get('is_student') and not flags.get('is_admin') and not flags.get('is_operator'):
        return HttpResponseForbidden('Bu səhifəyə giriş icazəniz yoxdur.')

    range_param = request.GET.get('range', '90')
    if range_param not in {'30', '90', '365'}:
        range_param = '90'
    range_days = int(range_param)

    now = timezone.now()
    since = now - timedelta(days=range_days)

    # ── KPI strip ──
    kpi = {
        'pending_registrations': RegistrationRequest.objects.filter(
            status=RegistrationRequest.Status.PENDING
        ).count(),
        'waiting_applications': StudentApplication.objects.filter(
            status__in=[StudentApplication.Status.SUBMITTED, StudentApplication.Status.IN_REVIEW]
        ).count(),
        'pending_program_apps': ProgramApplication.objects.filter(
            status=ProgramApplication.Status.PENDING
        ).count(),
        'pending_product_requests': ProductRequest.objects.filter(
            status=ProductRequest.Status.PENDING
        ).count(),
        'active_programs': IncubationProgram.objects.filter(
            status=IncubationProgram.Status.ACTIVE
        ).count(),
        'approved_students': Student.objects.filter(
            account_status=Student.AccountStatus.APPROVED
        ).count(),
        'total_teams': Team.objects.count(),
    }

    # ── Müraciət axını (period-filtered) ──
    sa_counts = _status_counts_for_period(StudentApplication, 'created_at', since)
    pa_counts = _status_counts_for_period(ProgramApplication, 'applied_at', since)
    rr_counts = _status_counts_for_period(RegistrationRequest, 'created_at', since)
    pr_counts = _status_counts_for_period(ProductRequest, 'created_at', since)
    tr_counts = _status_counts_for_period(TeamRequest, 'created_at', since)

    flow_rows = [
        _build_flow_row(
            'Elektron müraciətlər',
            sa_counts,
            [
                ('draft', [StudentApplication.Status.DRAFT]),
                ('pending', [StudentApplication.Status.SUBMITTED]),
                ('in_review', [StudentApplication.Status.IN_REVIEW, StudentApplication.Status.NEEDS_INFO]),
                ('approved', [StudentApplication.Status.APPROVED, StudentApplication.Status.COMPLETED]),
                ('rejected', [StudentApplication.Status.REJECTED]),
                ('other', [StudentApplication.Status.WITHDRAWN]),
            ],
        ),
        _build_flow_row(
            'Proqram müraciətləri',
            pa_counts,
            [
                ('draft', [ProgramApplication.Status.DRAFT]),
                ('pending', [ProgramApplication.Status.PENDING]),
                ('in_review', None),
                ('approved', [ProgramApplication.Status.APPROVED]),
                ('rejected', [ProgramApplication.Status.REJECTED]),
                ('other', [ProgramApplication.Status.WAITLISTED, ProgramApplication.Status.WITHDRAWN]),
            ],
        ),
        _build_flow_row(
            'Qeydiyyat sorğuları',
            rr_counts,
            [
                ('draft', None),
                ('pending', [RegistrationRequest.Status.PENDING]),
                ('in_review', None),
                ('approved', [RegistrationRequest.Status.APPROVED]),
                ('rejected', [RegistrationRequest.Status.REJECTED]),
                ('other', None),
            ],
        ),
        _build_flow_row(
            'Məhsul sorğuları',
            pr_counts,
            [
                ('draft', None),
                ('pending', [ProductRequest.Status.PENDING]),
                ('in_review', None),
                ('approved', [ProductRequest.Status.APPROVED]),
                ('rejected', [ProductRequest.Status.REJECTED]),
                ('other', None),
            ],
        ),
        _build_flow_row(
            'Komanda sorğuları',
            tr_counts,
            [
                ('draft', None),
                ('pending', [TeamRequest.Status.PENDING]),
                ('in_review', None),
                ('approved', [TeamRequest.Status.APPROVED]),
                ('rejected', [TeamRequest.Status.REJECTED]),
                ('other', None),
            ],
        ),
    ]

    # ── Electronic applications by category (horizontal bar chart) ──
    category_label_map = dict(StudentApplication.Category.choices)
    category_rows = (
        StudentApplication.objects
        .filter(created_at__gte=since)
        .values('category')
        .annotate(total=Count('id'))
        .order_by('-total', 'category')
    )
    category_chart_data = {
        'labels': [category_label_map.get(row['category'], row['category']) for row in category_rows],
        'values': [row['total'] for row in category_rows],
    }

    # ── SLA (StudentApplication waiting) ──
    waiting_apps_qs = StudentApplication.objects.filter(
        status__in=[StudentApplication.Status.SUBMITTED, StudentApplication.Status.IN_REVIEW]
    )
    # same definition as the inbox's "waiting" filter the badges link to
    sla_over_3_days = application_service.waiting_longer_than(StudentApplication.objects.all(), 3, now).count()
    sla_over_7_days = application_service.waiting_longer_than(StudentApplication.objects.all(), 7, now).count()

    oldest_waiting_qs = (
        waiting_apps_qs
        .select_related('student')
        .order_by(F('submitted_at').asc(nulls_last=True), 'created_at')[:10]
    )
    oldest_waiting = []
    for app in oldest_waiting_qs:
        days_waiting = max(0, (now - app.submitted_at).days) if app.submitted_at else None
        oldest_waiting.append({
            'id': app.id,
            'reference': app.reference,
            'title': app.title,
            'student_name': app.student.full_name if app.student_id else '—',
            'category_label': app.get_category_display(),
            'submitted_at': app.submitted_at,
            'days_waiting': days_waiting,
        })

    # ── Monthly trend (last 12 months) ──
    local_today = timezone.localdate()
    month_keys = [_shift_month(local_today.year, local_today.month, offset) for offset in range(-11, 1)]
    first_year, first_month = month_keys[0]
    twelve_months_start = timezone.make_aware(
        timezone.datetime(first_year, first_month, 1, 0, 0, 0)
    )

    def _monthly_map(model_cls, date_field):
        rows = (
            model_cls.objects
            .filter(**{f'{date_field}__gte': twelve_months_start})
            .annotate(month=TruncMonth(date_field))
            .values('month')
            .annotate(total=Count('id'))
        )
        result = {}
        for row in rows:
            m = row['month']
            if m is not None:
                local_m = timezone.localtime(m) if timezone.is_aware(m) else m
                result[(local_m.year, local_m.month)] = row['total']
        return result

    sa_monthly = _monthly_map(StudentApplication, 'created_at')
    pa_monthly = _monthly_map(ProgramApplication, 'applied_at')
    rr_monthly = _monthly_map(RegistrationRequest, 'created_at')

    az_months = {
        1: 'Yan', 2: 'Fev', 3: 'Mar', 4: 'Apr', 5: 'May', 6: 'İyn',
        7: 'İyl', 8: 'Avq', 9: 'Sen', 10: 'Okt', 11: 'Noy', 12: 'Dek',
    }
    trend_chart_data = {
        'labels': [f'{az_months[m]} {y}' for (y, m) in month_keys],
        'student_applications': [sa_monthly.get(k, 0) for k in month_keys],
        'program_applications': [pa_monthly.get(k, 0) for k in month_keys],
        'registration_requests': [rr_monthly.get(k, 0) for k in month_keys],
    }

    # ── Program pipeline (active or draft) ──
    program_pipeline = list(
        IncubationProgram.objects
        .filter(status__in=[IncubationProgram.Status.ACTIVE, IncubationProgram.Status.DRAFT])
        .annotate(
            pending_count=Count('applications', filter=Q(applications__status=ProgramApplication.Status.PENDING)),
            approved_count=Count('applications', filter=Q(applications__status=ProgramApplication.Status.APPROVED)),
            rejected_count=Count('applications', filter=Q(applications__status=ProgramApplication.Status.REJECTED)),
            waitlisted_count=Count('applications', filter=Q(applications__status=ProgramApplication.Status.WAITLISTED)),
        )
        .order_by('status', 'application_deadline', 'name')
    )

    # ── Idea pipeline ──
    idea_raw = {
        row['status']: row['total']
        for row in Idea.objects.values('status').annotate(total=Count('id'))
    }
    idea_pipeline = [
        {'code': code, 'label': label, 'count': idea_raw.get(code, 0)}
        for code, label in Idea.Status.choices
    ]
    total_ideas = sum(item['count'] for item in idea_pipeline)

    # ── Teams ──
    top_teams = list(
        Team.objects
        .annotate(
            member_count=Count(
                'memberships',
                filter=Q(memberships__is_active=True),
                distinct=True,
            ),
            idea_count=Count('ideas', distinct=True),
        )
        .order_by('-member_count', 'name')[:5]
    )
    teams_with_ideas_count = Team.objects.filter(ideas__isnull=False).distinct().count()

    # ── Student data quality (approved students) ──
    student_quality = Student.objects.filter(
        account_status=Student.AccountStatus.APPROVED
    ).aggregate(
        total_approved=Count('id'),
        missing_phone=Count('id', filter=Q(phone='') | Q(phone__isnull=True)),
        missing_faculty=Count('id', filter=Q(faculty='') | Q(faculty__isnull=True)),
        missing_email=Count('id', filter=Q(email='') | Q(email__isnull=True)),
    )

    context = {
        'active_page': 'tto_dashboard',
        'range_param': range_param,
        'range_days': range_days,
        'kpi': kpi,
        'flow_rows': flow_rows,
        'category_chart_data': category_chart_data,
        'has_category_data': bool(category_chart_data['labels']),
        'sla_over_3_days': sla_over_3_days,
        'sla_over_7_days': sla_over_7_days,
        'oldest_waiting': oldest_waiting,
        'trend_chart_data': trend_chart_data,
        'program_pipeline': program_pipeline,
        'idea_pipeline': idea_pipeline,
        'total_ideas': total_ideas,
        'top_teams': top_teams,
        'teams_with_ideas_count': teams_with_ideas_count,
        'student_quality': student_quality,
    }
    return render(request, 'warehouse/tto_dashboard.html', context)
