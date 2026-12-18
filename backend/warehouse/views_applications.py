"""Operator panel: unified "Müraciətlər" inbox.

One inbox for every kind of student request the system records, plus the
full review screen and CSV export for electronic applications
(``StudentApplication``).  Kept out of ``views.py`` on purpose.
"""

from datetime import datetime
from functools import wraps
from pathlib import Path
from urllib.parse import urlencode

from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.http import FileResponse, Http404, HttpResponse, HttpResponseForbidden, QueryDict
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from . import application_receipts
from . import registrations as registration_service
from . import student_applications as application_service
from .csv_utils import csv_response
from .models import (
    Center,
    IncubationProgram,
    ProductRequest,
    ProgramApplication,
    RegistrationRequest,
    StudentApplication,
    TeamRequest,
)
from .permissions import ROLE_ADMIN, ROLE_OPERATOR, can_access_section, user_in_group


SECTION = 'applications'
PAGE_SIZE = 30

TABS = [
    ('electronic', 'Elektron müraciətlər'),
    ('reservation', 'Rezervasiyalar'),
    ('program', 'Proqram müraciətləri'),
    ('registration', 'Qeydiyyat sorğuları'),
    ('product', 'Məhsul sorğuları'),
    ('team', 'Komanda sorğuları'),
]

REVIEW_STATUS_MESSAGES = {
    'updated': ('success', 'Müraciət yeniləndi.'),
    'nochange': ('info', 'Dəyişiklik edilmədi.'),
    'invalid_transition': ('error', 'Bu status keçidi mümkün deyil.'),
    'invalid_priority': ('error', 'Prioritet yanlışdır.'),
    'invalid_assignee': ('error', 'Məsul şəxs tapılmadı.'),
    'conflict': ('error', 'Müraciət siz səhifəni açandan sonra dəyişib. Aşağıdakı cari vəziyyətə baxıb yenidən yadda saxlayın.'),
}

# Flash for the inline registration review buttons (``?reviewed=<code>``; ``status`` is the list filter).
REGISTRATION_REVIEW_MESSAGES = {
    'approved': ('success', 'Qeydiyyat təsdiqləndi. Tələbə portala tam giriş əldə etdi və bildiriş aldı.'),
    'rejected': ('success', 'Qeydiyyat rədd edildi. Tələbəyə bildiriş göndərildi.'),
    'nochange': ('info', 'Dəyişiklik edilmədi: sorğu artıq bu statusdadır.'),
    'invalid': ('error', 'Əməliyyat yanlışdır.'),
}
REGISTRATION_DECISIONS = {
    'approve': RegistrationRequest.Status.APPROVED,
    'reject': RegistrationRequest.Status.REJECTED,
}
# Tabs listing ``StudentApplication`` rows (queues, priorities, assignees apply to both).
APPLICATION_TABS = {'electronic', 'reservation'}
INBOX_RETURN_KEYS = ('status', 'category', 'priority', 'waiting', 'assignee', 'q', 'page')
FILTER_KEYS = ('tab', 'status', 'category', 'priority', 'waiting', 'assignee', 'q')
WAITING_CHOICES = {str(days): f'{days} gündən çox gözləyir' for days in application_service.WAITING_THRESHOLDS}
ASSIGNEE_CHOICES = {'me': 'Mənə təyin olunub', 'none': 'Təyin olunmayıb'}


def _is_portal_student(user):
    return hasattr(user, 'student_profile') and not (user.is_superuser or user.is_staff)


def can_review_registrations(user):
    """Same rule as the ``/ideas/`` registration actions: Admin group or superuser."""
    return user_in_group(user, [ROLE_ADMIN])


def section_required(section):
    """Require login + web section access; portal students are always refused."""

    def decorator(view_func):
        @wraps(view_func)
        def wrapped(request, *args, **kwargs):
            user = request.user
            if _is_portal_student(user) or not can_access_section(user, section):
                return HttpResponseForbidden('Bu bölmə üçün icazə yoxdur.')
            return view_func(request, *args, **kwargs)

        return login_required(wrapped)

    return decorator


def pending_application_counts():
    return {
        'electronic': StudentApplication.objects.filter(
            status__in=application_service.PENDING_STATUSES,
        ).exclude(category=StudentApplication.Category.RESERVATION).count(),
        'reservation': StudentApplication.objects.filter(
            status__in=application_service.PENDING_STATUSES, category=StudentApplication.Category.RESERVATION,
        ).count(),
        'program': ProgramApplication.objects.filter(status=ProgramApplication.Status.PENDING).count(),
        'registration': RegistrationRequest.objects.filter(status=RegistrationRequest.Status.PENDING).count(),
        'product': ProductRequest.objects.filter(status=ProductRequest.Status.PENDING).count(),
        'team': TeamRequest.objects.filter(status=TeamRequest.Status.PENDING).count(),
    }


def pending_application_total():
    return sum(pending_application_counts().values())


def _user_display(user):
    """Requester name; prefers the linked student profile (select_related it to avoid extra queries)."""
    if not user:
        return ''
    student = getattr(user, 'student_profile', None) if hasattr(user, 'student_profile') else None
    if student:
        return student.full_name
    return _staff_display(user)


def _staff_display(user):
    if not user:
        return ''
    return user.get_full_name() or user.username


def _staff_users():
    return (
        User.objects.filter(is_active=True)
        .filter(Q(is_superuser=True) | Q(is_staff=True) | Q(groups__name__in=[ROLE_ADMIN, ROLE_OPERATOR]))
        .distinct()
        .order_by('first_name', 'last_name', 'username')
    )


# ── Per-kind inbox definitions ──

def _electronic_queryset(params):
    qs = application_service.staff_visible(StudentApplication.objects.all()).select_related(
        'student', 'team', 'assigned_to',
    )
    if params['tab'] == 'reservation':
        # the category filter of this tab is the space (center slug)
        qs = qs.filter(category=StudentApplication.Category.RESERVATION).select_related('reservation__center')
        if params['category']:
            qs = qs.filter(reservation__center__slug=params['category'])
    else:
        qs = qs.exclude(category=StudentApplication.Category.RESERVATION)
        if params['category'] in StudentApplication.Category.values:
            qs = qs.filter(category=params['category'])
    if params['priority'] in StudentApplication.Priority.values:
        qs = qs.filter(priority=params['priority'])
    if params.get('waiting') in WAITING_CHOICES:
        qs = application_service.waiting_longer_than(qs, int(params['waiting']))
    if params.get('assignee') == 'me':
        qs = qs.filter(assigned_to_id=params.get('viewer_id'))
    elif params.get('assignee') == 'none':
        qs = qs.filter(assigned_to__isnull=True)
    q = params['q']
    if q:
        qs = qs.filter(
            Q(reference__icontains=q)
            | Q(title__icontains=q)
            | Q(student__full_name__icontains=q)
            | Q(student__email__icontains=q)
            | Q(student__student_card_number__icontains=q)
            | Q(contact_email__icontains=q)
            | Q(reservation__full_name__icontains=q)
            | Q(reservation__team_name__icontains=q)
        )
    return qs.order_by('-created_at', '-id')


def _electronic_row(row):
    return {
        'id': row.id,
        'reference': row.reference,
        'title': row.title,
        'person': row.student.full_name if row.student_id else '—',
        'email': row.contact_email or (row.student.email if row.student_id else ''),
        'category': row.get_category_display(),
        'status': row.status,
        'status_label': row.get_status_display(),
        'priority': row.priority,
        'priority_label': row.get_priority_display(),
        'assignee': _staff_display(row.assigned_to),
        'created_at': row.submitted_at or row.created_at,
        'waiting_days': application_service.waiting_days(row),
        'links': [{'url': f'/applications/{row.id}/', 'label': 'Bax'}],
    }


def _reservation_row(row):
    data = _electronic_row(row)
    details = getattr(row, 'reservation', None)
    if details is not None:
        data['person'] = details.full_name
        data['email'] = details.email
        center = details.center.short_name or details.center.name
        data['category'] = f'{center} · {details.get_mode_display()}'
    return data


def _program_queryset(params):
    qs = ProgramApplication.objects.exclude(status=ProgramApplication.Status.DRAFT).select_related(
        'program', 'student', 'team',
    )
    if params['category'].isdigit():
        qs = qs.filter(program_id=int(params['category']))
    q = params['q']
    if q:
        qs = qs.filter(
            Q(student__full_name__icontains=q)
            | Q(student__email__icontains=q)
            | Q(student__student_card_number__icontains=q)
            | Q(program__name__icontains=q)
            | Q(team__name__icontains=q)
        )
    return qs.order_by('-applied_at', '-id')


def _program_row(row):
    links = [{'url': f'/programs/{row.program_id}/', 'label': 'Proqramda bax'}]
    if row.student_id:
        links.append({'url': f'/students/{row.student_id}/', 'label': 'Tələbə'})
    return {
        'id': row.id,
        'reference': f'PRQ-{row.id}',
        'title': row.program.name,
        'person': row.student.full_name if row.student_id else '—',
        'email': row.student.email if row.student_id else '',
        'category': row.team.name if row.team_id else 'Fərdi',
        'status': row.status,
        'status_label': row.get_status_display(),
        'created_at': row.submitted_at or row.applied_at,
        'links': links,
    }


def _registration_queryset(params):
    qs = RegistrationRequest.objects.select_related('student', 'created_user')
    q = params['q']
    if q:
        qs = qs.filter(
            Q(first_name__icontains=q)
            | Q(last_name__icontains=q)
            | Q(father_name__icontains=q)
            | Q(email__icontains=q)
            | Q(student_card_number__icontains=q)
            | Q(phone__icontains=q)
        )
    return qs.order_by('-created_at', '-id')


def _registration_row(row):
    links = [{'url': '/ideas/', 'label': 'Baxış ekranı'}]
    if row.student_id:
        links.append({'url': f'/students/{row.student_id}/', 'label': 'Tələbə'})
    details = ' · '.join(part for part in [row.student_card_number, row.faculty, row.group_number] if part)
    return {
        'id': row.id,
        'reference': f'QYD-{row.id}',
        'title': details or row.student_card_number,
        'person': f'{row.first_name} {row.last_name}'.strip(),
        'email': row.email,
        'category': row.phone or '',
        'status': row.status,
        'status_label': row.get_status_display(),
        'created_at': row.created_at,
        'links': links,
        'review_url': (
            f'/applications/registration/{row.id}/review/'
            if row.status == RegistrationRequest.Status.PENDING else ''
        ),
    }


def _product_queryset(params):
    qs = ProductRequest.objects.select_related('requested_by', 'requested_by__student_profile', 'team').prefetch_related('items')
    if params['category'] in ProductRequest.RequestedDuration.values:
        qs = qs.filter(requested_duration=params['category'])
    q = params['q']
    if q:
        qs = qs.filter(
            Q(requested_by__username__icontains=q)
            | Q(requested_by__email__icontains=q)
            | Q(requested_by__first_name__icontains=q)
            | Q(requested_by__last_name__icontains=q)
            | Q(requested_by__student_profile__full_name__icontains=q)
            | Q(team__name__icontains=q)
            | Q(items__product_name__icontains=q)
            | Q(items__sku__icontains=q)
        ).distinct()
    return qs.order_by('-created_at', '-id')


def _product_row(row):
    items = list(row.items.all())
    summary = ', '.join(f'{item.product_name} × {item.quantity}' for item in items[:3])
    if len(items) > 3:
        summary += f' (+{len(items) - 3})'
    return {
        'id': row.id,
        'reference': f'MHS-{row.id}',
        'title': summary or 'Məhsul sorğusu',
        'person': _user_display(row.requested_by) or '—',
        'email': row.requested_by.email if row.requested_by_id else '',
        'category': row.get_requested_duration_display(),
        'status': row.status,
        'status_label': row.get_status_display(),
        'created_at': row.created_at,
        'links': [{'url': '/teams/', 'label': 'Baxış ekranı'}],
    }


def _team_queryset(params):
    qs = TeamRequest.objects.select_related('requested_by', 'requested_by__student_profile', 'approved_team')
    q = params['q']
    if q:
        qs = qs.filter(
            Q(name__icontains=q)
            | Q(startup_names__icontains=q)
            | Q(requested_by__username__icontains=q)
            | Q(requested_by__email__icontains=q)
            | Q(requested_by__student_profile__full_name__icontains=q)
        )
    return qs.order_by('-created_at', '-id')


def _team_row(row):
    links = [{'url': '/teams/', 'label': 'Baxış ekranı'}]
    if row.approved_team_id:
        links.append({'url': f'/teams/{row.approved_team_id}/', 'label': 'Komanda'})
    return {
        'id': row.id,
        'reference': f'KMD-{row.id}',
        'title': row.name + (f' · {row.startup_names}' if row.startup_names else ''),
        'person': _user_display(row.requested_by) or '—',
        'email': row.requested_by.email if row.requested_by_id else '',
        'category': '',
        'status': row.status,
        'status_label': row.get_status_display(),
        'created_at': row.created_at,
        'links': links,
    }


def _kind_config(tab):
    if tab == 'program':
        return {
            'queryset': _program_queryset,
            'row': _program_row,
            'statuses': [c for c in ProgramApplication.Status.choices if c[0] != ProgramApplication.Status.DRAFT],
            'categories': [(str(p.id), p.name) for p in IncubationProgram.objects.order_by('-created_at')[:100]],
            'category_label': 'Proqram',
            'column_label': 'Komanda',
        }
    if tab == 'registration':
        return {
            'queryset': _registration_queryset,
            'row': _registration_row,
            'statuses': RegistrationRequest.Status.choices,
            'categories': [],
            'category_label': '',
            'column_label': 'Telefon',
        }
    if tab == 'product':
        return {
            'queryset': _product_queryset,
            'row': _product_row,
            'statuses': ProductRequest.Status.choices,
            'categories': ProductRequest.RequestedDuration.choices,
            'category_label': 'Müddət',
            'column_label': 'Müddət',
        }
    if tab == 'reservation':
        return {
            'queryset': _electronic_queryset,
            'row': _reservation_row,
            'statuses': [c for c in StudentApplication.Status.choices if c[0] != StudentApplication.Status.DRAFT],
            'categories': list(Center.objects.values_list('slug', 'name')),
            'category_label': 'Məkan',
            'column_label': 'Məkan',
        }
    if tab == 'team':
        return {
            'queryset': _team_queryset,
            'row': _team_row,
            'statuses': TeamRequest.Status.choices,
            'categories': [],
            'category_label': '',
            'column_label': '',
        }
    return {
        'queryset': _electronic_queryset,
        'row': _electronic_row,
        'statuses': [c for c in StudentApplication.Status.choices if c[0] != StudentApplication.Status.DRAFT],
        'categories': StudentApplication.Category.choices,
        'category_label': 'Kateqoriya',
        'column_label': 'Kateqoriya',
    }


def _inbox_params(request):
    tab = (request.GET.get('tab') or 'electronic').strip()
    if tab not in dict(TABS):
        tab = 'electronic'
    return {
        'tab': tab,
        'status': (request.GET.get('status') or '').strip(),
        'category': (request.GET.get('category') or '').strip(),
        'priority': (request.GET.get('priority') or '').strip(),
        'waiting': _choice(request.GET.get('waiting'), WAITING_CHOICES) if tab in APPLICATION_TABS else '',
        'assignee': _choice(request.GET.get('assignee'), ASSIGNEE_CHOICES) if tab in APPLICATION_TABS else '',
        'q': (request.GET.get('q') or '').strip()[:120],
        'viewer_id': request.user.id,
    }


def _choice(raw, choices):
    value = (raw or '').strip()
    return value if value in choices else ''


def _queue_chips(params):
    """Electronic tab: "waiting too long" and "assigned to" shortcuts, counted under the other filters."""
    if params['tab'] not in APPLICATION_TABS:
        return []
    base = {key: params[key] for key in FILTER_KEYS}
    unqueued = {**params, 'waiting': '', 'assignee': ''}
    chips = []
    for key, choices in (('waiting', WAITING_CHOICES), ('assignee', ASSIGNEE_CHOICES)):
        for value, label in choices.items():
            chips.append({
                'value': f'{key}={value}',
                'label': label,
                'count': _electronic_queryset({**unqueued, key: value}).count(),
                'active': params[key] == value,
                'url': '?' + _query_string({**base, 'status': '', 'waiting': '', 'assignee': '', key: value}),
            })
    return chips


def _query_string(params, **overrides):
    merged = {**params, **overrides}
    return urlencode({key: value for key, value in merged.items() if value})


@section_required(SECTION)
def applications_inbox(request):
    params = _inbox_params(request)
    config = _kind_config(params['tab'])
    base_qs = config['queryset'](params)

    raw_counts = {row['status']: row['n'] for row in base_qs.order_by().values('status').annotate(n=Count('id', distinct=True))}
    status_counts = [
        {'value': value, 'label': label, 'count': raw_counts.get(value, 0)}
        for value, label in config['statuses']
    ]
    filtered_qs = base_qs
    if params['status'] in dict(config['statuses']):
        filtered_qs = filtered_qs.filter(status=params['status'])
    else:
        params['status'] = ''

    paginator = Paginator(filtered_qs, PAGE_SIZE)
    page = paginator.get_page(request.GET.get('page'))
    rows = [config['row'](row) for row in page.object_list]

    pending = pending_application_counts()
    tabs = [
        {'value': value, 'label': label, 'pending': pending.get(value, 0), 'url': f'?tab={value}'}
        for value, label in TABS
    ]
    filter_params = {key: params[key] for key in FILTER_KEYS}
    context = {
        'active_page': 'applications',
        'params': params,
        'tabs': tabs,
        'tab_label': dict(TABS)[params['tab']],
        'rows': rows,
        'page': page,
        'paginator': paginator,
        'status_counts': status_counts,
        'all_count': sum(raw_counts.values()),
        'categories': config['categories'],
        'category_label': config['category_label'],
        'column_label': config['column_label'],
        'priorities': StudentApplication.Priority.choices if params['tab'] in APPLICATION_TABS else [],
        'queue_chips': _queue_chips(params),
        'waiting_choices': WAITING_CHOICES.items() if params['tab'] in APPLICATION_TABS else [],
        'assignee_choices': ASSIGNEE_CHOICES.items() if params['tab'] in APPLICATION_TABS else [],
        'queue_clear_query': _query_string(filter_params, waiting='', assignee='', page=''),
        'pending_total': sum(pending.values()),
        'pending': pending,
        'status_query': _query_string(filter_params, status='', page=''),
        'page_query': _query_string(filter_params),
        'export_query': _query_string({k: v for k, v in filter_params.items() if k != 'tab' or v == 'reservation'}),
        'can_review': params['tab'] == 'registration' and can_review_registrations(request.user),
        'return_query': _query_string(filter_params, page=page.number if page.number > 1 else ''),
        'flash': REGISTRATION_REVIEW_MESSAGES.get(request.GET.get('reviewed') or '') if params['tab'] == 'registration' else None,
    }
    return render(request, 'warehouse/applications_inbox.html', context)


def _registration_return_url(raw_query, code):
    """Back to the registration tab, keeping only known list filters (no open redirect)."""
    posted = QueryDict(raw_query or '')
    params = {'tab': 'registration'}
    for key in INBOX_RETURN_KEYS:
        value = (posted.get(key) or '').strip()[:120]
        if value:
            params[key] = value
    params['reviewed'] = code
    return f'/applications/?{urlencode(params)}'


@section_required(SECTION)
@require_POST
def registration_review(request, pk):
    """Inline approve / reject of a portal registration from the inbox."""
    if not can_review_registrations(request.user):
        return HttpResponseForbidden('Qeydiyyatı təsdiqləmək üçün icazə yoxdur.')
    registration = get_object_or_404(RegistrationRequest, pk=pk)
    raw_query = request.POST.get('return_query') or ''
    new_status = REGISTRATION_DECISIONS.get((request.POST.get('decision') or '').strip())
    if not new_status:
        return redirect(_registration_return_url(raw_query, 'invalid'))
    changed = registration_service.review_registration(
        registration,
        status=new_status,
        actor=request.user,
        note=(request.POST.get('review_note') or '').strip()[:500],
        request=request,
    )
    return redirect(_registration_return_url(raw_query, new_status if changed else 'nochange'))


def _get_reviewable(pk):
    application = get_object_or_404(
        StudentApplication.objects.select_related(
            'student', 'student__user', 'team', 'assigned_to', 'reservation', 'reservation__center',
        ),
        pk=pk,
    )
    if not application_service.is_staff_visible(application):
        # Drafts are private to the student until submitted.
        raise Http404
    return application


@section_required(SECTION)
def application_detail(request, pk):
    application = _get_reviewable(pk)
    allowed = application_service.staff_allowed_statuses(application)
    status_options = [
        (value, label)
        for value, label in StudentApplication.Status.choices
        if value == application.status or value in allowed
    ]
    student = application.student
    memberships = student.team_memberships.filter(is_active=True).select_related('team', 'role') if student else []
    flash_code = request.GET.get('status') or ''
    flash = REVIEW_STATUS_MESSAGES.get(flash_code)
    context = {
        'active_page': 'applications',
        'application': application,
        'student': student,
        'memberships': memberships,
        'events': application.events.select_related('actor').all(),
        'status_options': status_options,
        'priorities': StudentApplication.Priority.choices,
        'staff_users': _staff_users(),
        'attachment_name': (application.attachment_name or Path(application.attachment.name).name) if application.attachment else '',
        'flash': flash,
        'flash_detail': (request.GET.get('detail') or '')[:200] if flash_code == 'invalid_transition' else '',
        'is_final': not allowed,
        'review_version': application_service.review_version(application),
        **_reservation_context(application),
    }
    return render(request, 'warehouse/application_detail.html', context)


def _reservation_context(application):
    details = getattr(application, 'reservation', None) if application_service.is_reservation(application) else None
    if details is None:
        return {'reservation': None}
    slots = list(details.slots.all())
    preferred = next((slot for slot in slots if slot.kind == slot.Kind.PREFERRED), slots[0] if slots else None)
    start = details.approved_start_at or (preferred.start_at if preferred else None)
    end = details.approved_end_at or (preferred.end_at if preferred else None)
    start = timezone.localtime(start) if start else None
    end = timezone.localtime(end) if end else None
    return {
        'reservation': details,
        'reservation_members': list(details.members.all()),
        'reservation_items': list(details.items.select_related('product', 'work_area')),
        'reservation_slots': slots,
        'approved_date': f'{start:%Y-%m-%d}' if start else '',
        'approved_start': f'{start:%H:%M}' if start else '',
        'approved_end': f'{end:%H:%M}' if end else '',
    }


def _approved_interval(post):
    """``(start, end)`` from the review form's date and two times (Baku time), ``None`` if not sent."""
    day, start, end = (post.get(key, '').strip() for key in ('approved_date', 'approved_start', 'approved_end'))
    if not (day or start or end):
        return None
    try:
        start_at = datetime.strptime(f'{day} {start}', '%Y-%m-%d %H:%M')
        end_at = datetime.strptime(f'{day} {end}', '%Y-%m-%d %H:%M')
    except ValueError:
        raise application_service.ApplicationTransitionError('Təsdiqlənmiş tarix və saatları tam daxil edin.') from None
    tz = timezone.get_default_timezone()
    return timezone.make_aware(start_at, tz), timezone.make_aware(end_at, tz)


@section_required(SECTION)
@require_POST
def application_review(request, pk):
    application = _get_reviewable(pk)
    priority = (request.POST.get('priority') or '').strip() or None
    if priority and priority not in StudentApplication.Priority.values:
        return redirect(f'/applications/{application.pk}/?status=invalid_priority')
    assigned_to = ...
    if 'assigned_to' in request.POST:
        raw_assignee = (request.POST.get('assigned_to') or '').strip()
        if raw_assignee:
            assigned_to = _staff_users().filter(pk=raw_assignee if raw_assignee.isdigit() else None).first()
            if not assigned_to:
                return redirect(f'/applications/{application.pk}/?status=invalid_assignee')
        else:
            assigned_to = None
    try:
        approved_interval = _approved_interval(request.POST) if application_service.is_reservation(application) else None
        changed = application_service.staff_review(
            application,
            actor=request.user,
            status=request.POST.get('status'),
            response_note=request.POST.get('response_note') if 'response_note' in request.POST else None,
            priority=priority,
            assigned_to=assigned_to,
            internal_note=request.POST.get('internal_note') if 'internal_note' in request.POST else None,
            expected_version=request.POST.get('version') if 'version' in request.POST else None,
            approved_interval=approved_interval,
            request=request,
        )
    except application_service.ApplicationConflictError:
        return redirect(f'/applications/{application.pk}/?status=conflict')
    except application_service.ApplicationTransitionError as exc:
        return redirect(f'/applications/{application.pk}/?' + urlencode({'status': 'invalid_transition', 'detail': str(exc)}))
    return redirect(f'/applications/{application.pk}/?status={"updated" if changed else "nochange"}')


@section_required(SECTION)
def application_attachment(request, pk):
    application = _get_reviewable(pk)
    if not application.attachment:
        raise Http404
    try:
        handle = application.attachment.open('rb')
    except (FileNotFoundError, OSError):
        raise Http404
    filename = application.attachment_name or Path(application.attachment.name).name
    return FileResponse(handle, as_attachment=True, filename=filename)


@section_required(SECTION)
def application_receipt(request, pk):
    """The same PDF receipt the student downloads from the portal."""
    application = _get_reviewable(pk)
    if not application_receipts.can_issue(application):
        raise Http404
    response = HttpResponse(application_receipts.render(application), content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="{application_receipts.filename(application)}"'
    return response


@section_required(SECTION)
def applications_export_csv(request):
    params = _inbox_params(request)
    if params['tab'] != 'reservation':
        params['tab'] = 'electronic'
    qs = _electronic_queryset(params)
    if params['status'] in StudentApplication.Status.values and params['status'] != StudentApplication.Status.DRAFT:
        qs = qs.filter(status=params['status'])
    header = [
        'Referans', 'Kateqoriya', 'Başlıq', 'Status', 'Prioritet', 'Tələbə', 'Tələbə bileti',
        'Əlaqə email', 'Əlaqə telefon', 'Fakültə', 'İxtisas', 'Qrup', 'Komanda', 'Məsul şəxs',
        'Tələbəyə cavab', 'Göndərilmə tarixi', 'Baxılma tarixi', 'Bağlanma tarixi', 'Yaradılma tarixi',
    ]
    rows = (
        [
            row.reference,
            row.get_category_display(),
            row.title,
            row.get_status_display(),
            row.get_priority_display(),
            row.student.full_name if row.student_id else '',
            row.student.student_card_number if row.student_id else '',
            row.contact_email,
            row.contact_phone,
            row.student.faculty if row.student_id else '',
            row.student.specialty if row.student_id else '',
            row.student.group_number if row.student_id else '',
            row.team.name if row.team_id else '',
            _staff_display(row.assigned_to),
            row.response_note,
            row.submitted_at,
            row.reviewed_at,
            row.closed_at,
            row.created_at,
        ]
        for row in qs.iterator()
    )
    filename = f'muracietler-{timezone.localdate():%Y%m%d}.csv'
    return csv_response(filename, header, rows)
