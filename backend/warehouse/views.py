import json
import mimetypes
import logging
import ipaddress
import socket
from datetime import timedelta
from decimal import Decimal
from io import BytesIO
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from django.conf import settings
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.auth.models import Group, User
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.db import transaction
from django.db.models import Sum, F, Q, Count, Max, Prefetch
from django.db.models.functions import TruncDate, TruncHour, Coalesce
from django.forms import formset_factory
from django.http import HttpResponse, FileResponse, JsonResponse, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST
import re
import uuid
from pathlib import Path
import secrets
from xml.sax.saxutils import escape
from functools import wraps

from .forms import (
    ImportForm,
    ProductForm,
    ProductSearchForm,
    ProductDeleteForm,
    TeamForm,
    StudentForm,
    IdeaForm,
    HandoverHeaderForm,
    DeviceAssignmentItemForm,
    SupplierForm,
    PurchaseForm,
    NewsItemForm,
    IncubationProgramForm,
    ProgramApplicationForm,
)
from .importers import load_dataframe, import_products_from_dataframe, guess_mapping, columns_signature
from .models import (
    InventoryBalance,
    Product,
    Category,
    Location,
    StockMovement,
    Team,
    TeamRequest,
    ProductRequest,
    RegistrationRequest,
    TeamCategory,
    Student,
    StudentRole,
    Skill,
    StudentSkill,
    TeamMembership,
    Idea,
    IdeaStageHistory,
    DeviceAssignment,
    ProductDeletionLog,
    MovementArchive,
    AuditLog,
    ImportMapping,
    Notification,
    ApiRequestLog,
    Supplier,
    Purchase,
    NewsCategory,
    NewsItem,
    HomeSpotlight,
    MediaAsset,
    IncubationProgram,
    ProgramEnrollment,
    ProgramApplication,
    Survey,
    SurveyQuestion,
    SurveyResponse,
    SurveyAnswer,
)
from .team_requests import (
    TeamRequestError,
    approve_team_request,
    reject_team_request,
)
from .services import (
    get_or_create_category,
    get_or_create_location,
    set_balance,
    apply_movement,
    to_decimal,
    check_inventory_consistency,
)
from .audit import log_action, create_notification
from . import registrations as registration_service
from .permissions import (
    MANAGEABLE_ROLES,
    ROLE_CODE_MAP,
    role_required,
    user_in_group,
    ROLE_ADMIN,
    ROLE_OPERATOR,
    ROLE_STUDENT,
    ROLE_VIEWER,
    can_set_balance,
    can_apply_import,
    can_force_negative_stock,
    can_access_section,
    manageable_permission_definitions,
    permission_field_name,
    role_permission_table,
    save_permission_table,
    role_flags,
)

logger = logging.getLogger('warehouse')
MAX_REMOTE_IMAGE_BYTES = 8 * 1024 * 1024
ALLOWED_IMAGE_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.webp', '.gif', '.bmp', '.svg', '.tif', '.tiff', '.ico'}


def _forbidden():
    return HttpResponseForbidden('Bu əməliyyat üçün icazə yoxdur.')


def superuser_required_403(view_func):
    @wraps(view_func)
    def wrapped(request, *args, **kwargs):
        if not request.user.is_superuser:
            return _forbidden()
        return view_func(request, *args, **kwargs)
    return wrapped


def _parse_int_ids(raw_values):
    ids = []
    for raw in raw_values or []:
        try:
            value = int(raw)
        except (TypeError, ValueError):
            continue
        if value > 0:
            ids.append(value)
    return ids


def _can_admin(user):
    return user_in_group(user, [ROLE_ADMIN])


def _can_operate(user):
    return user_in_group(user, [ROLE_ADMIN, ROLE_OPERATOR])


def _close_active_assignments_for_deleted_product(product, note_suffix=''):
    active_statuses = [DeviceAssignment.Status.ACTIVE, DeviceAssignment.Status.PARTIAL]
    qs = DeviceAssignment.objects.filter(product=product, status__in=active_statuses)
    count = qs.count()
    now = timezone.now()
    update_fields = {
        'status': DeviceAssignment.Status.RETURNED,
        'returned_at': now,
    }
    if note_suffix:
        # Keep existing note if any, add a short marker for traceability.
        for assignment in qs:
            assignment.status = DeviceAssignment.Status.RETURNED
            assignment.returned_at = now
            base_note = (assignment.note or '').strip()
            assignment.note = f"{base_note} | {note_suffix}".strip(' |')
            assignment.save(update_fields=['status', 'returned_at', 'note'])
        return count
    qs.update(**update_fields)
    return count


def _generate_barcode_token():
    raw = secrets.token_urlsafe(16)
    token = re.sub(r'[^a-zA-Z0-9]', '', raw)
    if len(token) < 12:
        token = (token + secrets.token_hex(8))[:16]
    return token[:24]


def _ensure_barcode_token(product):
    if product.barcode_token:
        return product.barcode_token
    token = _generate_barcode_token()
    while Product.objects.filter(barcode_token=token).exists():
        token = _generate_barcode_token()
    product.barcode_token = token
    product.save(update_fields=['barcode_token'])
    return token


def _defect_note_filter():
    return (
        Q(movement_type=StockMovement.MovementType.DEFECT) |
        Q(movement_type=StockMovement.MovementType.DEFECT_RETURN) |
        Q(note__icontains='defekt') |
        Q(note__icontains='qüsur') |
        Q(note__icontains='nasaz') |
        Q(note__icontains='xarab') |
        Q(note__icontains='defect') |
        Q(note__icontains='broken')
    )


def _active_assignment_filter():
    return Q(status__in=[DeviceAssignment.Status.ACTIVE, DeviceAssignment.Status.PARTIAL])


def _is_meter_unit(unit):
    normalized = (unit or '').strip().lower()
    return normalized in {'m', 'metr', 'meter', 'metre'}


def _is_whole_number(value):
    return value == value.to_integral_value()


def _validate_quantity_by_unit(product, quantity, allow_zero=False):
    if _is_meter_unit(product.unit):
        return None
    if allow_zero and quantity == 0 and _is_whole_number(quantity):
        return None
    if quantity < 1 or not _is_whole_number(quantity):
        return 'Bu məhsul üçün miqdar ən az 1 və tam ədəd olmalıdır.'
    return None


def _format_quantity(value):
    dec = to_decimal(value, Decimal('0'))
    normalized = dec.quantize(Decimal('0.001'))
    text = f"{normalized:f}".rstrip('0').rstrip('.')
    return text or '0'


def _stock_state_from_quantity(quantity):
    qty = to_decimal(quantity, Decimal('0'))
    if qty <= 0:
        return 'Stok bitdi', 'status-error'
    if qty <= 1:
        return 'Diqqət!', 'status-warn'
    return 'Normal', 'status-ok'


def _is_public_host(hostname):
    if not hostname:
        return False
    try:
        addr_info = socket.getaddrinfo(hostname, None)
    except socket.gaierror:
        return False

    for _, _, _, _, sockaddr in addr_info:
        ip_obj = ipaddress.ip_address(sockaddr[0])
        if (
            ip_obj.is_private
            or ip_obj.is_loopback
            or ip_obj.is_link_local
            or ip_obj.is_multicast
            or ip_obj.is_reserved
            or ip_obj.is_unspecified
        ):
            return False
    return True


def _guess_image_extension(content_type, image_url):
    normalized_ct = (content_type or '').split(';', 1)[0].strip().lower()
    ext = mimetypes.guess_extension(normalized_ct) if normalized_ct else ''
    if ext == '.jpe':
        ext = '.jpg'
    if not ext:
        ext = Path(urlparse(image_url).path).suffix.lower()
    if ext not in ALLOWED_IMAGE_EXTENSIONS:
        ext = '.jpg'
    return ext


def _set_product_image_from_url(product, image_url):
    parsed = urlparse(image_url)
    if parsed.scheme not in {'http', 'https'}:
        raise ValidationError('Şəkil linki yalnız http/https ola bilər.')
    if not _is_public_host(parsed.hostname):
        raise ValidationError('Daxili və ya etibarsız hostdan şəkil yükləməyə icazə verilmir.')

    request = Request(
        image_url,
        headers={
            'User-Agent': 'inventory-system/1.9',
            'Accept': 'image/*',
        },
    )
    try:
        with urlopen(request, timeout=10) as response:
            final_url = response.geturl() or image_url
            final_host = urlparse(final_url).hostname
            if not _is_public_host(final_host):
                raise ValidationError('Redirect nəticəsində etibarsız hosta keçid edildi.')

            content_type = (response.headers.get_content_type() or '').lower()
            if content_type and not content_type.startswith('image/'):
                raise ValidationError('Verilən link şəkil faylı qaytarmır.')

            content_length = response.headers.get('Content-Length')
            if content_length:
                try:
                    if int(content_length) > MAX_REMOTE_IMAGE_BYTES:
                        raise ValidationError('Şəkil həcmi çox böyükdür (maksimum 8MB).')
                except (TypeError, ValueError):
                    pass

            image_bytes = response.read(MAX_REMOTE_IMAGE_BYTES + 1)
    except HTTPError as exc:
        raise ValidationError(f'Şəkil yüklənmədi (HTTP {exc.code}).')
    except URLError:
        raise ValidationError('Şəkil linkinə qoşulmaq mümkün olmadı.')
    except TimeoutError:
        raise ValidationError('Şəkil yükləmə vaxt limiti doldu.')

    if not image_bytes:
        raise ValidationError('Şəkil faylı boşdur.')
    if len(image_bytes) > MAX_REMOTE_IMAGE_BYTES:
        raise ValidationError('Şəkil həcmi çox böyükdür (maksimum 8MB).')

    extension = _guess_image_extension(content_type, image_url)
    filename = f'product-{product.id}-{uuid.uuid4().hex[:8]}{extension}'
    product.image.save(filename, ContentFile(image_bytes), save=False)
    return filename


def _is_defect_note(note):
    txt = (note or '').lower()
    return any(k in txt for k in ['defekt', 'qüsur', 'nasaz', 'xarab', 'defect', 'broken'])


def _is_defect_movement(movement):
    if movement.movement_type in {StockMovement.MovementType.DEFECT, StockMovement.MovementType.DEFECT_RETURN}:
        return True
    return _is_defect_note(movement.note)


def _defect_current_from_total(total):
    total_dec = to_decimal(total, Decimal('0'))
    return abs(total_dec) if total_dec < 0 else Decimal('0')

@login_required
def dashboard(request):
    flags = role_flags(request.user)
    if flags.get('is_student') and not flags.get('is_admin') and not flags.get('is_operator'):
        return student_dashboard(request)
    range_param = request.GET.get('range', '30')
    start_param = request.GET.get('start')
    end_param = request.GET.get('end')
    view_mode = request.GET.get('view', 'day')
    if view_mode not in {'day', 'hour'}:
        view_mode = 'day'

    custom_start = None
    custom_end = None
    if start_param and end_param:
        try:
            custom_start = timezone.datetime.strptime(start_param, '%Y-%m-%d').date()
            custom_end = timezone.datetime.strptime(end_param, '%Y-%m-%d').date()
            if custom_start > custom_end:
                custom_start, custom_end = custom_end, custom_start
        except ValueError:
            custom_start = None
            custom_end = None

    total_products = Product.objects.count()
    total_stock = InventoryBalance.objects.aggregate(total=Sum('quantity'))['total'] or Decimal('0')
    handover_total = DeviceAssignment.objects.filter(_active_assignment_filter()).aggregate(total=Sum('quantity'))['total'] or Decimal('0')
    defect_total_qty = (
        StockMovement.objects
        .filter(_defect_note_filter())
        .aggregate(total=Coalesce(Sum('quantity'), Decimal('0')))['total'] or Decimal('0')
    )
    defect_current_qty = _defect_current_from_total(defect_total_qty)
    available_stock = total_stock - handover_total
    if available_stock < 0:
        available_stock = Decimal('0')
    team_count = Team.objects.filter(is_active=True).count()
    student_count = Student.objects.count()
    idea_count = Idea.objects.count()

    low_stock_qs = InventoryBalance.objects.filter(quantity__lte=1).select_related('product', 'location')
    low_stock_count = low_stock_qs.count()
    low_stock_items = low_stock_qs.order_by('quantity')[:5]
    defect_product_count = (
        StockMovement.objects
        .filter(_defect_note_filter())
        .values('product_id')
        .annotate(total=Coalesce(Sum('quantity'), Decimal('0')))
        .filter(total__lt=0)
        .count()
    )

    now = timezone.now()
    range_label = ''
    period_span_days = 0
    if custom_start and custom_end:
        view_mode = 'day'
        since = timezone.make_aware(timezone.datetime.combine(custom_start, timezone.datetime.min.time()))
        end_dt = timezone.make_aware(timezone.datetime.combine(custom_end, timezone.datetime.max.time()))
        buckets = []
        current = custom_start
        while current <= custom_end:
            buckets.append(current)
            current += timedelta(days=1)
        bucket_trunc = TruncDate
        range_label = f"{custom_start.strftime('%Y-%m-%d')} → {custom_end.strftime('%Y-%m-%d')}"
        period_span_days = (custom_end - custom_start).days + 1
    elif range_param == '24h':
        view_mode = 'hour'
        range_hours = 24
        end = now.replace(minute=0, second=0, microsecond=0)
        since = end - timedelta(hours=range_hours)
        buckets = [end - timedelta(hours=i) for i in range(range_hours - 1, -1, -1)]
        bucket_trunc = TruncHour
        range_label = '24 saat'
        period_span_days = 1
    else:
        if range_param not in {'7', '30', '90'}:
            range_param = '30'
        range_days = int(range_param)
        since = now - timedelta(days=range_days)
        buckets = [(now.date() - timedelta(days=i)) for i in range(range_days - 1, -1, -1)]
        bucket_trunc = TruncDate
        range_label = f"{range_days} gün"
        period_span_days = range_days

    is_long_range = period_span_days >= 30

    if custom_start and custom_end:
        movements = StockMovement.objects.filter(created_at__date__gte=custom_start, created_at__date__lte=custom_end)
    else:
        movements = StockMovement.objects.filter(created_at__gte=since)
    movement_count = movements.count()

    grouped = (
        movements.annotate(bucket=bucket_trunc('created_at'))
        .values('bucket', 'movement_type')
        .annotate(total=Sum('quantity'))
        .order_by('bucket')
    )

    bucket_map = {b: {'IN': Decimal('0'), 'OUT': Decimal('0'), 'NET': Decimal('0')} for b in buckets}
    for row in grouped:
        bucket = row['bucket']
        if bucket in bucket_map:
            total = row['total'] or Decimal('0')
            bucket_map[bucket]['NET'] += total
            if row['movement_type'] in {StockMovement.MovementType.OUT, StockMovement.MovementType.DEFECT}:
                bucket_map[bucket]['OUT'] += abs(total)
            elif row['movement_type'] in {StockMovement.MovementType.IN, StockMovement.MovementType.DEFECT_RETURN}:
                bucket_map[bucket]['IN'] += abs(total)
            else:
                if total >= 0:
                    bucket_map[bucket]['IN'] += total
                else:
                    bucket_map[bucket]['OUT'] += abs(total)

    if view_mode == 'hour':
        chart_labels = [b.strftime('%m-%d %H:00') for b in buckets]
    else:
        chart_labels = [b.strftime('%Y-%m-%d') for b in buckets]
    chart_in = [float(bucket_map[b]['IN']) for b in buckets]
    chart_out = [float(bucket_map[b]['OUT']) for b in buckets]
    chart_net = [bucket_map[b]['NET'] for b in buckets]
    total_net_range = sum(chart_net, Decimal('0'))
    stock_delta_period_abs_display = _format_quantity(abs(total_net_range))
    start_stock = to_decimal(total_stock) - total_net_range
    stock_series = []
    running = start_stock
    for delta in chart_net:
        running += delta
        stock_series.append(float(running))
    if stock_series and is_long_range:
        base = stock_series[0]
        stock_series = [round(v - base, 6) for v in stock_series]

    since_24 = timezone.now() - timedelta(hours=24)
    created_24 = Product.objects.filter(created_at__gte=since_24).count()
    deleted_24 = ProductDeletionLog.objects.filter(deleted_at__gte=since_24).count()
    delta_24 = created_24 - deleted_24
    handover_out_24 = DeviceAssignment.objects.filter(assigned_at__gte=since_24).exclude(status=DeviceAssignment.Status.RETURNED).aggregate(total=Sum('quantity'))['total'] or Decimal('0')
    handover_in_24 = DeviceAssignment.objects.filter(returned_at__gte=since_24).aggregate(total=Sum('quantity'))['total'] or Decimal('0')
    handover_delta_24 = handover_in_24 - handover_out_24

    top_used = (
        StockMovement.objects.filter(
            created_at__gte=since,
            movement_type__in=[StockMovement.MovementType.OUT, StockMovement.MovementType.DEFECT],
        )
        .values('product__name')
        .annotate(total=Sum('quantity'))
        .order_by('total')[:10]
    )
    top_used_rows = [
        {'name': row['product__name'], 'total': abs(row['total'] or Decimal('0'))}
        for row in top_used
    ]

    top_handover = (
        DeviceAssignment.objects.filter(assigned_at__gte=since).exclude(status=DeviceAssignment.Status.RETURNED)
        .values('product_name', 'team__name')
        .annotate(total=Sum('quantity'))
        .order_by('-total')[:20]
    )
    top_handover_rows = [
        {'product': row['product_name'], 'team': row['team__name'], 'total': row['total'] or Decimal('0')}
        for row in top_handover
    ]

    student_qs = Student.objects.all()
    idea_qs = Idea.objects.all()
    if custom_start and custom_end:
        student_qs = student_qs.filter(created_at__date__gte=custom_start, created_at__date__lte=custom_end)
        idea_qs = idea_qs.filter(created_at__date__gte=custom_start, created_at__date__lte=custom_end)
    else:
        student_qs = student_qs.filter(created_at__gte=since)
        idea_qs = idea_qs.filter(created_at__gte=since)
    student_daily = (
        student_qs.annotate(bucket=bucket_trunc('created_at'))
        .values('bucket')
        .annotate(total=Count('id'))
        .order_by('bucket')
    )
    idea_daily = (
        idea_qs.annotate(bucket=bucket_trunc('created_at'))
        .values('bucket')
        .annotate(total=Count('id'))
        .order_by('bucket')
    )
    student_map = {b: 0 for b in buckets}
    for row in student_daily:
        if row['bucket'] in student_map:
            student_map[row['bucket']] = row['total']
    idea_map = {b: 0 for b in buckets}
    for row in idea_daily:
        if row['bucket'] in idea_map:
            idea_map[row['bucket']] = row['total']

    student_baseline = 0
    idea_baseline = 0
    if not is_long_range:
        if custom_start and custom_end:
            student_baseline = Student.objects.filter(created_at__date__lt=custom_start).count()
            idea_baseline = Idea.objects.filter(created_at__date__lt=custom_start).count()
        else:
            student_baseline = Student.objects.filter(created_at__lt=since).count()
            idea_baseline = Idea.objects.filter(created_at__lt=since).count()

    student_growth = []
    running_students = student_baseline
    for b in buckets:
        running_students += student_map[b]
        student_growth.append(running_students)

    idea_growth = []
    running_ideas = idea_baseline
    for b in buckets:
        running_ideas += idea_map[b]
        idea_growth.append(running_ideas)

    toast_notifications = [
        {'id': n.id, 'message': n.message, 'level': n.level}
        for n in Notification.objects.filter(is_read=False).order_by('-created_at')[:3]
    ]
    notifications_preview = list(Notification.objects.filter(is_read=False).order_by('-created_at')[:5])
    unread_notification_count = Notification.objects.filter(is_read=False).count()
    recent_movements = list(
        StockMovement.objects.select_related('product', 'location', 'created_by').order_by('-created_at')[:20]
    )
    recent_students = list(Student.objects.select_related('team').order_by('-created_at')[:6])
    recent_ideas = list(Idea.objects.select_related('team').order_by('-created_at')[:6])
    for mv in recent_movements:
        qty = to_decimal(mv.quantity, Decimal('0'))
        if qty > 0:
            mv.qty_display = f"+{_format_quantity(qty)}"
            mv.qty_class = 'qty-pos'
        elif qty < 0:
            mv.qty_display = f"-{_format_quantity(abs(qty))}"
            mv.qty_class = 'qty-neg'
        else:
            mv.qty_display = "0"
            mv.qty_class = 'qty-zero'
        mv.is_defect = _is_defect_movement(mv)
    active_handover_count = DeviceAssignment.objects.filter(_active_assignment_filter()).count()
    returned_handover_count = DeviceAssignment.objects.filter(status=DeviceAssignment.Status.RETURNED).count()

    category_distribution = list(
        Product.objects.filter(is_active=True)
        .values('category__name')
        .annotate(total=Count('id'))
        .order_by('-total')[:8]
    )
    category_chart = json.dumps([
        {'label': r['category__name'] or 'Digər', 'value': r['total']}
        for r in category_distribution
    ])

    context = {
        'active_page': 'dashboard',
        'category_chart': category_chart,
        'range_param': range_param,
        'view_mode': view_mode,
        'start_param': start_param or '',
        'end_param': end_param or '',
        'range_label': range_label,
        'total_products': total_products,
        'total_stock': total_stock,
        'available_stock': available_stock,
        'handover_total': handover_total,
        'defect_current_qty': defect_current_qty,
        'team_count': team_count,
        'student_count': student_count,
        'idea_count': idea_count,
        'low_stock_count': low_stock_count,
        'low_stock_items': low_stock_items,
        'defect_product_count': defect_product_count,
        'movement_count': movement_count,
        'delta_24': delta_24,
        'handover_delta_24': handover_delta_24,
        'stock_delta_period': total_net_range,
        'stock_delta_period_abs_display': stock_delta_period_abs_display,
        'chart_labels': json.dumps(chart_labels),
        'chart_in': json.dumps(chart_in),
        'chart_out': json.dumps(chart_out),
        'chart_net': json.dumps([float(v) for v in chart_net]),
        'chart_stock': json.dumps(stock_series),
        'chart_is_long': is_long_range,
        'top_used_rows': top_used_rows,
        'top_handover_rows': top_handover_rows,
        'student_growth': json.dumps(student_growth),
        'idea_growth': json.dumps(idea_growth),
        'toast_notifications': toast_notifications,
        'notifications_preview': notifications_preview,
        'unread_notification_count': unread_notification_count,
        'recent_movements': recent_movements,
        'active_handover_count': active_handover_count,
        'returned_handover_count': returned_handover_count,
        'recent_students': recent_students,
        'recent_ideas': recent_ideas,
    }
    return render(request, 'warehouse/dashboard.html', context)


@login_required
def operations(request):
    stats = None
    errors = []
    preview = None
    preview_error = None
    limit_raw = request.GET.get('limit', '10')
    try:
        movement_limit = int(limit_raw)
    except ValueError:
        movement_limit = 10
    if movement_limit < 10:
        movement_limit = 10
    if movement_limit > 1000:
        movement_limit = 1000
    if request.method == 'POST' and not _can_operate(request.user):
        return _forbidden()
    if request.method == 'POST':
        stage = request.POST.get('stage', 'preview')
        form = ImportForm(request.POST, request.FILES)

        if stage == 'preview':
            file = request.FILES.get('file')
            file_id = request.POST.get('file_id')
            file_name = request.POST.get('file_name')
            if file:
                file_id = uuid.uuid4().hex
                settings.IMPORT_TMP_DIR.mkdir(exist_ok=True)
                file_path = settings.IMPORT_TMP_DIR / f"{file_id}_{file.name}"
                with open(file_path, 'wb') as f:
                    for chunk in file.chunks():
                        f.write(chunk)
                request.session.setdefault('import_files', {})[file_id] = str(file_path)
                request.session.modified = True
                file_name = file.name
            if not file_id:
                preview_error = 'Fayl seçilməyib.'
            else:
                try:
                    file_path = request.session.get('import_files', {}).get(file_id)
                    if not file_path or not Path(file_path).exists():
                        raise ValueError('Fayl tapılmadı.')
                    with open(file_path, 'rb') as f:
                        tables = load_dataframe(f, filename=file_name or '')
                    if not tables:
                        raise ValueError('Uyğun başlıq tapılmadı. Excel şablonunu yoxlayın.')
                    sheet_names = [t[0] for t in tables]
                    sheet_name = request.POST.get('sheet_name') or sheet_names[0]
                    df = next((t[1] for t in tables if t[0] == sheet_name), tables[0][1])
                    columns = list(df.columns)
                    signature = columns_signature(columns)
                    saved_mapping = ImportMapping.objects.filter(columns_signature=signature).order_by('-updated_at').first()
                    mapping = guess_mapping(columns)
                    mapping_name = ''
                    mapping_source = 'guess'
                    if saved_mapping:
                        mapping = saved_mapping.mapping or mapping
                        mapping_name = saved_mapping.name
                        mapping_source = 'saved'
                    preview = {
                        'file_id': file_id,
                        'file_name': file_name,
                        'sheet_name': sheet_name,
                        'sheet_names': sheet_names,
                        'columns': columns,
                        'rows': df.head(10).values.tolist(),
                        'mapping': mapping,
                        'mapping_name': mapping_name,
                        'mapping_source': mapping_source,
                        'columns_signature': signature,
                    }
                except Exception as exc:
                    preview_error = str(exc)

        elif stage == 'import':
            if not can_apply_import(request.user):
                errors = ['Import tətbiqi yalnız admin üçün aktivdir. Operator yalnız preview edə bilər.']
                stage = 'preview'
                context = {
                    'active_page': 'operations',
                    'form': form,
                    'stats': stats,
                    'errors': errors,
                    'recent_movements': StockMovement.objects.select_related('product', 'location')[:movement_limit],
                    'movement_limit': movement_limit,
                    'movement_total': StockMovement.objects.count(),
                    'preview': preview,
                    'preview_error': preview_error,
                }
                return render(request, 'warehouse/operations.html', context)
            form.fields['file'].required = False
            if form.is_valid():
                mode = 'ADJUST'
                default_location = form.cleaned_data['default_location'] or 'Əsas Anbar'
                file_id = request.POST.get('file_id')
                file_name = request.POST.get('file_name', '')
                sheet_name = request.POST.get('sheet_name')
                mapping = {
                    'sku': request.POST.get('map_sku') or '',
                    'name': request.POST.get('map_name') or '',
                    'description': request.POST.get('map_description') or '',
                    'unit': request.POST.get('map_unit') or '',
                    'quantity': request.POST.get('map_quantity') or '',
                }
                mapping = {k: v for k, v in mapping.items() if v}
                mapping_name = (request.POST.get('mapping_name') or '').strip()
                save_mapping = request.POST.get('save_mapping') == '1'
                try:
                    file_path = request.session.get('import_files', {}).get(file_id)
                    if not file_path or not Path(file_path).exists():
                        raise ValueError('Fayl tapılmadı.')
                    with open(file_path, 'rb') as f:
                        tables = load_dataframe(f, filename=file_name)
                    df = next((t[1] for t in tables if t[0] == sheet_name), None)
                    if df is None:
                        raise ValueError('Sheet tapılmadı.')
                    stats = import_products_from_dataframe(
                        df,
                        user=request.user,
                        mode=mode,
                        default_location=default_location,
                        mapping=mapping or None,
                    )
                    errors = stats.get('errors', []) if stats else []
                    if (save_mapping or mapping_name) and mapping:
                        signature = columns_signature(df.columns)
                        name = mapping_name or f"Auto mapping {signature[:16]}"
                        ImportMapping.objects.update_or_create(
                            columns_signature=signature,
                            defaults={'name': name, 'mapping': mapping, 'created_by': request.user},
                        )
                        log_action(request.user, 'import.mapping.save', changes={'name': name, 'signature': signature})
                    if stats:
                        log_action(request.user, 'import.bulk', changes={
                            'created': stats.get('created'),
                            'updated': stats.get('updated'),
                            'movements': stats.get('movements'),
                            'mode': mode,
                            'file': file_name,
                        })
                except Exception as exc:
                    errors = [str(exc)]
            else:
                errors = []
                for field_errors in form.errors.get_json_data().values():
                    for item in field_errors:
                        message = item.get('message')
                        if message:
                            errors.append(message)
    else:
        form = ImportForm()

    movement_total = StockMovement.objects.count()
    context = {
        'active_page': 'operations',
        'form': form,
        'stats': stats,
        'errors': errors,
        'recent_movements': StockMovement.objects.select_related('product', 'location')[:movement_limit],
        'movement_limit': movement_limit,
        'movement_total': movement_total,
        'preview': preview,
        'preview_error': preview_error,
        'categories': Category.objects.select_related('parent').all(),
    }
    return render(request, 'warehouse/operations.html', context)


@login_required
@role_required([ROLE_ADMIN])
def archive_movements(request):
    if request.method != 'POST':
        return redirect('/operations/')

    range_value = request.POST.get('range', '30')
    qs = StockMovement.objects.select_related('product', 'location', 'created_by').order_by('created_at')
    if range_value != 'all':
        try:
            days = int(range_value)
        except ValueError:
            days = 30
        since = timezone.now() - timedelta(days=days)
        qs = qs.filter(created_at__gte=since)

    if not qs.exists():
        return redirect('/settings/?archive=empty')

    try:
        import pandas as pd
    except ImportError:
        return redirect('/settings/?archive=error')

    rows = []
    for mv in qs:
        rows.append({
            'created_at': mv.created_at.strftime('%Y-%m-%d %H:%M:%S'),
            'product': mv.product.name if mv.product else '',
            'sku': mv.product.sku if mv.product else '',
            'location': mv.location.name if mv.location else '',
            'movement_type': mv.movement_type,
            'quantity': float(mv.quantity),
            'note': mv.note,
            'user': mv.created_by.username if mv.created_by else '',
        })

    settings.ARCHIVE_DIR.mkdir(exist_ok=True)
    timestamp = timezone.now().strftime('%Y%m%d_%H%M%S')
    file_name = f'movement_archive_{timestamp}.xlsx'
    file_path = settings.ARCHIVE_DIR / file_name

    df = pd.DataFrame(rows)
    with pd.ExcelWriter(file_path, engine='openpyxl') as writer:
        df.to_excel(writer, index=False, sheet_name='movements')

    archive = MovementArchive.objects.create(
        file_name=file_name,
        file_path=str(file_path),
        record_count=len(rows),
        created_by=request.user,
    )
    log_action(request.user, 'movements.archive', archive, changes={'records': len(rows), 'range': range_value})

    qs.delete()
    return redirect('/settings/?archive=success')


@login_required
def download_archive(request, archive_id):
    archive = get_object_or_404(MovementArchive, pk=archive_id)
    return FileResponse(open(archive.file_path, 'rb'), as_attachment=True, filename=archive.file_name)


@login_required
def export_products_excel(request):
    try:
        import pandas as pd
    except ImportError:
        return HttpResponse('pandas is required for export', status=500)

    balances = InventoryBalance.objects.select_related('product', 'location').order_by('product__name')
    rows = []
    for bal in balances:
        product = bal.product
        rows.append({
            'sku': product.sku,
            'name': product.name,
            'unit': product.unit,
            'price': float(product.price),
            'category': product.category.name if product.category else '',
            'location': bal.location.name,
            'quantity': float(bal.quantity),
        })

    no_balance = Product.objects.filter(balances__isnull=True)
    for product in no_balance:
        rows.append({
            'sku': product.sku,
            'name': product.name,
            'unit': product.unit,
            'price': float(product.price),
            'category': product.category.name if product.category else '',
            'location': '',
            'quantity': '',
        })

    if not rows:
        rows = [{'sku': '', 'name': '', 'unit': '', 'price': '', 'category': '', 'location': '', 'quantity': ''}]

    df = pd.DataFrame(rows)
    buffer = BytesIO()
    with pd.ExcelWriter(buffer, engine='openpyxl') as writer:
        df.to_excel(writer, index=False, sheet_name='products')

    buffer.seek(0)
    response = HttpResponse(
        buffer.getvalue(),
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )
    response['Content-Disposition'] = 'attachment; filename="inventory_export.xlsx"'
    return response


@login_required
def export_template(request):
    try:
        import pandas as pd
    except ImportError:
        return HttpResponse('pandas is required for export', status=500)

    df = pd.DataFrame(columns=['sku', 'name', 'unit', 'quantity'])
    buffer = BytesIO()
    with pd.ExcelWriter(buffer, engine='openpyxl') as writer:
        df.to_excel(writer, index=False, sheet_name='template')
    buffer.seek(0)
    response = HttpResponse(
        buffer.getvalue(),
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )
    response['Content-Disposition'] = 'attachment; filename="inventory_template.xlsx"'
    return response


def _build_extract_report():
    products = Product.objects.order_by('name')

    # Ümumilikdə daxil olan əsas inventar:
    # 1) IN tipli hərəkətlərin hamısı
    # 2) Yalnız "stok artımı" xarakterli pozitiv ADJUST hərəkətləri
    # Bu qayda qaytarma/defekt və çıxışları daxil etmədən "təhvil alınıb" sayını sabit saxlayır.
    receive_adjust_filter = (
        Q(note__icontains='stok əlavə') |
        Q(note__icontains='sürətli əməliyyat: stok əlavə et') |
        Q(note__icontains='import') |
        Q(note__icontains='qəbul') |
        Q(note__icontains='satınalma') |
        Q(note__icontains='mədaxil')
    )
    received_map = {
        row['product_id']: row['total'] or Decimal('0')
        for row in (
            StockMovement.objects
            .filter(
                Q(movement_type=StockMovement.MovementType.IN) |
                (Q(movement_type=StockMovement.MovementType.ADJUST) & Q(quantity__gt=0) & receive_adjust_filter),
            )
            .exclude(note__icontains='geri qaytar')
            .exclude(note__icontains='qaytarıldı')
            .exclude(note__icontains='defekt')
            .exclude(note__icontains='qüsur')
            .exclude(note__icontains='nasaz')
            .values('product_id')
            .annotate(total=Coalesce(Sum('quantity'), Decimal('0')))
        )
    }
    # Bəzi məhsullarda tarixçəsiz ilkin balans ola bilər; minimum olaraq mövcud əsas stok göstərək.
    current_main_map = {
        row['product_id']: row['total'] or Decimal('0')
        for row in (
            InventoryBalance.objects
            .values('product_id')
            .annotate(total=Coalesce(Sum('quantity'), Decimal('0')))
        )
    }
    in_use_map = {
        row['product_id']: row['total'] or Decimal('0')
        for row in (
            DeviceAssignment.objects
            .filter(_active_assignment_filter())
            .values('product_id')
            .annotate(total=Coalesce(Sum('quantity'), Decimal('0')))
        )
    }
    on_hand_map = {
        row['product_id']: row['total'] or Decimal('0')
        for row in (
            InventoryBalance.objects
            .values('product_id')
            .annotate(total=Coalesce(Sum('quantity'), Decimal('0')))
        )
    }
    defect_map = {
        row['product_id']: _defect_current_from_total(row['total'] or Decimal('0'))
        for row in (
            StockMovement.objects
            .filter(_defect_note_filter())
            .values('product_id')
            .annotate(total=Coalesce(Sum('quantity'), Decimal('0')))
        )
    }

    rows = []
    totals = {
        'received': Decimal('0'),
        'in_use': Decimal('0'),
        'on_hand': Decimal('0'),
        'defect_qty': Decimal('0'),
        'defect_value': Decimal('0'),
        'value': Decimal('0'),
    }
    for product in products:
        in_use = in_use_map.get(product.id, Decimal('0'))
        on_hand = on_hand_map.get(product.id, Decimal('0'))
        defect_qty = defect_map.get(product.id, Decimal('0'))
        # İlkin stok (qeydiyyatda olan) = əldə var + istifadədə + defekt
        received = on_hand + in_use + defect_qty
        # Əgər tarixçədə daxilolma bu rəqəmdən çoxdursa, böyük olanı saxla.
        moved_in = received_map.get(product.id, Decimal('0'))
        if moved_in > received:
            received = moved_in
        baseline = current_main_map.get(product.id, Decimal('0'))
        if baseline > received:
            received = baseline
        unit_price = to_decimal(product.price, Decimal('0'))
        # Yekun = Ümumi əsas stok (əvvəldən olan) * qiymət
        total_value = received * unit_price
        defect_value = defect_qty * unit_price

        totals['received'] += received
        totals['in_use'] += in_use
        totals['on_hand'] += on_hand
        totals['defect_qty'] += defect_qty
        totals['defect_value'] += defect_value
        totals['value'] += total_value

        rows.append({
            'product': product,
            'received': received,
            'in_use': in_use,
            'on_hand': on_hand,
            'defect_qty': defect_qty,
            'unit_price': unit_price,
            'defect_value': defect_value,
            'total_value': total_value,
        })

    product_count = len(rows)
    return rows, totals, product_count


def _extract_report_excel_response(rows, totals):
    try:
        import pandas as pd
    except ImportError:
        return HttpResponse('pandas is required for excel export', status=500)

    data = []
    for idx, row in enumerate(rows, start=1):
        data.append({
            '#': idx,
            'Məhsul': row['product'].name,
            'Təhvil alınıb (ilkin stok)': _format_quantity(row['received']),
            'İstifadədə (komanda/tələbə)': _format_quantity(row['in_use']),
            'Əldə var': _format_quantity(row['on_hand']),
            'Defekt': _format_quantity(row['defect_qty']),
            'Qiymət (AZN)': f"{to_decimal(row['unit_price'], Decimal('0')):.2f}",
            'Yekun cəm (AZN)': f"{to_decimal(row['total_value'], Decimal('0')):.2f}",
        })

    data.append({
        '#': '',
        'Məhsul': 'YEKUN',
        'Təhvil alınıb (ilkin stok)': _format_quantity(totals['received']),
        'İstifadədə (komanda/tələbə)': _format_quantity(totals['in_use']),
        'Əldə var': _format_quantity(totals['on_hand']),
        'Defekt': _format_quantity(totals['defect_qty']),
        'Qiymət (AZN)': '',
        'Yekun cəm (AZN)': f"{to_decimal(totals['value'], Decimal('0')):.2f}",
    })
    data.append({
        '#': '',
        'Məhsul': 'DEFEKT CƏMİ',
        'Təhvil alınıb (ilkin stok)': '',
        'İstifadədə (komanda/tələbə)': '',
        'Əldə var': '',
        'Defekt': '',
        'Qiymət (AZN)': '',
        'Yekun cəm (AZN)': f"{to_decimal(totals['defect_value'], Decimal('0')):.2f}",
    })

    df = pd.DataFrame(data)
    buffer = BytesIO()
    with pd.ExcelWriter(buffer, engine='openpyxl') as writer:
        df.to_excel(writer, index=False, sheet_name='extract')
    buffer.seek(0)
    response = HttpResponse(
        buffer.getvalue(),
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )
    response['Content-Disposition'] = 'attachment; filename="inventar_qaime.xlsx"'
    return response


def _extract_report_pdf_response(rows, totals, product_count):
    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4, landscape
        from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
        from reportlab.lib.units import mm
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
    except ImportError:
        return HttpResponse('reportlab is required for pdf export', status=500)

    font_name = 'Helvetica'
    font_candidates = [
        '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',
        '/usr/share/fonts/dejavu/DejaVuSans.ttf',
    ]
    for font_path in font_candidates:
        if Path(font_path).exists():
            try:
                pdfmetrics.registerFont(TTFont('DejaVuSans', font_path))
                font_name = 'DejaVuSans'
                break
            except Exception:
                pass

    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=landscape(A4),
        leftMargin=12 * mm,
        rightMargin=12 * mm,
        topMargin=10 * mm,
        bottomMargin=10 * mm,
        title='Inventar qaiməsi',
        author='Inventory System',
    )

    styles = getSampleStyleSheet()
    title_style = styles['Title'].clone('extract_title')
    title_style.fontName = font_name
    title_style.fontSize = 16
    title_style.leading = 20
    title_style.alignment = 1

    meta_style = styles['Normal'].clone('extract_meta')
    meta_style.fontName = font_name
    meta_style.fontSize = 10
    meta_style.leading = 13
    table_header_style = ParagraphStyle(
        'extract_table_header',
        parent=meta_style,
        fontName=font_name,
        fontSize=9,
        leading=11,
        alignment=1,
    )
    table_cell_style = ParagraphStyle(
        'extract_table_cell',
        parent=meta_style,
        fontName=font_name,
        fontSize=8.5,
        leading=10,
        alignment=0,
        splitLongWords=True,
        wordWrap='LTR',
    )

    story = []
    story.append(Paragraph(
        'Azərbaycan Dövlət Neft və Sənaye Universiteti (ADNSU) – Startup və TTO Şöbəsinin İnventar Siyahısı',
        title_style,
    ))
    story.append(Spacer(1, 4 * mm))
    story.append(Paragraph(f"Tarix: {timezone.now().strftime('%Y-%m-%d %H:%M')}", meta_style))
    story.append(Paragraph(f"Məhsul sayı: {product_count}", meta_style))
    story.append(Spacer(1, 4 * mm))

    table_data = [[
        Paragraph('#', table_header_style),
        Paragraph('Məhsul', table_header_style),
        Paragraph('Təhvil alınıb (ilkin stok)', table_header_style),
        Paragraph('İstifadədə (komanda/tələbə)', table_header_style),
        Paragraph('Əldə var', table_header_style),
        Paragraph('Defekt', table_header_style),
        Paragraph('Qiymət (AZN)', table_header_style),
        Paragraph('Yekun cəm (AZN)', table_header_style),
    ]]
    for idx, row in enumerate(rows, start=1):
        table_data.append([
            str(idx),
            Paragraph(str(row['product'].name), table_cell_style),
            _format_quantity(row['received']),
            _format_quantity(row['in_use']),
            _format_quantity(row['on_hand']),
            _format_quantity(row['defect_qty']),
            f"{to_decimal(row['unit_price'], Decimal('0')):.2f}",
            f"{to_decimal(row['total_value'], Decimal('0')):.2f}",
        ])
    table_data.append([
        '',
        'YEKUN',
        _format_quantity(totals['received']),
        _format_quantity(totals['in_use']),
        _format_quantity(totals['on_hand']),
        _format_quantity(totals['defect_qty']),
        '',
        f"{to_decimal(totals['value'], Decimal('0')):.2f}",
    ])
    table_data.append([
        '',
        'DEFEKT CƏMİ',
        '',
        '',
        '',
        '',
        '',
        f"{to_decimal(totals['defect_value'], Decimal('0')):.2f}",
    ])

    table = Table(
        table_data,
        colWidths=[10 * mm, 95 * mm, 30 * mm, 32 * mm, 20 * mm, 16 * mm, 30 * mm, 30 * mm],
        repeatRows=1,
    )
    table_style = TableStyle([
        ('FONTNAME', (0, 0), (-1, -1), font_name),
        ('FONTSIZE', (0, 0), (-1, 0), 10),
        ('FONTSIZE', (0, 1), (-1, -1), 9),
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#f1f5f9')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.HexColor('#0f172a')),
        ('GRID', (0, 0), (-1, -1), 0.4, colors.HexColor('#cbd5e1')),
        ('ALIGN', (0, 0), (0, -1), 'CENTER'),
        ('ALIGN', (1, 0), (1, -1), 'LEFT'),
        ('ALIGN', (2, 1), (-1, -1), 'CENTER'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('LEFTPADDING', (0, 0), (-1, -1), 4),
        ('RIGHTPADDING', (0, 0), (-1, -1), 4),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
    ])
    total_row_idx = len(table_data) - 2
    defect_row_idx = len(table_data) - 1
    table_style.add('BACKGROUND', (0, total_row_idx), (-1, total_row_idx), colors.HexColor('#ecfdf5'))
    table_style.add('BACKGROUND', (0, defect_row_idx), (-1, defect_row_idx), colors.HexColor('#fff7ed'))
    table_style.add('FONTNAME', (0, total_row_idx), (-1, defect_row_idx), font_name)
    table.setStyle(table_style)

    story.append(table)
    story.append(Spacer(1, 8 * mm))
    story.append(Paragraph('Şöbə müdiri: Əhməd Əhmədli', meta_style))
    story.append(Paragraph('İmza: _______________', meta_style))

    doc.build(story)
    buffer.seek(0)
    response = HttpResponse(buffer.getvalue(), content_type='application/pdf')
    response['Content-Disposition'] = 'attachment; filename=\"inventar_qaime.pdf\"'
    return response


@login_required
def extract_report(request):
    rows, totals, product_count = _build_extract_report()
    context = {
        'active_page': 'extract',
        'report_title': 'Azərbaycan Dövlət Neft və Sənaye Universiteti (ADNSU) – Startup və TTO Şöbəsinin İnventar Siyahısı',
        'rows': rows,
        'totals': totals,
        'product_count': product_count,
        'report_date': timezone.now(),
        'status': request.GET.get('status'),
    }
    return render(request, 'warehouse/extract_report.html', context)


@login_required
def extract_report_export(request):
    rows, totals, product_count = _build_extract_report()
    export_format = (request.GET.get('format') or request.POST.get('format') or '').strip().lower()
    if export_format in {'xlsx', 'excel'}:
        return _extract_report_excel_response(rows, totals)
    if export_format == 'pdf':
        return _extract_report_pdf_response(rows, totals, product_count)
    return redirect('/extract/?status=export_invalid')


@login_required
def extract_report_pdf(request):
    rows, totals, product_count = _build_extract_report()
    return _extract_report_pdf_response(rows, totals, product_count)


@login_required
def products_list(request):
    form = ProductSearchForm(request.GET)
    qs = Product.objects.select_related('category').all()
    if form.is_valid():
        q = form.cleaned_data.get('q')
        if q:
            code_number = None
            code_match = re.fullmatch(r'i-(\d+)', q.strip().lower())
            if code_match:
                code_number = int(code_match.group(1))
            qs = qs.filter(
                Q(name__icontains=q) | Q(sku__icontains=q) | Q(description__icontains=q)
                | (Q(inventory_number=code_number) if code_number is not None else Q(pk__isnull=True))
            )

    qs = qs.annotate(total_quantity=Coalesce(Sum('balances__quantity'), Decimal('0')))
    defect_product_ids_qs = (
        StockMovement.objects
        .filter(_defect_note_filter())
        .values('product_id')
        .annotate(total=Coalesce(Sum('quantity'), Decimal('0')))
        .filter(total__lt=0)
        .values_list('product_id', flat=True)
    )

    stock_param = (request.GET.get('stock') or '').strip()
    if not stock_param and request.GET.get('low') == '1':
        stock_param = 'low'
    if stock_param not in {'', 'all', 'in', 'zero', 'low'}:
        stock_param = 'all'
    if not stock_param:
        stock_param = 'all'

    defect_only = request.GET.get('defect') == '1'
    if defect_only:
        qs = qs.filter(id__in=defect_product_ids_qs)

    if stock_param == 'in':
        qs = qs.filter(total_quantity__gt=0)
    elif stock_param == 'zero':
        qs = qs.filter(total_quantity__lte=0)
    elif stock_param == 'low':
        qs = qs.filter(total_quantity__lte=1)

    sort_param = (request.GET.get('sort') or 'name_asc').strip()
    sort_map = {
        'name_asc': ['name'],
        'name_desc': ['-name'],
        'stock_asc': ['total_quantity', 'name'],
        'stock_desc': ['-total_quantity', 'name'],
        'price_asc': ['price', 'name'],
        'price_desc': ['-price', 'name'],
    }
    qs = qs.order_by(*(sort_map.get(sort_param) or sort_map['name_asc']))
    if sort_param not in sort_map:
        sort_param = 'name_asc'

    warehouse_total = InventoryBalance.objects.aggregate(total=Coalesce(Sum('quantity'), Decimal('0')))['total'] or Decimal('0')
    assigned_total = DeviceAssignment.objects.filter(_active_assignment_filter()).aggregate(
        total=Coalesce(Sum('quantity'), Decimal('0'))
    )['total'] or Decimal('0')
    inventory_total = warehouse_total + assigned_total

    team_rows = (
        DeviceAssignment.objects
        .filter(_active_assignment_filter(), product__isnull=False)
        .values('product_id', 'team_id', 'team__name')
        .annotate(total=Coalesce(Sum('quantity'), Decimal('0')))
        .order_by('product_id', 'team__name', 'team_id')
    )
    team_map = {}
    for row in team_rows:
        team_map.setdefault(row['product_id'], []).append({
            'team_id': row['team_id'],
            'team_name': row['team__name'],
            'quantity': _format_quantity(row['total'] or Decimal('0')),
        })

    products = list(qs)
    for product in products:
        team_allocations = team_map.get(product.id, [])
        product.team_allocations = team_allocations
        product.team_allocations_json = json.dumps(team_allocations, ensure_ascii=False)
        product.team_count = len(team_allocations)
        product.current_team_display = f"Komanda ({product.team_count})" if team_allocations else '-'
        qty = to_decimal(getattr(product, 'total_quantity', Decimal('0')), Decimal('0'))
        product.stock_state_label, product.stock_state_class = _stock_state_from_quantity(qty)

    defect_rows = list(
        StockMovement.objects
        .filter(_defect_note_filter())
        .values('product_id', 'product__name', 'location__name')
        .annotate(total_signed=Coalesce(Sum('quantity'), Decimal('0')), last_seen=Max('created_at'))
        .order_by('product__name', 'location__name')
    )
    filtered_defect_rows = []
    for row in defect_rows:
        current_defect = _defect_current_from_total(row.get('total_signed'))
        if current_defect <= 0:
            continue
        row['defect_qty'] = current_defect
        filtered_defect_rows.append(row)

    defect_all = request.GET.get('defect_all') == '1'
    defect_rows_display = filtered_defect_rows if defect_all else filtered_defect_rows[:10]
    has_more_defects = len(filtered_defect_rows) > 10

    context = {
        'active_page': 'products',
        'form': form,
        'products': products,
        'status': request.GET.get('status'),
        'teams': Team.objects.filter(is_active=True),
        'deletion_reasons': ProductDeletionLog.Reason.choices,
        'inventory_total': inventory_total,
        'warehouse_total': warehouse_total,
        'assigned_total': assigned_total,
        'defect_rows': defect_rows_display,
        'defect_rows_total': len(filtered_defect_rows),
        'has_more_defects': has_more_defects,
        'defect_all': defect_all,
        'sort_param': sort_param,
        'stock_param': stock_param,
        'defect_only': defect_only,
        'categories': Category.objects.select_related('parent').all(),
    }
    return render(request, 'warehouse/products_list.html', context)


@login_required
@role_required([ROLE_ADMIN, ROLE_OPERATOR])
@require_POST
def product_mark_defect(request):
    product_id = request.POST.get('id')
    defect_quantity_raw = request.POST.get('defect_quantity')
    note = (request.POST.get('note') or '').strip()

    if not product_id:
        return JsonResponse({'ok': False, 'error': 'Məhsul seçilməyib'}, status=400)

    product = get_object_or_404(Product, pk=product_id)
    defect_quantity = to_decimal(defect_quantity_raw, Decimal('-1'))
    if defect_quantity <= 0:
        return JsonResponse({'ok': False, 'error': 'Defekt miqdarını düzgün daxil edin'}, status=400)
    unit_error = _validate_quantity_by_unit(product, defect_quantity)
    if unit_error:
        return JsonResponse({'ok': False, 'error': unit_error}, status=400)

    total_qty = product.balances.aggregate(total=Coalesce(Sum('quantity'), Decimal('0')))['total'] or Decimal('0')
    if total_qty <= 0:
        return JsonResponse({'ok': False, 'error': 'Bu məhsuldan stok qalmayıb'}, status=400)
    if defect_quantity > total_qty:
        return JsonResponse({'ok': False, 'error': f"Stokda yalnız {_format_quantity(total_qty)} var"}, status=400)

    balances = list(
        InventoryBalance.objects
        .select_related('location')
        .filter(product=product, quantity__gt=0)
        .order_by('-quantity', 'location__name')
    )
    if not balances:
        return JsonResponse({'ok': False, 'error': 'Defekt üçün stok lokasiyası tapılmadı'}, status=400)

    remaining = defect_quantity
    action_note = f"Defekt kimi qeyd edildi. {note}".strip()
    with transaction.atomic():
        for balance in balances:
            if remaining <= 0:
                break
            take = min(balance.quantity, remaining)
            try:
                apply_movement(
                    product=product,
                    location=balance.location,
                    delta=-take,
                    movement_type=StockMovement.MovementType.DEFECT,
                    user=request.user,
                    note=action_note,
                    allow_negative=can_force_negative_stock(request.user),
                )
            except ValidationError as exc:
                return JsonResponse({'ok': False, 'error': str(exc)}, status=400)
            remaining -= take

    if remaining > 0:
        return JsonResponse({'ok': False, 'error': 'Defekt çıxışı tam icra olunmadı'}, status=400)

    total_after = product.balances.aggregate(total=Coalesce(Sum('quantity'), Decimal('0')))['total'] or Decimal('0')
    defect_total = (
        StockMovement.objects
        .filter(product=product)
        .filter(_defect_note_filter())
        .aggregate(total=Coalesce(Sum('quantity'), Decimal('0')))['total'] or Decimal('0')
    )
    defect_total = _defect_current_from_total(defect_total)

    log_action(request.user, 'product.mark_defect', product, changes={
        'defect_quantity': str(defect_quantity),
        'remaining_stock': str(total_after),
        'note': note,
    })

    return JsonResponse({
        'ok': True,
        'id': product.id,
        'quantity': _format_quantity(total_after),
        'defect_total': _format_quantity(defect_total),
    })


@login_required
@role_required([ROLE_ADMIN, ROLE_OPERATOR])
@require_POST
def products_generate_barcodes(request):
    missing = Product.objects.filter(Q(barcode_token__isnull=True) | Q(barcode_token=''))
    updated = 0
    for product in missing:
        _ensure_barcode_token(product)
        updated += 1
    log_action(request.user, 'product.barcodes.generate_all', changes={'count': updated})
    return redirect('/products/?status=barcodes')


@login_required
@require_POST
def product_quick_update(request):
    if not _can_operate(request.user):
        return _forbidden()
    product_id = request.POST.get('id')
    if not product_id:
        return JsonResponse({'ok': False, 'error': 'Missing id'}, status=400)

    product = get_object_or_404(Product, pk=product_id)
    old_values = {
        'sku': product.sku,
        'name': product.name,
        'description': product.description,
        'price': str(product.price),
        'image': product.image.name if product.image else '',
    }
    sku = (request.POST.get('sku') or '').strip()
    name = (request.POST.get('name') or '').strip()
    description = (request.POST.get('description') or '').strip()
    price = (request.POST.get('price') or '').strip()
    quantity = (request.POST.get('quantity') or '').strip()
    location_name = (request.POST.get('location') or 'Əsas Anbar').strip()
    image = request.FILES.get('image')
    image_url = (request.POST.get('image_url') or '').strip()

    if not name:
        return JsonResponse({'ok': False, 'error': 'Ad boş ola bilməz'}, status=400)
    if sku:
        exists = Product.objects.exclude(pk=product.pk).filter(sku=sku).exists()
        if exists:
            suggested = _suggest_sku(sku)
            return JsonResponse({'ok': False, 'error': 'SKU artıq mövcuddur', 'suggested_sku': suggested}, status=400)

    product.sku = sku or product.sku
    product.name = name
    product.description = description
    if price != '':
        product.price = to_decimal(price, product.price)
    image_changed = False
    if image:
        product.image = image
        image_changed = True
    elif image_url:
        try:
            _set_product_image_from_url(product, image_url)
            image_changed = True
        except ValidationError as exc:
            return JsonResponse({'ok': False, 'error': str(exc)}, status=400)
    product.save()

    total_before = product.balances.aggregate(total=Sum('quantity'))['total'] or Decimal('0')
    if quantity != '':
        if not can_set_balance(request.user):
            return JsonResponse({'ok': False, 'error': 'Stok təyin etmə yalnız admin üçün icazəlidir'}, status=403)
        new_quantity = to_decimal(quantity, Decimal('-1'))
        if new_quantity < 0:
            return JsonResponse({'ok': False, 'error': 'Miqdar mənfi ola bilməz (minimum 0).'}, status=400)
        unit_error = _validate_quantity_by_unit(product, new_quantity, allow_zero=True)
        if unit_error:
            return JsonResponse({'ok': False, 'error': unit_error}, status=400)
        location = get_or_create_location(location_name)
        try:
            set_balance(
                product=product,
                location=location,
                new_quantity=new_quantity,
                user=request.user,
                note='Quick edit',
                allow_negative=can_force_negative_stock(request.user),
            )
        except ValidationError as exc:
            return JsonResponse({'ok': False, 'error': str(exc)}, status=400)

    total_qty = product.balances.aggregate(total=Sum('quantity'))['total'] or Decimal('0')
    changes = {}
    if old_values['sku'] != product.sku:
        changes['sku'] = {'from': old_values['sku'], 'to': product.sku}
    if old_values['name'] != product.name:
        changes['name'] = {'from': old_values['name'], 'to': product.name}
    if old_values['description'] != product.description:
        changes['description'] = {'from': old_values['description'], 'to': product.description}
    if old_values['price'] != str(product.price):
        changes['price'] = {'from': old_values['price'], 'to': str(product.price)}
    if image_changed and old_values['image'] != (product.image.name if product.image else ''):
        changes['image'] = {'from': old_values['image'], 'to': product.image.name}
    if quantity != '':
        changes['quantity'] = {'from': str(total_before), 'to': str(total_qty)}
    if changes:
        log_action(request.user, 'product.quick_update', product, changes=changes)
    stock_state_label, stock_state_class = _stock_state_from_quantity(total_qty)
    return JsonResponse({
        'ok': True,
        'id': product.id,
        'sku': product.sku,
        'name': product.name,
        'description': product.description,
        'price': str(product.price),
        'quantity': _format_quantity(total_qty),
        'image_url': product.image.url if product.image else '',
        'image_name': Path(product.image.name).name if product.image else '',
        'stock_state_label': stock_state_label,
        'stock_state_class': stock_state_class,
    })


def _suggest_sku(sku):
    raw = (sku or '').strip()
    if raw.isdigit():
        existing = Product.objects.values_list('sku', flat=True)
        nums = []
        for s in existing:
            if s.isdigit():
                nums.append(int(s))
        return str((max(nums) + 1) if nums else (int(raw) + 1))

    match = re.match(r'^(.*?)(?:[-_]?)(\d+)$', raw)
    base = match.group(1) if match else raw

    existing = Product.objects.filter(sku__startswith=base).values_list('sku', flat=True)
    max_num = 1
    for s in existing:
        if s == base:
            max_num = max(max_num, 1)
            continue
        m2 = re.match(rf'^{re.escape(base)}(?:[-_]?)(\d+)$', s)
        if m2:
            max_num = max(max_num, int(m2.group(1)))

    if not base:
        return str(max_num + 1)
    return f"{base}-{max_num + 1}"


@login_required
@require_POST
def product_bulk_action(request):
    action = request.POST.get('action')
    ids = request.POST.getlist('ids[]') or request.POST.getlist('ids')
    if not action or not ids:
        return JsonResponse({'ok': False, 'error': 'Seçim yoxdur'}, status=400)

    products = Product.objects.filter(id__in=ids)
    if action == 'set_category':
        if not _can_operate(request.user):
            return _forbidden()
        category_id = request.POST.get('category') or None
        category = Category.objects.filter(pk=category_id).first() if category_id else None
        if category_id and not category:
            return JsonResponse({'ok': False, 'error': 'Kateqoriya tapılmadı'}, status=404)
        changed_ids = list(products.values_list('id', flat=True))
        products.update(category=category)
        log_action(request.user, 'product.bulk_set_category', changes={
            'product_ids': changed_ids,
            'category': category.name if category else '',
        })
        return JsonResponse({'ok': True, 'updated': changed_ids, 'category': category.name if category else ''})
    if action == 'delete':
        if not _can_admin(request.user):
            return _forbidden()
        reason = (request.POST.get('reason') or ProductDeletionLog.Reason.OTHER).strip()
        note = (request.POST.get('note') or '').strip()
        team_id = request.POST.get('team') or None
        team = Team.objects.filter(id=team_id).first() if team_id else None

        valid_reasons = {choice for choice, _label in ProductDeletionLog.Reason.choices}
        if reason not in valid_reasons:
            return JsonResponse({'ok': False, 'error': 'Silmə səbəbi yanlışdır'}, status=400)

        if reason == ProductDeletionLog.Reason.STARTUP_TEAM and not team:
            return JsonResponse({'ok': False, 'error': 'Komanda seçilməlidir'}, status=400)

        deleted_ids = []
        for product in products:
            total_qty = product.balances.aggregate(total=Sum('quantity'))['total'] or Decimal('0')
            ProductDeletionLog.objects.create(
                product_name=product.name,
                sku=product.sku,
                quantity_snapshot=total_qty,
                reason=reason,
                note=note,
                team=team,
                deleted_by=request.user,
            )
            if reason == ProductDeletionLog.Reason.STARTUP_TEAM and team:
                DeviceAssignment.objects.create(
                    team=team,
                    product=product,
                    product_name=product.name,
                    sku=product.sku,
                    quantity=total_qty,
                    note=note or 'Bulk delete - Startup team',
                    created_by=request.user,
                )
            log_action(request.user, 'product.bulk_delete', product, changes={
                'reason': reason,
                'note': note,
                'team': team.name if team else '',
                'quantity_snapshot': str(total_qty),
            })
            closed_assignments = _close_active_assignments_for_deleted_product(
                product,
                note_suffix='Məhsul sistemdən silindi (bulk)',
            )
            if closed_assignments:
                create_notification(
                    f"Bulk silmədə {closed_assignments} aktiv təhvil bağlandı: {product.name}",
                    level='INFO',
                )
            deleted_ids.append(product.id)
            product.delete()

        return JsonResponse({'ok': True, 'deleted': deleted_ids})

    if action == 'set_stock':
        if not can_set_balance(request.user):
            return _forbidden()
        quantity = request.POST.get('quantity')
        if quantity in (None, ''):
            return JsonResponse({'ok': False, 'error': 'Miqdar daxil edin'}, status=400)
        location_name = (request.POST.get('location') or 'Əsas Anbar').strip()
        location = get_or_create_location(location_name)
        updated = {}
        for product in products:
            try:
                set_balance(
                    product=product,
                    location=location,
                    new_quantity=to_decimal(quantity),
                    user=request.user,
                    note='Bulk set stock',
                    allow_negative=can_force_negative_stock(request.user),
                )
            except ValidationError as exc:
                return JsonResponse({'ok': False, 'error': str(exc)}, status=400)
            total_qty = product.balances.aggregate(total=Sum('quantity'))['total'] or Decimal('0')
            updated[str(product.id)] = str(total_qty)
            log_action(request.user, 'product.bulk_set_stock', product, changes={
                'location': location.name,
                'quantity': str(total_qty),
            })
        return JsonResponse({'ok': True, 'updated': updated})

    return JsonResponse({'ok': False, 'error': 'Yanlış əməliyyat'}, status=400)


@login_required
@role_required([ROLE_ADMIN, ROLE_OPERATOR])
def product_create(request):
    if request.method == 'POST':
        form = ProductForm(request.POST, request.FILES)
        if form.is_valid():
            product = form.save(commit=False)
            if not product.sku:
                product.sku = product.name
            product.category = form.cleaned_data.get('category')
            if not product.barcode_token:
                product.barcode_token = _generate_barcode_token()
            product.save()

            quantity = form.cleaned_data.get('quantity')
            if quantity is not None:
                if not can_set_balance(request.user):
                    form.add_error('quantity', 'Stok təyin etmə yalnız admin üçündür.')
                    context = {
                        'active_page': 'products',
                        'form': form,
                        'mode': 'create',
                    }
                    return render(request, 'warehouse/product_form.html', context)
                location_name = form.cleaned_data.get('location') or 'Əsas Anbar'
                location = get_or_create_location(location_name)
                try:
                    set_balance(
                        product=product,
                        location=location,
                        new_quantity=quantity,
                        user=request.user,
                        note='Manual create',
                        allow_negative=can_force_negative_stock(request.user),
                    )
                except ValidationError as exc:
                    form.add_error('quantity', str(exc))
                    context = {
                        'active_page': 'products',
                        'form': form,
                        'mode': 'create',
                    }
                    return render(request, 'warehouse/product_form.html', context)
            log_action(request.user, 'product.create', product, changes={
                'sku': product.sku,
                'name': product.name,
            })
            return redirect('/products/?status=created')
    else:
        form = ProductForm()

    context = {
        'active_page': 'products',
        'form': form,
        'mode': 'create',
    }
    return render(request, 'warehouse/product_form.html', context)


@login_required
@role_required([ROLE_ADMIN, ROLE_OPERATOR])
def product_edit(request, pk):
    product = get_object_or_404(Product, pk=pk)
    if request.method == 'POST':
        old = {'sku': product.sku, 'name': product.name, 'price': str(product.price)}
        form = ProductForm(request.POST, request.FILES, instance=product)
        if form.is_valid():
            product = form.save(commit=False)
            product.category = form.cleaned_data.get('category')
            if not product.sku:
                product.sku = product.name
            if not product.barcode_token:
                product.barcode_token = _generate_barcode_token()
            product.save()

            quantity = form.cleaned_data.get('quantity')
            if quantity is not None:
                if not can_set_balance(request.user):
                    form.add_error('quantity', 'Stok təyin etmə yalnız admin üçündür.')
                    context = {
                        'active_page': 'products',
                        'form': form,
                        'mode': 'edit',
                        'product': product,
                    }
                    return render(request, 'warehouse/product_form.html', context)
                location_name = form.cleaned_data.get('location') or 'Əsas Anbar'
                location = get_or_create_location(location_name)
                try:
                    set_balance(
                        product=product,
                        location=location,
                        new_quantity=quantity,
                        user=request.user,
                        note='Manual edit',
                        allow_negative=can_force_negative_stock(request.user),
                    )
                except ValidationError as exc:
                    form.add_error('quantity', str(exc))
                    context = {
                        'active_page': 'products',
                        'form': form,
                        'mode': 'edit',
                        'product': product,
                    }
                    return render(request, 'warehouse/product_form.html', context)
            changes = {}
            if old['sku'] != product.sku:
                changes['sku'] = {'from': old['sku'], 'to': product.sku}
            if old['name'] != product.name:
                changes['name'] = {'from': old['name'], 'to': product.name}
            if old['price'] != str(product.price):
                changes['price'] = {'from': old['price'], 'to': str(product.price)}
            if changes:
                log_action(request.user, 'product.edit', product, changes=changes)
            return redirect('/products/?status=updated')
    else:
        form = ProductForm(instance=product)

    context = {
        'active_page': 'products',
        'form': form,
        'mode': 'edit',
        'product': product,
    }
    return render(request, 'warehouse/product_form.html', context)


@login_required
@role_required([ROLE_ADMIN])
def product_delete(request, pk):
    product = get_object_or_404(Product, pk=pk)
    if request.method == 'POST':
        form = ProductDeleteForm(request.POST)
        if form.is_valid():
            total_qty = product.balances.aggregate(total=Sum('quantity'))['total'] or Decimal('0')
            reason = form.cleaned_data['reason']
            team = form.cleaned_data.get('team')
            note = form.cleaned_data.get('note', '')

            ProductDeletionLog.objects.create(
                product_name=product.name,
                sku=product.sku,
                quantity_snapshot=total_qty,
                reason=reason,
                note=note,
                team=team,
                deleted_by=request.user,
            )

            if reason == ProductDeletionLog.Reason.STARTUP_TEAM and team:
                DeviceAssignment.objects.create(
                    team=team,
                    product=product,
                    product_name=product.name,
                    sku=product.sku,
                    quantity=total_qty,
                    note=note or 'Product deleted - Startup team',
                    created_by=request.user,
                )

            log_action(request.user, 'product.delete', product, changes={
                'reason': reason,
                'note': note,
                'team': team.name if team else '',
                'quantity_snapshot': str(total_qty),
            })
            closed_assignments = _close_active_assignments_for_deleted_product(
                product,
                note_suffix='Məhsul sistemdən silindi',
            )
            if closed_assignments:
                create_notification(
                    f"Məhsul silinərkən {closed_assignments} aktiv təhvil bağlandı: {product.name}",
                    level='INFO',
                )
            product.delete()
            return redirect('/products/?status=deleted')
    else:
        form = ProductDeleteForm()

    context = {
        'active_page': 'products',
        'product': product,
        'form': form,
    }
    return render(request, 'warehouse/product_confirm_delete.html', context)


@login_required
def handover_list(request):
    ItemFormSet = formset_factory(DeviceAssignmentItemForm, extra=5)
    if request.method == 'POST':
        if not _can_operate(request.user):
            return _forbidden()
        header_form = HandoverHeaderForm(request.POST)
        formset = ItemFormSet(request.POST)
        if header_form.is_valid() and formset.is_valid():
            team = header_form.cleaned_data['team']
            location_name = header_form.cleaned_data.get('location') or 'Əsas Anbar'
            location = get_or_create_location(location_name)
            header_note = header_form.cleaned_data.get('note', '')

            created_any = False
            created_items = []
            handover_error = None
            try:
                with transaction.atomic():
                    for form in formset:
                        if not form.has_changed():
                            continue
                        product = form.cleaned_data.get('product')
                        quantity = form.cleaned_data.get('quantity')
                        note = form.cleaned_data.get('note', '')
                        if not product or quantity is None:
                            continue

                        assignment = DeviceAssignment.objects.create(
                            team=team,
                            product=product,
                            product_name=product.name,
                            sku=product.sku,
                            location=location,
                            quantity=quantity,
                            note=note or header_note,
                            created_by=request.user,
                            status=DeviceAssignment.Status.ACTIVE,
                        )

                        apply_movement(
                            product=product,
                            location=location,
                            delta=-abs(quantity),
                            movement_type=StockMovement.MovementType.OUT,
                            user=request.user,
                            note='Təhvil verildi',
                            allow_negative=can_force_negative_stock(request.user),
                        )
                        create_notification(
                            f"Komandaya təhvil verildi: {product.name} -> {team.name} ({quantity})",
                            level='INFO',
                            product=product,
                        )
                        created_any = True
                        created_items.append({
                            'product': product.name,
                            'sku': product.sku,
                            'quantity': str(quantity),
                            'assignment_id': assignment.id,
                        })
            except ValidationError as exc:
                handover_error = str(exc)

            if handover_error:
                header_form.add_error(None, handover_error)
            elif created_any:
                log_action(request.user, 'handover.create', changes={
                    'team': team.name,
                    'location': location.name,
                    'items': created_items,
                })
                return redirect('/handover/?status=created')
    else:
        header_form = HandoverHeaderForm()
        formset = ItemFormSet()

    assignments = DeviceAssignment.objects.select_related('team', 'product', 'location')
    teams = Team.objects.filter(is_active=True)
    active_assignments = (
        DeviceAssignment.objects.filter(_active_assignment_filter())
        .values('team_id', 'product_name')
        .annotate(total=Sum('quantity'))
    )
    product_map = {}
    for row in active_assignments:
        product_map.setdefault(row['team_id'], []).append({
            'name': row['product_name'],
            'qty': str(row['total'] or Decimal('0')),
        })
    idea_counts = (
        Idea.objects.values('team_id', 'status')
        .annotate(total=Count('id'))
    )
    idea_map = {}
    for row in idea_counts:
        idea_map.setdefault(row['team_id'], {})[row['status']] = row['total']

    team_payload = []
    for team in teams:
        idea_stat = idea_map.get(team.id, {})
        total_ideas = sum(idea_stat.values()) if idea_stat else 0
        done_ideas = idea_stat.get(Idea.Status.COMPLETED, 0)
        progress = int(round((done_ideas / total_ideas) * 100)) if total_ideas else 0
        startups = [s.strip() for s in (team.startup_names or '').split(',') if s.strip()]
        team_payload.append({
            'id': team.id,
            'name': team.name,
            'startups': startups,
            'description': team.description or '',
            'products': product_map.get(team.id, []),
            'idea_total': total_ideas,
            'idea_done': done_ideas,
            'idea_progress': progress,
        })

    stock_rows = (
        InventoryBalance.objects
        .values('product_id', 'location__name')
        .annotate(total=Coalesce(Sum('quantity'), Decimal('0')))
    )
    stock_payload = {}
    for row in stock_rows:
        product_id = row['product_id']
        location_name = row['location__name'] or 'Əsas Anbar'
        stock_payload.setdefault(str(product_id), {})[location_name] = _format_quantity(row['total'] or Decimal('0'))

    context = {
        'active_page': 'handover',
        'header_form': header_form,
        'formset': formset,
        'assignments': assignments,
        'status': request.GET.get('status'),
        'team_payload': team_payload,
        'stock_payload': stock_payload,
    }
    return render(request, 'warehouse/handover.html', context)


@login_required
@role_required([ROLE_ADMIN])
def handover_delete(request, pk):
    assignment = get_object_or_404(DeviceAssignment, pk=pk)
    if request.method == 'POST':
        try:
            with transaction.atomic():
                # Lock the row so a concurrent return cannot also put the same
                # outstanding quantity back into stock.
                locked = DeviceAssignment.objects.select_for_update().filter(pk=assignment.pk).first()
                if locked is None:
                    return redirect('/handover/?status=deleted')
                assignment = locked
                outstanding = to_decimal(assignment.quantity, Decimal('0'))
                changes = {
                    'team': assignment.team.name if assignment.team else '',
                    'product': assignment.product_name,
                    'quantity': str(assignment.quantity),
                    'status': assignment.status,
                    'stock_returned': '0',
                }
                is_open = assignment.status in (DeviceAssignment.Status.ACTIVE, DeviceAssignment.Status.PARTIAL)
                if is_open and outstanding > 0:
                    product = Product.objects.filter(pk=assignment.product_id).first() if assignment.product_id else None
                    if product:
                        # Mirror of the handover OUT movement: the not-yet-returned
                        # quantity goes back to the location it was issued from.
                        location = assignment.location or get_or_create_location('Əsas Anbar')
                        apply_movement(
                            product=product,
                            location=location,
                            delta=abs(outstanding),
                            movement_type=StockMovement.MovementType.IN,
                            user=request.user,
                            note='Təhvil silindi: qaytarıldı',
                            allow_negative=can_force_negative_stock(request.user),
                        )
                        changes['stock_returned'] = str(outstanding)
                        changes['stock_location'] = location.name
                    else:
                        logger.warning(
                            'handover_delete: open assignment has missing product, deleted without stock return',
                            extra={'assignment_id': assignment.id, 'product_id': assignment.product_id, 'user_id': request.user.id},
                        )
                        changes['stock_return_skipped'] = 'missing_product'
                log_action(request.user, 'handover.delete', assignment, changes=changes)
                assignment.delete()
        except ValidationError as exc:
            logger.warning(
                'handover_delete stock return failed: %s',
                str(exc),
                extra={'assignment_id': assignment.id, 'user_id': request.user.id},
            )
            log_action(request.user, 'handover.delete.failed_validation', assignment, changes={
                'assignment_id': assignment.id,
                'error': str(exc),
            })
            return redirect('/handover/?status=error')
        return redirect('/handover/?status=deleted')

    context = {
        'active_page': 'handover',
        'assignment': assignment,
    }
    return render(request, 'warehouse/handover_delete.html', context)


@login_required
@require_POST
@role_required([ROLE_ADMIN, ROLE_OPERATOR])
def handover_return(request, pk):
    assignment = get_object_or_404(DeviceAssignment, pk=pk)
    if assignment.status == DeviceAssignment.Status.RETURNED:
        return redirect('/handover/?status=returned')

    raw_return_qty = (request.POST.get('return_qty') or '').strip()
    return_qty = None
    if raw_return_qty:
        return_qty = to_decimal(raw_return_qty, None)
        if return_qty is None:
            return redirect('/handover/?status=return_invalid')

    product = Product.objects.filter(pk=assignment.product_id).first()
    if not product:
        logger.error(
            'handover_return: assignment has missing product',
            extra={'assignment_id': assignment.id, 'product_id': assignment.product_id, 'user_id': request.user.id if request.user.is_authenticated else None},
        )
        log_action(request.user, 'handover.return.failed_missing_product', assignment, changes={
            'assignment_id': assignment.id,
            'product_id': assignment.product_id,
            'team': assignment.team.name if assignment.team else '',
        })
        create_notification(
            f"Qaytarma mümkün olmadı: məhsul silinib (assignment #{assignment.id})",
            level='WARN',
        )
        return redirect('/handover/?status=missing_product')

    try:
        with transaction.atomic():
            # Re-read under a row lock: a concurrent return/delete may have changed
            # the row since the unlocked read above. Everything below must be
            # computed from the locked row, otherwise two requests can both pass
            # the status check and return the same quantity twice.
            locked = DeviceAssignment.objects.select_for_update().filter(pk=assignment.pk).first()
            if locked is None:
                return redirect('/handover/?status=deleted')
            assignment = locked
            if assignment.status == DeviceAssignment.Status.RETURNED:
                return redirect('/handover/?status=returned')
            if assignment.product_id != product.pk:
                logger.error(
                    'handover_return: product detached from assignment during return',
                    extra={'assignment_id': assignment.id, 'product_id': product.pk, 'user_id': request.user.id},
                )
                return redirect('/handover/?status=missing_product')

            original_qty = to_decimal(assignment.quantity, Decimal('0'))
            qty_to_return = return_qty if return_qty is not None else original_qty
            qty_to_return = to_decimal(qty_to_return, Decimal('0'))
            if qty_to_return <= 0:
                return redirect('/handover/?status=return_invalid')
            if qty_to_return != qty_to_return.to_integral_value():
                return redirect('/handover/?status=return_invalid')
            if assignment.quantity is None:
                return redirect('/handover/?status=return_invalid')
            if qty_to_return > original_qty:
                return redirect('/handover/?status=return_invalid')

            remaining = original_qty - qty_to_return
            if remaining <= 0:
                assignment.returned_at = timezone.now()
                assignment.status = DeviceAssignment.Status.RETURNED
                assignment.quantity = original_qty
            else:
                assignment.returned_at = None
                assignment.status = DeviceAssignment.Status.PARTIAL
                assignment.quantity = remaining
            assignment.save(update_fields=['returned_at', 'status', 'quantity'])

            if qty_to_return != 0:
                location = assignment.location or get_or_create_location('Əsas Anbar')
                apply_movement(
                    product=product,
                    location=location,
                    delta=abs(qty_to_return),
                    movement_type=StockMovement.MovementType.IN,
                    user=request.user,
                    note='Geri qaytarıldı',
                    allow_negative=can_force_negative_stock(request.user),
                )
    except ValidationError as exc:
        logger.warning(
            'handover_return validation failed: %s',
            str(exc),
            extra={'assignment_id': assignment.id, 'user_id': request.user.id if request.user.is_authenticated else None},
        )
        log_action(request.user, 'handover.return.failed_validation', assignment, changes={
            'assignment_id': assignment.id,
            'error': str(exc),
        })
        create_notification(
            f"Qaytarma xətası: {assignment.product_name} üçün əməliyyat alınmadı.",
            level='WARN',
            product=product,
        )
        return redirect('/handover/?status=error')
    except Exception:
        logger.exception(
            'handover_return unexpected error',
            extra={'assignment_id': assignment.id, 'user_id': request.user.id if request.user.is_authenticated else None},
        )
        log_action(request.user, 'handover.return.failed_unexpected', assignment, changes={
            'assignment_id': assignment.id,
        })
        create_notification(
            f"Sistem xətası: qaytarma alınmadı (#{assignment.id})",
            level='ERROR',
            product=product,
        )
        return redirect('/handover/?status=error')

    log_action(request.user, 'handover.return', assignment, changes={
        'team': assignment.team.name if assignment.team else '',
        'product': assignment.product_name,
        'quantity': str(assignment.quantity),
        'returned_qty': str(qty_to_return),
    })
    return redirect('/handover/?status=returned')


@login_required
def teams_list(request):
    if request.method == 'POST':
        if not _can_admin(request.user):
            return _forbidden()
        action = (request.POST.get('action') or '').strip()
        if action in {'approve_request', 'reject_request'}:
            request_id = request.POST.get('team_request_id')
            review_note = (request.POST.get('review_note') or '').strip()
            team_request = TeamRequest.objects.filter(pk=request_id).first()
            if not team_request:
                return redirect('/teams/?status=request_missing')
            try:
                if action == 'approve_request':
                    team_request, team = approve_team_request(
                        team_request=team_request,
                        reviewed_by=request.user,
                        review_note=review_note,
                    )
                    log_action(
                        request.user,
                        'team.request.approve',
                        team,
                        changes={
                            'team_request_id': team_request.id,
                            'team_name': team.name,
                            'requested_by': team_request.requested_by.username if team_request.requested_by else '',
                        },
                    )
                    return redirect('/teams/?status=request_approved')

                team_request = reject_team_request(
                    team_request=team_request,
                    reviewed_by=request.user,
                    review_note=review_note,
                )
                log_action(
                    request.user,
                    'team.request.reject',
                    team_request,
                    changes={
                        'team_request_id': team_request.id,
                        'team_name': team_request.name,
                        'requested_by': team_request.requested_by.username if team_request.requested_by else '',
                        'review_note': team_request.review_note,
                    },
                )
                return redirect('/teams/?status=request_rejected')
            except TeamRequestError:
                return redirect('/teams/?status=request_error')

        if action == 'update_product_request_status':
            request_id = request.POST.get('product_request_id')
            status_value = (request.POST.get('product_request_status') or '').strip()
            review_note = (request.POST.get('product_request_review_note') or '').strip()
            product_request = ProductRequest.objects.filter(pk=request_id).first()
            if not product_request:
                return redirect('/teams/?status=product_request_missing')

            valid_statuses = {choice for choice, _ in ProductRequest.Status.choices}
            if status_value not in valid_statuses:
                return redirect('/teams/?status=product_request_status_invalid')

            now = timezone.now()
            if status_value == ProductRequest.Status.PENDING:
                product_request.status = ProductRequest.Status.PENDING
                product_request.reviewed_by = None
                product_request.reviewed_at = None
                product_request.review_note = ''
                product_request.save(update_fields=['status', 'reviewed_by', 'reviewed_at', 'review_note'])
            else:
                product_request.status = status_value
                product_request.reviewed_by = request.user
                product_request.reviewed_at = now
                product_request.review_note = review_note
                product_request.save(update_fields=['status', 'reviewed_by', 'reviewed_at', 'review_note'])

            log_action(
                request.user,
                'product.request.status_update',
                product_request,
                changes={
                    'product_request_id': product_request.id,
                    'status': product_request.status,
                    'review_note': product_request.review_note,
                },
            )
            return redirect('/teams/?status=product_request_updated')

        if action == 'add_category':
            name = (request.POST.get('category_name') or '').strip()
            if name:
                TeamCategory.objects.get_or_create(name=name)
                return redirect('/teams/?status=category_added')
            return redirect('/teams/?status=category_empty')

        ids = request.POST.getlist('team_ids')
        if action and ids:
            qs = Team.objects.filter(id__in=ids)
            if action == 'activate':
                qs.update(is_active=True)
                return redirect('/teams/?status=bulk_updated')
            if action == 'deactivate':
                qs.update(is_active=False)
                return redirect('/teams/?status=bulk_updated')
            if action == 'set_category':
                category_id = request.POST.get('category_id') or None
                category = TeamCategory.objects.filter(id=category_id).first() if category_id else None
                qs.update(category=category)
                return redirect('/teams/?status=bulk_updated')
        return redirect('/teams/?status=bulk_empty')

    show = (request.GET.get('show') or 'active').strip()
    category_filter = (request.GET.get('category') or '').strip()
    teams = list(
        Team.objects.prefetch_related(
            Prefetch('students', queryset=Student.objects.order_by('full_name').prefetch_related('roles')),
            Prefetch('memberships', queryset=TeamMembership.objects.filter(is_active=True).select_related('student', 'role')),
        ).all()
    )
    categories = list(TeamCategory.objects.all())
    team_ids = [team.id for team in teams]
    stats_map = {team_id: {'qty': Decimal('0'), 'value': Decimal('0')} for team_id in team_ids}

    active_statuses = [DeviceAssignment.Status.ACTIVE, DeviceAssignment.Status.PARTIAL]
    assignments = (
        DeviceAssignment.objects
        .filter(team_id__in=team_ids, status__in=active_statuses)
        .select_related('product')
    )
    for assignment in assignments:
        stats = stats_map.get(assignment.team_id)
        if not stats:
            continue
        qty = to_decimal(assignment.quantity, Decimal('0'))
        stats['qty'] += qty
        if assignment.product and assignment.product.price is not None:
            stats['value'] += qty * to_decimal(assignment.product.price, Decimal('0'))

    idea_rows = (
        Idea.objects
        .filter(team_id__in=team_ids)
        .values('team_id', 'status')
        .annotate(total=Count('id'))
    )
    idea_map = {team_id: {} for team_id in team_ids}
    for row in idea_rows:
        idea_map.setdefault(row['team_id'], {})[row['status']] = row['total']

    latest_ideas = (
        Idea.objects
        .filter(team_id__in=team_ids)
        .order_by('team_id', '-created_at')
    )
    latest_map = {}
    for idea in latest_ideas:
        if idea.team_id not in latest_map:
            latest_map[idea.team_id] = idea

    palette = [
        '#1a6f5b', '#2563eb', '#7c3aed', '#ef4444', '#f97316', '#f59e0b',
        '#10b981', '#0ea5e9', '#14b8a6', '#84cc16', '#22c55e', '#a855f7',
        '#ec4899', '#e11d48', '#0f766e', '#475569', '#0891b2', '#9333ea',
        '#c026d3', '#b91c1c', '#0f4c3a', '#0369a1', '#f43f5e', '#15803d',
    ]

    def score_color(score):
        score = max(0, min(100, int(score)))
        r1, g1, b1 = 239, 68, 68
        r2, g2, b2 = 34, 197, 94
        r = int(r1 + (r2 - r1) * score / 100)
        g = int(g1 + (g2 - g1) * score / 100)
        b = int(b1 + (b2 - b1) * score / 100)
        return f"#{r:02x}{g:02x}{b:02x}"

    def format_qty(value):
        dec = to_decimal(value, Decimal('0'))
        normalized = dec.quantize(Decimal('0.001'))
        text = f"{normalized:f}".rstrip('0').rstrip('.')
        return text or '0'

    def initials(name):
        parts = [p for p in (name or '').split() if p]
        if not parts:
            return ''
        if len(parts) == 1:
            return parts[0][:2].upper()
        return (parts[0][0] + parts[-1][0]).upper()

    def team_color_hex(team):
        if team.color_hex:
            return team.color_hex
        if team.id:
            return palette[team.id % len(palette)]
        return palette[0]

    def category_color_hex(category):
        if category and category.id:
            return palette[category.id % len(palette)]
        return palette[0]

    team_cards = []
    for team in teams:
        idea_counts = idea_map.get(team.id, {})
        idea_total = sum(idea_counts.values()) if idea_counts else 0
        score_percent = int(getattr(team, 'score_percent', 0) or 0)
        score_color_hex = score_color(score_percent)
        latest = latest_map.get(team.id)
        stats = stats_map.get(team.id, {'qty': Decimal('0'), 'value': Decimal('0')})
        membership_list = list(team.memberships.all())
        student_list = [membership.student for membership in membership_list] or list(team.students.all())
        student_badges = []
        for student in student_list[:4]:
            role_names = [role.name for role in student.roles.all()]
            membership = next((row for row in membership_list if row.student_id == student.id), None)
            role_label = membership.role.name if membership and membership.role else (role_names[0] if role_names else '')
            student_badges.append({
                'name': student.full_name,
                'initials': initials(student.full_name),
                'photo_url': student.photo.url if student.photo else '',
                'role': role_label,
            })
        extra_students = max(0, len(student_list) - len(student_badges))
        team_cards.append({
            'id': team.id,
            'name': team.name,
            'description': team.description,
            'tagline': team.tagline,
            'industry': team.industry,
            'development_stage': team.development_stage,
            'contact_email': team.contact_email,
            'website': team.website,
            'logo_url': team.logo.url if team.logo else '',
            'startup_names': team.startup_names,
            'category_name': team.category.name if team.category else '',
            'category_id': str(team.category_id or ''),
            'category_color': category_color_hex(team.category) if team.category else '',
            'is_active': team.is_active,
            'color_hex': team_color_hex(team),
            'item_count': stats['qty'],
            'item_count_display': format_qty(stats['qty']),
            'total_value': stats['value'],
            'idea_total': idea_total,
            'score_percent': score_percent,
            'score_color': score_color_hex,
            'latest_idea': latest.title if latest else '',
            'latest_status': latest.get_status_display() if latest else '',
            'students': student_badges,
            'extra_students': extra_students,
        })
    team_requests = []
    product_requests = []
    if _can_admin(request.user):
        team_requests = list(
            TeamRequest.objects
            .select_related('requested_by', 'reviewed_by', 'approved_team')
            .order_by('-created_at')[:40]
        )
        product_requests = list(
            ProductRequest.objects
            .select_related('requested_by', 'reviewed_by')
            .prefetch_related('items')
            .order_by('-created_at')[:40]
        )
    context = {
        'active_page': 'teams',
        'teams': teams,
        'team_cards': team_cards,
        'team_requests': team_requests,
        'product_requests': product_requests,
        'pending_team_request_count': sum(1 for row in team_requests if row.status == TeamRequest.Status.PENDING),
        'pending_product_request_count': sum(1 for row in product_requests if row.status == ProductRequest.Status.PENDING),
        'status': request.GET.get('status'),
        'categories': categories,
        'category_filters': [
            {'id': cat.id, 'name': cat.name, 'color': category_color_hex(cat)}
            for cat in categories
        ],
        'show': show,
        'category_filter': category_filter,
    }
    return render(request, 'warehouse/teams_list.html', context)


@login_required
def team_detail(request, pk):
    team = get_object_or_404(Team, pk=pk)
    memberships = team.memberships.filter(is_active=True).select_related('student', 'role').order_by('-is_primary', 'student__full_name')
    students = Student.objects.filter(Q(team=team) | Q(team_memberships__team=team, team_memberships__is_active=True)).distinct().order_by('full_name')
    ideas = Idea.objects.filter(team=team).order_by('-created_at')

    active_statuses = [DeviceAssignment.Status.ACTIVE, DeviceAssignment.Status.PARTIAL]
    assignments = (
        DeviceAssignment.objects
        .filter(team=team)
        .select_related('product', 'location')
        .order_by('-assigned_at')
    )
    active_assignments = [a for a in assignments if a.status in active_statuses]

    total_qty = Decimal('0')
    total_value = Decimal('0')
    for assignment in active_assignments:
        qty = to_decimal(assignment.quantity, Decimal('0'))
        total_qty += qty
        if assignment.product and assignment.product.price is not None:
            total_value += qty * to_decimal(assignment.product.price, Decimal('0'))

    product_rows = (
        DeviceAssignment.objects
        .filter(team=team, status__in=active_statuses)
        .values('product_name', 'sku', 'location__name', 'status')
        .annotate(total=Sum('quantity'))
        .order_by('product_name')
    )

    idea_counts = (
        Idea.objects
        .filter(team=team)
        .values('status')
        .annotate(total=Count('id'))
    )
    idea_count_map = {row['status']: row['total'] for row in idea_counts}
    idea_total = sum(idea_count_map.values()) if idea_count_map else 0
    idea_score = int(getattr(team, 'score_percent', 0) or 0)

    def score_color(score):
        score = max(0, min(100, int(score)))
        r1, g1, b1 = 239, 68, 68
        r2, g2, b2 = 34, 197, 94
        r = int(r1 + (r2 - r1) * score / 100)
        g = int(g1 + (g2 - g1) * score / 100)
        b = int(b1 + (b2 - b1) * score / 100)
        return f"#{r:02x}{g:02x}{b:02x}"

    def team_color_hex(value):
        if value:
            return value
        palette = ['#1a6f5b', '#2563eb', '#7c3aed', '#ef4444', '#f97316', '#10b981']
        return palette[team.id % len(palette)] if team.id else palette[0]

    context = {
        'active_page': 'teams',
        'team': team,
        'team_color': team_color_hex(team.color_hex),
        'students': students,
        'memberships': memberships,
        'ideas': ideas,
        'assignments': assignments,
        'product_rows': product_rows,
        'active_assignment_count': len(active_assignments),
        'total_qty': total_qty,
        'total_value': total_value,
        'idea_total': idea_total,
        'idea_score': int(idea_score),
        'idea_score_color': score_color(idea_score),
        'programs': team.program_enrollments.select_related('program').all(),
        'recent_activity': assignments[:8],
    }
    return render(request, 'warehouse/team_detail.html', context)


@login_required
def team_summary(request, pk):
    team = get_object_or_404(Team.objects.select_related('category'), pk=pk)
    memberships = team.memberships.filter(is_active=True).select_related('student', 'role')
    assignments = team.assignments.filter(
        status__in=[DeviceAssignment.Status.ACTIVE, DeviceAssignment.Status.PARTIAL]
    ).select_related('product').order_by('-assigned_at')
    idea_rows = list(team.ideas.values('status').annotate(total=Count('id')).order_by('status'))
    program_rows = list(team.program_enrollments.select_related('program').values(
        'program__name', 'program__slug', 'status'
    ))
    return JsonResponse({
        'ok': True,
        'team': {
            'id': team.id,
            'name': team.name,
            'tagline': team.tagline,
            'description': team.description,
            'industry': team.industry,
            'stage': team.development_stage,
            'category': team.category.name if team.category else '',
            'contact_email': team.contact_email,
            'website': team.website,
            'logo_url': team.logo.url if team.logo else '',
            'score': team.score_percent,
        },
        'members': [{
            'id': row.student_id,
            'name': row.student.full_name,
            'role': row.role.name if row.role else '',
            'is_primary': row.is_primary,
            'responsibilities': row.responsibilities,
        } for row in memberships],
        'devices': [{
            'name': row.product_name,
            'inventory_code': row.product.inventory_code if row.product else '',
            'quantity': _format_quantity(row.quantity),
            'status': row.get_status_display(),
        } for row in assignments],
        'idea_stages': [{
            'status': row['status'],
            'label': dict(Idea.Status.choices).get(row['status'], row['status']),
            'total': row['total'],
        } for row in idea_rows],
        'programs': program_rows,
    })


@login_required
@role_required([ROLE_ADMIN])
def team_create(request):
    if request.method == 'POST':
        form = TeamForm(request.POST, request.FILES)
        if form.is_valid():
            team = form.save()
            log_action(request.user, 'team.create', team, changes={'name': team.name})
            return redirect('/teams/?status=created')
    else:
        form = TeamForm()
    return render(request, 'warehouse/team_form.html', {'active_page': 'teams', 'form': form, 'mode': 'create'})


@login_required
@role_required([ROLE_ADMIN])
def team_edit(request, pk):
    team = get_object_or_404(Team, pk=pk)
    if request.method == 'POST':
        old_name = team.name
        form = TeamForm(request.POST, request.FILES, instance=team)
        if form.is_valid():
            team = form.save()
            if old_name != team.name:
                log_action(request.user, 'team.edit', team, changes={'name': {'from': old_name, 'to': team.name}})
            return redirect('/teams/?status=updated')
    else:
        form = TeamForm(instance=team)
    return render(request, 'warehouse/team_form.html', {'active_page': 'teams', 'form': form, 'mode': 'edit', 'team': team})


@login_required
@role_required([ROLE_ADMIN])
def team_delete(request, pk):
    team = get_object_or_404(Team, pk=pk)
    if request.method == 'POST':
        log_action(request.user, 'team.delete', team, changes={'name': team.name})
        team.delete()
        return redirect('/teams/?status=deleted')
    return render(request, 'warehouse/team_delete.html', {'active_page': 'teams', 'team': team})


@login_required
@require_POST
@role_required([ROLE_ADMIN, ROLE_OPERATOR])
def team_quick_create(request):
    name = (request.POST.get('name') or '').strip()
    description = (request.POST.get('description') or '').strip()
    if not name:
        return JsonResponse({'ok': False, 'error': 'Komanda adı boş ola bilməz'}, status=400)
    team, created = Team.objects.get_or_create(name=name, defaults={'description': description})
    if not created and description:
        team.description = description
        team.save(update_fields=['description'])
    log_action(request.user, 'team.quick_create', team, changes={'created': created})
    return JsonResponse({'ok': True, 'id': team.id, 'name': team.name, 'created': created})


@login_required
def students_list(request):
    if request.method == 'POST':
        if not _can_admin(request.user):
            return _forbidden()
        action = (request.POST.get('action') or '').strip()
        if action == 'add_role':
            name = (request.POST.get('role_name') or '').strip()
            if name:
                role, _ = StudentRole.objects.get_or_create(name=name)
                if request.headers.get('x-requested-with') == 'XMLHttpRequest':
                    return JsonResponse({'ok': True, 'id': role.id, 'name': role.name})
                return redirect('/students/?status=role_added')
            if request.headers.get('x-requested-with') == 'XMLHttpRequest':
                return JsonResponse({'ok': False, 'error': 'Rol adı boş ola bilməz.'}, status=400)
            return redirect('/students/?status=role_empty')
        if request.headers.get('x-requested-with') == 'XMLHttpRequest':
            return JsonResponse({'ok': False, 'error': 'Əməliyyat tanınmadı.'}, status=400)
        return redirect('/students/?status=role_error')

    students = Student.objects.select_related('team').prefetch_related(
        'skills__skill', 'roles', 'team_memberships__team', 'team_memberships__role'
    ).all()
    q = (request.GET.get('q') or '').strip()
    faculty = (request.GET.get('faculty') or '').strip()
    specialty = (request.GET.get('specialty') or '').strip()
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

    def initials(name):
        parts = [p for p in (name or '').split() if p]
        if not parts:
            return ''
        if len(parts) == 1:
            return parts[0][:2].upper()
        return (parts[0][0] + parts[-1][0]).upper()

    student_cards = []
    for student in students:
        skills = [sk.skill.name for sk in student.skills.all()]
        roles = [role.name for role in student.roles.all()]
        skills_preview = skills[:5]
        roles_preview = roles[:4]
        memberships = [row for row in student.team_memberships.all() if row.is_active]
        student_cards.append({
            'id': student.id,
            'full_name': student.full_name,
            'initials': initials(student.full_name),
            'photo_url': student.photo.url if student.photo else '',
            'faculty': student.faculty,
            'father_name': student.father_name,
            'student_card_number': student.student_card_number,
            'group_number': student.group_number,
            'specialty': student.specialty,
            'team_name': student.team.name if student.team else '',
            'team_id': student.team_id,
            'email': student.email,
            'phone': student.phone,
            'skills': skills_preview,
            'skills_extra': max(0, len(skills) - len(skills_preview)),
            'roles': roles_preview,
            'roles_extra': max(0, len(roles) - len(roles_preview)),
            'is_active': student.is_active,
            'memberships': [{
                'team_id': row.team_id,
                'team_name': row.team.name,
                'role': row.role.name if row.role else '',
                'is_primary': row.is_primary,
            } for row in memberships],
        })
    context = {
        'active_page': 'students',
        'students': students,
        'student_cards': student_cards,
        'status': request.GET.get('status'),
        'q': q,
        'faculty': faculty,
        'specialty': specialty,
        'faculties': Student.objects.exclude(faculty='').values_list('faculty', flat=True).distinct().order_by('faculty'),
        'specialties': Student.objects.exclude(specialty='').values_list('specialty', flat=True).distinct().order_by('specialty'),
    }
    return render(request, 'warehouse/students_list.html', context)


@login_required
@role_required([ROLE_ADMIN])
def student_create(request):
    if request.method == 'POST':
        form = StudentForm(request.POST, request.FILES)
        if form.is_valid():
            student = form.save()
            _sync_student_skills(student, form.cleaned_data)
            log_action(request.user, 'student.create', student, changes={'name': student.full_name})
            return redirect('/students/?status=created')
    else:
        form = StudentForm()
    return render(request, 'warehouse/student_form.html', {'active_page': 'students', 'form': form, 'mode': 'create'})


@login_required
@role_required([ROLE_ADMIN])
def student_edit(request, pk):
    student = get_object_or_404(Student, pk=pk)
    if request.method == 'POST':
        old_name = student.full_name
        old_account_status = student.account_status
        form = StudentForm(request.POST, request.FILES, instance=student, allow_account_status=True)
        if form.is_valid():
            student = form.save()
            _sync_student_skills(student, form.cleaned_data)
            if old_name != student.full_name:
                log_action(request.user, 'student.edit', student, changes={'name': {'from': old_name, 'to': student.full_name}})
            new_account_status = form.cleaned_data.get('account_status')
            # changed_data compares with the value the operator saw (hidden initial),
            # so a stale form cannot undo an approval made elsewhere meanwhile.
            if (
                new_account_status
                and 'account_status' in form.changed_data
                and new_account_status != old_account_status
            ):
                # Approval goes through the registration service (RR sync, notice, audit).
                registration_service.set_student_account_status(
                    student, status=new_account_status, actor=request.user, request=request,
                )
            return redirect('/students/?status=updated')
    else:
        existing_skills = ', '.join(student.skills.select_related('skill').values_list('skill__name', flat=True))
        form = StudentForm(instance=student, initial={'skills_text': existing_skills}, allow_account_status=True)
    return render(request, 'warehouse/student_form.html', {'active_page': 'students', 'form': form, 'mode': 'edit', 'student': student})


@login_required
@role_required([ROLE_ADMIN])
def student_delete(request, pk):
    student = get_object_or_404(Student, pk=pk)
    if request.method == 'POST':
        log_action(request.user, 'student.delete', student, changes={'name': student.full_name})
        student.delete()
        return redirect('/students/?status=deleted')
    return render(request, 'warehouse/student_delete.html', {'active_page': 'students', 'student': student})


def _student_access_level(user, student):
    if user.is_superuser:
        return 'full'
    if student.user_id == user.id:
        return 'full'
    viewer = getattr(user, 'student_profile', None)
    if not viewer:
        return None
    viewer_team_ids = set(viewer.team_memberships.filter(is_active=True).values_list('team_id', flat=True))
    target_team_ids = set(student.team_memberships.filter(is_active=True).values_list('team_id', flat=True))
    if viewer.team_id:
        viewer_team_ids.add(viewer.team_id)
    if student.team_id:
        target_team_ids.add(student.team_id)
    return 'limited' if viewer_team_ids & target_team_ids else None


@login_required
def student_detail(request, pk):
    student = get_object_or_404(
        Student.objects.prefetch_related(
            'skills__skill', 'roles', 'team_memberships__team', 'team_memberships__role',
            'program_applications__program',
        ),
        pk=pk,
    )
    access_level = _student_access_level(request.user, student)
    if not access_level:
        return _forbidden()
    return render(request, 'warehouse/student_detail.html', {
        'active_page': 'students',
        'student': student,
        'access_level': access_level,
        'memberships': student.team_memberships.select_related('team', 'role').all(),
        'account_flash': STUDENT_ACCOUNT_FLASH.get(request.GET.get('account') or ''),
        'can_review_account': _can_admin(request.user),
    })


STUDENT_ACCOUNT_FLASH = {
    'approved': ('success', 'Hesab təsdiqləndi. Tələbə portala tam giriş əldə etdi və bildiriş aldı.'),
    'rejected': ('success', 'Hesab rədd edildi. Tələbəyə bildiriş göndərildi.'),
    'nochange': ('info', 'Dəyişiklik edilmədi: hesab artıq bu statusdadır.'),
    'invalid': ('error', 'Əməliyyat yanlışdır.'),
}

ACCOUNT_DECISIONS = {
    'approve': Student.AccountStatus.APPROVED,
    'reject': Student.AccountStatus.REJECTED,
}


@login_required
@require_POST
@role_required([ROLE_ADMIN])
def student_account_status(request, pk):
    """Approve / reject a student's portal account from the student profile."""
    student = get_object_or_404(Student, pk=pk)
    new_status = ACCOUNT_DECISIONS.get((request.POST.get('decision') or '').strip())
    if not new_status:
        return redirect(f'/students/{student.pk}/?account=invalid')
    changed = registration_service.set_student_account_status(
        student,
        status=new_status,
        actor=request.user,
        note=(request.POST.get('review_note') or '').strip()[:500],
        request=request,
    )
    return redirect(f'/students/{student.pk}/?account={new_status if changed else "nochange"}')


def _student_pdf_response(*, student=None, students=None):
    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4, landscape
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.lib.units import mm
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
    except ImportError:
        return HttpResponse('reportlab is required for pdf export', status=500)
    font_name = 'Helvetica'
    for font_path in ['/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', '/usr/share/fonts/dejavu/DejaVuSans.ttf']:
        if Path(font_path).exists():
            try:
                pdfmetrics.registerFont(TTFont('StudentDejaVu', font_path))
                font_name = 'StudentDejaVu'
                break
            except Exception:
                pass
    buffer = BytesIO()
    is_all = students is not None
    doc = SimpleDocTemplate(
        buffer, pagesize=landscape(A4) if is_all else A4,
        leftMargin=12 * mm, rightMargin=12 * mm, topMargin=12 * mm, bottomMargin=12 * mm,
        title='Tələbə məlumatları', author='Inventory System',
    )
    styles = getSampleStyleSheet()
    for style in styles.byName.values():
        style.fontName = font_name
    story = [Paragraph('Tələbə məlumatları', styles['Title']), Spacer(1, 5 * mm)]
    if is_all:
        data = [['Ad, soyad', 'Ata adı', 'Qrup', 'Fakültə', 'İxtisas', 'E-poçt', 'Startuplar']]
        for row in students:
            teams = ', '.join(row.team_memberships.filter(is_active=True).values_list('team__name', flat=True))
            data.append([row.full_name, row.father_name, row.group_number, row.faculty, row.specialty, row.email, teams])
        table = Table(data, repeatRows=1, colWidths=[38*mm, 30*mm, 20*mm, 35*mm, 42*mm, 48*mm, 43*mm])
    else:
        teams = ', '.join(
            f'{m.team.name}{" — " + m.role.name if m.role else ""}'
            for m in student.team_memberships.select_related('team', 'role').all()
        )
        skills = ', '.join(f'{s.skill.name} ({s.get_level_display()})' for s in student.skills.select_related('skill'))
        roles = ', '.join(student.roles.values_list('name', flat=True))
        data = [
            ['Ad, soyad', student.full_name], ['Ata adı', student.father_name],
            ['Tələbə bileti', student.student_card_number], ['Qrup', student.group_number],
            ['Fakültə', student.faculty], ['İxtisas', student.specialty],
            ['E-poçt', student.email], ['Telefon', student.phone], ['Layihə rolları', roles],
            ['Startuplar', teams], ['Bacarıqlar', skills], ['Qeydlər', student.notes],
        ]
        table = Table(data, colWidths=[42*mm, 135*mm])
    table.setStyle(TableStyle([
        ('FONTNAME', (0, 0), (-1, -1), font_name), ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#e8f4ef')),
        ('GRID', (0, 0), (-1, -1), .35, colors.HexColor('#9aa8a2')), ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('FONTSIZE', (0, 0), (-1, -1), 8 if is_all else 10), ('PADDING', (0, 0), (-1, -1), 5),
    ]))
    story.append(table)
    doc.build(story)
    buffer.seek(0)
    filename = 'telebeler.pdf' if is_all else f'telebe-{student.id}.pdf'
    response = HttpResponse(buffer.getvalue(), content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    return response


@login_required
def student_export_pdf(request, pk):
    student = get_object_or_404(Student, pk=pk)
    if _student_access_level(request.user, student) != 'full':
        return _forbidden()
    return _student_pdf_response(student=student)


@login_required
def students_export_pdf(request):
    if not request.user.is_superuser:
        return _forbidden()
    students = Student.objects.prefetch_related('team_memberships__team').order_by('full_name')
    return _student_pdf_response(students=students)


def _sync_student_skills(student, cleaned_data):
    skills_text = cleaned_data.get('skills_text', '') or ''
    level = cleaned_data.get('skill_level') or StudentSkill.Level.INTERMEDIATE
    skills = [s.strip() for s in skills_text.split(',') if s.strip()]

    StudentSkill.objects.filter(student=student).exclude(skill__name__in=skills).delete()
    for name in skills:
        skill, _ = Skill.objects.get_or_create(name=name)
        StudentSkill.objects.update_or_create(
            student=student,
            skill=skill,
            defaults={'level': level},
        )


@login_required
def ideas_list(request):
    if request.method == 'POST':
        if not _can_admin(request.user):
            return _forbidden()

        action = (request.POST.get('action') or '').strip()
        if action in {'approve_request', 'reject_request'}:
            request_id = request.POST.get('team_request_id')
            review_note = (request.POST.get('review_note') or '').strip()
            team_request = TeamRequest.objects.filter(pk=request_id).first()
            if not team_request:
                return redirect('/ideas/?status=request_missing')
            try:
                if action == 'approve_request':
                    team_request, team = approve_team_request(
                        team_request=team_request,
                        reviewed_by=request.user,
                        review_note=review_note,
                    )
                    log_action(
                        request.user,
                        'team.request.approve',
                        team,
                        changes={
                            'team_request_id': team_request.id,
                            'team_name': team.name,
                            'requested_by': team_request.requested_by.username if team_request.requested_by else '',
                        },
                    )
                    if team_request.requested_by:
                        create_notification(
                            f'“{team.name}” komanda sorğunuz təsdiqləndi.',
                            recipient=team_request.requested_by,
                            title='Komanda sorğusu təsdiqləndi',
                            notification_type='team_request',
                            action_url=f'/portal/teams/{team.id}',
                        )
                    return redirect('/ideas/?status=request_approved')

                team_request = reject_team_request(
                    team_request=team_request,
                    reviewed_by=request.user,
                    review_note=review_note,
                )
                log_action(
                    request.user,
                    'team.request.reject',
                    team_request,
                    changes={
                        'team_request_id': team_request.id,
                        'team_name': team_request.name,
                        'requested_by': team_request.requested_by.username if team_request.requested_by else '',
                        'review_note': team_request.review_note,
                    },
                )
                if team_request.requested_by:
                    create_notification(
                        f'“{team_request.name}” komanda sorğunuz rədd edildi. {team_request.review_note}'.strip(),
                        recipient=team_request.requested_by,
                        title='Komanda sorğusu rədd edildi',
                        notification_type='team_request',
                        action_url='/portal/teams',
                    )
                return redirect('/ideas/?status=request_rejected')
            except TeamRequestError:
                return redirect('/ideas/?status=request_error')

        if action == 'update_product_request_status':
            request_id = request.POST.get('product_request_id')
            status_value = (request.POST.get('product_request_status') or '').strip()
            review_note = (request.POST.get('product_request_review_note') or '').strip()
            product_request = ProductRequest.objects.filter(pk=request_id).first()
            if not product_request:
                return redirect('/ideas/?status=product_request_missing')

            valid_statuses = {choice for choice, _ in ProductRequest.Status.choices}
            if status_value not in valid_statuses:
                return redirect('/ideas/?status=product_request_status_invalid')

            now = timezone.now()
            if status_value == ProductRequest.Status.PENDING:
                product_request.status = ProductRequest.Status.PENDING
                product_request.reviewed_by = None
                product_request.reviewed_at = None
                product_request.review_note = ''
                product_request.save(update_fields=['status', 'reviewed_by', 'reviewed_at', 'review_note'])
            else:
                product_request.status = status_value
                product_request.reviewed_by = request.user
                product_request.reviewed_at = now
                product_request.review_note = review_note
                product_request.save(update_fields=['status', 'reviewed_by', 'reviewed_at', 'review_note'])

            log_action(
                request.user,
                'product.request.status_update',
                product_request,
                changes={
                    'product_request_id': product_request.id,
                    'status': product_request.status,
                    'review_note': product_request.review_note,
                },
            )
            if product_request.requested_by:
                create_notification(
                    f'Məhsul sorğusu #{product_request.id}: {product_request.get_status_display()}. {product_request.review_note}'.strip(),
                    recipient=product_request.requested_by,
                    title='Məhsul sorğusu yeniləndi',
                    notification_type='product_request',
                    action_url='/portal/resources',
                )
            return redirect('/ideas/?status=product_request_updated')

        if action == 'delete_product_request':
            request_id = request.POST.get('product_request_id')
            deleted_count, _ = ProductRequest.objects.filter(pk=request_id).delete()
            if not deleted_count:
                return redirect('/ideas/?status=product_request_missing')
            return redirect('/ideas/?status=product_request_deleted')

        if action == 'bulk_product_requests':
            request_ids = _parse_int_ids(request.POST.getlist('product_request_ids'))
            if not request_ids:
                return redirect('/ideas/?status=product_request_bulk_empty')

            bulk_action = (request.POST.get('bulk_product_action') or '').strip()
            queryset = ProductRequest.objects.filter(id__in=request_ids)
            if bulk_action == 'delete':
                deleted_count, _ = queryset.delete()
                if deleted_count:
                    log_action(
                        request.user,
                        'product.request.bulk_delete',
                        changes={'request_ids': request_ids, 'deleted_count': deleted_count},
                    )
                return redirect('/ideas/?status=product_request_bulk_deleted')

            if bulk_action == 'status':
                status_value = (request.POST.get('bulk_product_status') or '').strip()
                review_note = (request.POST.get('bulk_product_review_note') or '').strip()
                valid_statuses = {choice for choice, _ in ProductRequest.Status.choices}
                if status_value not in valid_statuses:
                    return redirect('/ideas/?status=product_request_status_invalid')

                if status_value == ProductRequest.Status.PENDING:
                    updated_count = queryset.update(
                        status=ProductRequest.Status.PENDING,
                        reviewed_by=None,
                        reviewed_at=None,
                        review_note='',
                    )
                else:
                    updated_count = queryset.update(
                        status=status_value,
                        reviewed_by=request.user,
                        reviewed_at=timezone.now(),
                        review_note=review_note,
                    )
                log_action(
                    request.user,
                    'product.request.bulk_status_update',
                    changes={
                        'request_ids': request_ids,
                        'updated_count': updated_count,
                        'status': status_value,
                    },
                )
                return redirect('/ideas/?status=product_request_bulk_updated')

            return redirect('/ideas/?status=request_error')

        if action == 'delete_team_request':
            request_id = request.POST.get('team_request_id')
            deleted_count, _ = TeamRequest.objects.filter(pk=request_id).delete()
            if not deleted_count:
                return redirect('/ideas/?status=request_missing')
            return redirect('/ideas/?status=team_request_deleted')

        if action == 'bulk_team_requests':
            request_ids = _parse_int_ids(request.POST.getlist('team_request_ids'))
            if not request_ids:
                return redirect('/ideas/?status=team_request_bulk_empty')

            bulk_action = (request.POST.get('bulk_team_action') or '').strip()
            if bulk_action != 'delete':
                return redirect('/ideas/?status=request_error')

            deleted_count, _ = TeamRequest.objects.filter(id__in=request_ids).delete()
            if deleted_count:
                log_action(
                    request.user,
                    'team.request.bulk_delete',
                    changes={'request_ids': request_ids, 'deleted_count': deleted_count},
                )
            return redirect('/ideas/?status=team_request_bulk_deleted')

        if action == 'update_registration_request_status':
            request_id = request.POST.get('registration_request_id')
            status_value = (request.POST.get('registration_request_status') or '').strip()
            review_note = (request.POST.get('registration_request_review_note') or '').strip()
            registration_request = RegistrationRequest.objects.filter(pk=request_id).first()
            if not registration_request:
                return redirect('/ideas/?status=registration_request_missing')

            valid_statuses = {choice for choice, _ in RegistrationRequest.Status.choices}
            if status_value not in valid_statuses:
                return redirect('/ideas/?status=registration_request_status_invalid')

            registration_service.review_registration(
                registration_request,
                status=status_value,
                actor=request.user,
                note=review_note,
                request=request,
            )
            return redirect('/ideas/?status=registration_request_updated')

        if action == 'delete_registration_request':
            request_id = request.POST.get('registration_request_id')
            deleted_count, _ = RegistrationRequest.objects.filter(pk=request_id).delete()
            if not deleted_count:
                return redirect('/ideas/?status=registration_request_missing')
            return redirect('/ideas/?status=registration_request_deleted')

        if action == 'bulk_registration_requests':
            request_ids = _parse_int_ids(request.POST.getlist('registration_request_ids'))
            if not request_ids:
                return redirect('/ideas/?status=registration_request_bulk_empty')

            bulk_action = (request.POST.get('bulk_registration_action') or '').strip()
            queryset = RegistrationRequest.objects.filter(id__in=request_ids)
            if bulk_action == 'delete':
                deleted_count, _ = queryset.delete()
                if deleted_count:
                    log_action(
                        request.user,
                        'registration.request.bulk_delete',
                        changes={'request_ids': request_ids, 'deleted_count': deleted_count},
                    )
                return redirect('/ideas/?status=registration_request_bulk_deleted')

            if bulk_action == 'status':
                status_value = (request.POST.get('bulk_registration_status') or '').strip()
                review_note = (request.POST.get('bulk_registration_review_note') or '').strip()
                valid_statuses = {choice for choice, _ in RegistrationRequest.Status.choices}
                if status_value not in valid_statuses:
                    return redirect('/ideas/?status=registration_request_status_invalid')

                # One service call per row: each request gets its row lock, its
                # student's account status, its own notification/email and audit.
                updated_count = 0
                for registration in queryset.order_by('id'):
                    if registration_service.review_registration(
                        registration,
                        status=status_value,
                        actor=request.user,
                        note=review_note,
                        request=request,
                    ):
                        updated_count += 1
                log_action(
                    request.user,
                    'registration.request.bulk_status_update',
                    changes={
                        'request_ids': request_ids,
                        'updated_count': updated_count,
                        'status': status_value,
                    },
                )
                return redirect('/ideas/?status=registration_request_bulk_updated')

            return redirect('/ideas/?status=request_error')

        return redirect('/ideas/?status=request_error')

    q = (request.GET.get('q') or '').strip()
    tag = (request.GET.get('tag') or '').strip()
    stage = (request.GET.get('stage') or '').strip()
    ideas = Idea.objects.select_related('team', 'owner').all()
    if q:
        ideas = ideas.filter(
            Q(title__icontains=q) |
            Q(description__icontains=q) |
            Q(tags__icontains=q)
        )
    if tag:
        ideas = ideas.filter(tags__icontains=tag)
    if stage in dict(Idea.Status.choices):
        ideas = ideas.filter(status=stage)

    tag_set = set()
    for raw in Idea.objects.exclude(tags='').values_list('tags', flat=True):
        for item in (raw or '').split(','):
            t = item.strip()
            if t:
                tag_set.add(t)
    tags = sorted(tag_set, key=lambda x: x.lower())

    idea_cards = []
    for idea in ideas:
        idea_tags = [t.strip() for t in (idea.tags or '').split(',') if t.strip()]
        idea_cards.append({
            'id': idea.id,
            'title': idea.title,
            'description': idea.description,
            'problem': idea.problem,
            'team_name': idea.team.name if idea.team else '-',
            'owner_name': idea.owner.full_name if idea.owner else '',
            'status': idea.status,
            'status_display': idea.get_status_display(),
            'score': idea.score,
            'priority': idea.priority,
            'tags': idea_tags,
        })

    team_requests = []
    product_requests = []
    registration_requests = []
    if _can_admin(request.user):
        team_requests = list(
            TeamRequest.objects
            .select_related('requested_by', 'reviewed_by', 'approved_team')
            .order_by('-created_at')[:40]
        )
        product_requests = list(
            ProductRequest.objects
            .select_related('requested_by', 'reviewed_by')
            .prefetch_related('items')
            .order_by('-created_at')[:40]
        )
        registration_requests = list(
            RegistrationRequest.objects
            .select_related('created_user', 'student', 'reviewed_by')
            .order_by('-created_at')[:80]
        )

    context = {
        'active_page': 'ideas',
        'ideas': idea_cards,
        'status': request.GET.get('status'),
        'q': q,
        'tag': tag,
        'stage': stage,
        'stages': Idea.Status.choices,
        'tags': tags,
        'team_requests': team_requests,
        'product_requests': product_requests,
        'registration_requests': registration_requests,
        'pending_team_request_count': sum(1 for row in team_requests if row.status == TeamRequest.Status.PENDING),
        'pending_product_request_count': sum(1 for row in product_requests if row.status == ProductRequest.Status.PENDING),
        'pending_registration_request_count': sum(
            1 for row in registration_requests if row.status == RegistrationRequest.Status.PENDING
        ),
    }
    return render(request, 'warehouse/ideas_list.html', context)


@login_required
@role_required([ROLE_ADMIN])
def idea_create(request):
    if request.method == 'POST':
        form = IdeaForm(request.POST)
        if form.is_valid():
            idea = form.save()
            IdeaStageHistory.objects.create(idea=idea, to_status=idea.status, changed_by=request.user)
            log_action(request.user, 'idea.create', idea, changes={'title': idea.title})
            return redirect('/ideas/?status=created')
    else:
        form = IdeaForm()
    return render(request, 'warehouse/idea_form.html', {'active_page': 'ideas', 'form': form, 'mode': 'create'})


@login_required
@role_required([ROLE_ADMIN])
def idea_edit(request, pk):
    idea = get_object_or_404(Idea, pk=pk)
    if request.method == 'POST':
        old_title = idea.title
        old_status = idea.status
        form = IdeaForm(request.POST, instance=idea)
        if form.is_valid():
            idea = form.save()
            if old_status != idea.status:
                IdeaStageHistory.objects.create(
                    idea=idea, from_status=old_status, to_status=idea.status, changed_by=request.user
                )
            if old_title != idea.title:
                log_action(request.user, 'idea.edit', idea, changes={'title': {'from': old_title, 'to': idea.title}})
            return redirect('/ideas/?status=updated')
    else:
        form = IdeaForm(instance=idea)
    return render(request, 'warehouse/idea_form.html', {'active_page': 'ideas', 'form': form, 'mode': 'edit', 'idea': idea})


@login_required
@role_required([ROLE_ADMIN])
def idea_delete(request, pk):
    idea = get_object_or_404(Idea, pk=pk)
    if request.method == 'POST':
        log_action(request.user, 'idea.delete', idea, changes={'title': idea.title})
        idea.delete()
        return redirect('/ideas/?status=deleted')
    return render(request, 'warehouse/idea_delete.html', {'active_page': 'ideas', 'idea': idea})


@login_required
def idea_detail(request, pk):
    idea = get_object_or_404(
        Idea.objects.select_related('team', 'owner').prefetch_related('stage_history__changed_by'), pk=pk
    )
    return render(request, 'warehouse/idea_detail.html', {
        'active_page': 'ideas', 'idea': idea, 'stages': Idea.Status.choices,
    })


@login_required
@require_POST
@role_required([ROLE_ADMIN])
def idea_stage_update(request, pk):
    idea = get_object_or_404(Idea, pk=pk)
    next_status = (request.POST.get('status') or '').strip()
    if next_status not in dict(Idea.Status.choices):
        return JsonResponse({'ok': False, 'error': 'Mərhələ yanlışdır'}, status=400)
    old_status = idea.status
    if old_status != next_status:
        idea.status = next_status
        idea.save(update_fields=['status'])
        IdeaStageHistory.objects.create(
            idea=idea, from_status=old_status, to_status=next_status, changed_by=request.user
        )
        log_action(request.user, 'idea.stage_update', idea, changes={'from': old_status, 'to': next_status})
    return JsonResponse({'ok': True, 'status': idea.status, 'label': idea.get_status_display()})


@login_required
@role_required([ROLE_ADMIN])
def settings_page(request):
    consistency_report = None
    consistency_count = None
    consistency_status = request.GET.get('consistency')
    permission_status = request.GET.get('permissions')

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'consistency_check':
            mismatches = check_inventory_consistency()
            consistency_count = len(mismatches)
            consistency_report = mismatches[:200]
            consistency_status = 'ok' if not mismatches else 'mismatch'
            log_action(
                request.user,
                'inventory.consistency.check',
                changes={
                    'mismatch_count': consistency_count,
                    'sample': consistency_report[:20],
                },
                request=request,
            )
        elif action == 'save_role_permissions':
            payload = {}
            changed = {}
            old_permissions = role_permission_table()
            definitions = manageable_permission_definitions()
            for role_name in MANAGEABLE_ROLES:
                for definition in definitions:
                    key = definition['key']
                    field_name = permission_field_name(role_name, key)
                    checked = request.POST.get(field_name) == '1'
                    payload[field_name] = checked
                    old_value = bool(old_permissions.get(role_name, {}).get(key, False))
                    if old_value != checked:
                        changed.setdefault(role_name, {})[key] = {
                            'from': old_value,
                            'to': checked,
                        }
            save_permission_table(payload=payload, updated_by=request.user)
            log_action(
                request.user,
                'permissions.role_table.update',
                changes={
                    'roles': list(MANAGEABLE_ROLES),
                    'changed': changed,
                },
                request=request,
            )
            return redirect('/settings/?permissions=saved')

    db_engine = settings.DATABASES['default']['ENGINE']
    db_name = settings.DATABASES['default'].get('NAME')
    definitions = manageable_permission_definitions()
    permission_table = role_permission_table()
    web_permission_rows = []
    for definition in definitions:
        row = {
            'key': definition['key'],
            'label': definition['label'],
            'cells': [],
        }
        for role_name in MANAGEABLE_ROLES:
            row['cells'].append({
                'role': role_name,
                'field_name': permission_field_name(role_name, definition['key']),
                'checked': bool(permission_table.get(role_name, {}).get(definition['key'], False)),
                'role_code': ROLE_CODE_MAP.get(role_name, ''),
            })
        web_permission_rows.append(row)

    context = {
        'active_page': 'settings',
        'db_engine': db_engine,
        'db_name': db_name,
        'timezone': settings.TIME_ZONE,
        'archives': MovementArchive.objects.all(),
        'archive_status': request.GET.get('archive'),
        'consistency_report': consistency_report,
        'consistency_count': consistency_count,
        'consistency_status': consistency_status,
        'permission_status': permission_status,
        'manageable_roles': MANAGEABLE_ROLES,
        'web_permission_rows': web_permission_rows,
        'role_code_map': ROLE_CODE_MAP,
        'api_rate_limit_per_minute': getattr(settings, 'API_RATE_LIMIT_PER_MINUTE', 120),
        'api_audit_log_enabled': bool(getattr(settings, 'API_AUDIT_LOG_ENABLED', True)),
        'api_recent_logs': [],
    }
    try:
        context['api_recent_logs'] = list(ApiRequestLog.objects.select_related('user').order_by('-created_at')[:10])
    except Exception:
        context['api_recent_logs'] = []
    return render(request, 'warehouse/settings.html', context)


@login_required
@role_required([ROLE_ADMIN])
def users_list(request):
    status = request.GET.get('status')
    q = (request.GET.get('q') or '').strip()
    role_filter = (request.GET.get('role') or '').strip()

    if request.method == 'POST':
        action = (request.POST.get('action') or '').strip()
        if action == 'update_user_role':
            raw_user_id = request.POST.get('user_id')
            target_role = (request.POST.get('role') or '').strip()
            try:
                user_id = int(raw_user_id)
            except (TypeError, ValueError):
                return redirect('/users/?status=invalid_user')

            if target_role not in {ROLE_ADMIN, ROLE_OPERATOR, ROLE_STUDENT, ROLE_VIEWER}:
                return redirect('/users/?status=invalid_role')

            target_user = User.objects.filter(pk=user_id).first()
            if not target_user:
                return redirect('/users/?status=not_found')

            # Superuser daima admin xəttində qalmalıdır.
            if target_user.is_superuser and target_role != ROLE_ADMIN:
                return redirect('/users/?status=superuser_locked')

            with transaction.atomic():
                group, _ = Group.objects.get_or_create(name=target_role)
                target_user.groups.clear()
                target_user.groups.add(group)

                desired_staff = bool(target_role == ROLE_ADMIN or target_user.is_superuser)
                if target_user.is_staff != desired_staff:
                    target_user.is_staff = desired_staff
                    target_user.save(update_fields=['is_staff'])

            log_action(
                request.user,
                'user.role.update',
                target_user,
                changes={
                    'role': target_role,
                    'is_staff': desired_staff,
                },
                request=request,
            )
            return redirect('/users/?status=updated')

    users_qs = User.objects.prefetch_related('groups').order_by('username')
    if q:
        users_qs = users_qs.filter(
            Q(username__icontains=q)
            | Q(email__icontains=q)
            | Q(first_name__icontains=q)
            | Q(last_name__icontains=q)
        )
    if role_filter in {ROLE_ADMIN, ROLE_OPERATOR, ROLE_STUDENT, ROLE_VIEWER}:
        users_qs = users_qs.filter(groups__name=role_filter).distinct()

    users = list(users_qs)
    rows = []
    for user in users:
        group_names = set(user.groups.values_list('name', flat=True))
        if ROLE_ADMIN in group_names:
            role = ROLE_ADMIN
        elif ROLE_OPERATOR in group_names:
            role = ROLE_OPERATOR
        elif ROLE_STUDENT in group_names:
            role = ROLE_STUDENT
        elif ROLE_VIEWER in group_names:
            role = ROLE_VIEWER
        else:
            role = ROLE_STUDENT

        rows.append(
            {
                'id': user.id,
                'username': user.username,
                'email': user.email,
                'first_name': user.first_name,
                'last_name': user.last_name,
                'is_active': user.is_active,
                'is_staff': user.is_staff,
                'is_superuser': user.is_superuser,
                'role': role,
                'group_names': sorted(group_names),
            }
        )

    context = {
        'active_page': 'users',
        'status': status,
        'q': q,
        'role_filter': role_filter,
        'users': rows,
        'role_choices': [ROLE_ADMIN, ROLE_OPERATOR, ROLE_STUDENT, ROLE_VIEWER],
    }
    return render(request, 'warehouse/users_list.html', context)


def _build_news_item_form(*, request, instance=None):
    if request.method == 'POST':
        return NewsItemForm(request.POST, request.FILES, instance=instance)
    return NewsItemForm(instance=instance)


def _save_news_item_from_form(*, form, request_user, content_type):
    news_item = form.save(commit=False)
    news_item.content_type = content_type
    if content_type != NewsItem.ContentType.EVENT:
        news_item.event_date = None
        news_item.event_location = ''
        news_item.event_status = ''
    raw_category_name = (form.cleaned_data.get('category_name') or '').strip()
    if raw_category_name:
        category, _ = NewsCategory.objects.get_or_create(name=raw_category_name)
        news_item.category = category
    if not news_item.pk:
        news_item.created_by = request_user
    news_item.updated_by = request_user
    news_item.save()
    return news_item


@login_required
@superuser_required_403
def news_items_list(request):
    return redirect('/content-admin/?tab=news')
    
    q = (request.GET.get('q') or '').strip()
    qs = NewsItem.objects.select_related('category', 'created_by', 'updated_by').filter(
        content_type=NewsItem.ContentType.NEWS
    )
    if q:
        qs = qs.filter(
            Q(title__icontains=q)
            | Q(summary__icontains=q)
            | Q(content__icontains=q)
            | Q(category__name__icontains=q)
        )
    items = qs.order_by('-priority', '-created_at')[:200]
    context = {
        'active_page': 'news_admin',
        'page_title': 'Xəbərlər',
        'items': items,
        'q': q,
        'create_url': '/news-admin/new/',
        'edit_url_prefix': '/news-admin/',
        'delete_url_prefix': '/news-admin/',
    }
    return render(request, 'warehouse/news_items_list.html', context)


@login_required
@superuser_required_403
def news_item_create(request):
    form = _build_news_item_form(request=request)
    if request.method == 'POST' and form.is_valid():
        item = _save_news_item_from_form(form=form, request_user=request.user, content_type=NewsItem.ContentType.NEWS)
        log_action(
            request.user,
            'news_item.create',
            item,
            changes={'content_type': item.content_type, 'title': item.title},
            request=request,
        )
        return redirect('/news-admin/?status=created')
    return render(
        request,
        'warehouse/news_item_form.html',
        {
            'active_page': 'news_admin',
            'form': form,
            'page_title': 'Xəbər əlavə et',
            'mode': 'create',
            'back_url': '/news-admin/',
            'item_type': 'news',
        },
    )


@login_required
@superuser_required_403
def news_item_edit(request, pk):
    item = get_object_or_404(NewsItem, pk=pk, content_type=NewsItem.ContentType.NEWS)
    form = _build_news_item_form(request=request, instance=item)
    if request.method == 'POST' and form.is_valid():
        old_title = item.title
        item = _save_news_item_from_form(form=form, request_user=request.user, content_type=NewsItem.ContentType.NEWS)
        log_action(
            request.user,
            'news_item.edit',
            item,
            changes={'title': {'from': old_title, 'to': item.title}},
            request=request,
        )
        return redirect('/news-admin/?status=updated')
    return render(
        request,
        'warehouse/news_item_form.html',
        {
            'active_page': 'news_admin',
            'form': form,
            'page_title': 'Xəbəri redaktə et',
            'mode': 'edit',
            'item': item,
            'back_url': '/news-admin/',
            'item_type': 'news',
        },
    )


@login_required
@superuser_required_403
def news_item_delete(request, pk):
    item = get_object_or_404(NewsItem, pk=pk, content_type=NewsItem.ContentType.NEWS)
    if request.method == 'POST':
        title = item.title
        log_action(
            request.user,
            'news_item.delete',
            item,
            changes={'title': title},
            request=request,
        )
        item.delete()
        return redirect('/news-admin/?status=deleted')
    return render(
        request,
        'warehouse/news_item_delete.html',
        {
            'active_page': 'news_admin',
            'page_title': 'Xəbəri sil',
            'item': item,
            'back_url': '/news-admin/',
        },
    )


@login_required
@superuser_required_403
def events_items_list(request):
    return redirect('/content-admin/?tab=events')
    
    q = (request.GET.get('q') or '').strip()
    qs = NewsItem.objects.select_related('category', 'created_by', 'updated_by').filter(
        content_type=NewsItem.ContentType.EVENT
    )
    if q:
        qs = qs.filter(
            Q(title__icontains=q)
            | Q(summary__icontains=q)
            | Q(content__icontains=q)
            | Q(category__name__icontains=q)
            | Q(event_location__icontains=q)
            | Q(event_status__icontains=q)
        )
    items = qs.order_by('-priority', '-created_at')[:200]
    context = {
        'active_page': 'events_admin',
        'page_title': 'Tədbirlər',
        'items': items,
        'q': q,
        'create_url': '/events-admin/new/',
        'edit_url_prefix': '/events-admin/',
        'delete_url_prefix': '/events-admin/',
    }
    return render(request, 'warehouse/news_items_list.html', context)


@login_required
@superuser_required_403
def events_item_create(request):
    form = _build_news_item_form(request=request)
    if request.method == 'POST' and form.is_valid():
        item = _save_news_item_from_form(form=form, request_user=request.user, content_type=NewsItem.ContentType.EVENT)
        log_action(
            request.user,
            'event_item.create',
            item,
            changes={'content_type': item.content_type, 'title': item.title},
            request=request,
        )
        return redirect('/events-admin/?status=created')
    return render(
        request,
        'warehouse/news_item_form.html',
        {
            'active_page': 'events_admin',
            'form': form,
            'page_title': 'Tədbir əlavə et',
            'mode': 'create',
            'back_url': '/events-admin/',
            'item_type': 'event',
        },
    )


@login_required
@superuser_required_403
def events_item_edit(request, pk):
    item = get_object_or_404(NewsItem, pk=pk, content_type=NewsItem.ContentType.EVENT)
    form = _build_news_item_form(request=request, instance=item)
    if request.method == 'POST' and form.is_valid():
        old_title = item.title
        item = _save_news_item_from_form(form=form, request_user=request.user, content_type=NewsItem.ContentType.EVENT)
        log_action(
            request.user,
            'event_item.edit',
            item,
            changes={'title': {'from': old_title, 'to': item.title}},
            request=request,
        )
        return redirect('/events-admin/?status=updated')
    return render(
        request,
        'warehouse/news_item_form.html',
        {
            'active_page': 'events_admin',
            'form': form,
            'page_title': 'Tədbiri redaktə et',
            'mode': 'edit',
            'item': item,
            'back_url': '/events-admin/',
            'item_type': 'event',
        },
    )


@login_required
@superuser_required_403
def events_item_delete(request, pk):
    item = get_object_or_404(NewsItem, pk=pk, content_type=NewsItem.ContentType.EVENT)
    if request.method == 'POST':
        title = item.title
        log_action(
            request.user,
            'event_item.delete',
            item,
            changes={'title': title},
            request=request,
        )
        item.delete()
        return redirect('/events-admin/?status=deleted')
    return render(
        request,
        'warehouse/news_item_delete.html',
        {
            'active_page': 'events_admin',
            'page_title': 'Tədbiri sil',
            'item': item,
            'back_url': '/events-admin/',
        },
    )


@login_required
@superuser_required_403
def content_admin(request):
    tab = (request.GET.get('tab') or 'news').strip()
    if tab not in {'news', 'events', 'announcements', 'categories', 'spotlight'}:
        tab = 'news'
    q = (request.GET.get('q') or '').strip()
    items = NewsItem.objects.select_related('category', 'updated_by')
    if tab == 'news':
        items = items.filter(content_type=NewsItem.ContentType.NEWS)
    elif tab == 'events':
        items = items.filter(content_type=NewsItem.ContentType.EVENT)
    elif tab == 'announcements':
        items = items.filter(content_type=NewsItem.ContentType.ANNOUNCEMENT)
    if q:
        items = items.filter(Q(title__icontains=q) | Q(summary__icontains=q) | Q(category__name__icontains=q))
    return render(request, 'warehouse/content_admin.html', {
        'active_page': 'content_admin',
        'tab': tab,
        'q': q,
        'items': items.order_by('-priority', '-created_at')[:200],
        'categories': NewsCategory.objects.annotate(item_count=Count('news_items')).order_by('name'),
        'spotlights': HomeSpotlight.objects.order_by('-updated_at')[:20],
        'media_assets': MediaAsset.objects.filter(is_active=True).order_by('-created_at')[:24],
        'stats': {
            'published': NewsItem.objects.filter(is_published=True).count(),
            'draft': NewsItem.objects.filter(is_published=False).count(),
            'upcoming_events': NewsItem.objects.filter(
                content_type=NewsItem.ContentType.EVENT, event_date__gte=timezone.now()
            ).count(),
            'media': MediaAsset.objects.filter(is_active=True).count(),
        },
    })


@login_required
@require_POST
@role_required([ROLE_ADMIN, ROLE_OPERATOR])
def product_category_create(request):
    name = (request.POST.get('name') or '').strip()
    parent_id = request.POST.get('parent') or None
    if not name:
        return JsonResponse({'ok': False, 'error': 'Kateqoriya adı boş ola bilməz'}, status=400)
    parent = Category.objects.filter(pk=parent_id).first() if parent_id else None
    category, created = Category.objects.get_or_create(name=name, defaults={'parent': parent})
    if not created:
        return JsonResponse({'ok': False, 'error': 'Bu kateqoriya artıq mövcuddur'}, status=409)
    log_action(request.user, 'category.create', category, changes={'parent': parent.name if parent else ''})
    return JsonResponse({'ok': True, 'id': category.id, 'name': category.name})


@login_required
@require_POST
@role_required([ROLE_ADMIN, ROLE_OPERATOR])
def product_category_update(request, pk):
    category = get_object_or_404(Category, pk=pk)
    action = (request.POST.get('action') or 'update').strip()
    if action == 'delete':
        if category.products.exists() or category.children.exists():
            return JsonResponse({
                'ok': False,
                'error': 'Kateqoriyada məhsul və ya alt kateqoriya var. Əvvəlcə onları köçürün.',
            }, status=409)
        name = category.name
        category.delete()
        log_action(request.user, 'category.delete', changes={'name': name})
        return JsonResponse({'ok': True, 'deleted': pk})
    name = (request.POST.get('name') or '').strip()
    parent_id = request.POST.get('parent') or None
    parent = Category.objects.filter(pk=parent_id).exclude(pk=pk).first() if parent_id else None
    if not name:
        return JsonResponse({'ok': False, 'error': 'Kateqoriya adı boş ola bilməz'}, status=400)
    if Category.objects.exclude(pk=pk).filter(name__iexact=name).exists():
        return JsonResponse({'ok': False, 'error': 'Bu ad artıq istifadə olunur'}, status=409)
    if parent and parent.parent_id == category.id:
        return JsonResponse({'ok': False, 'error': 'Dairəvi kateqoriya əlaqəsi yaradıla bilməz'}, status=400)
    category.name = name
    category.parent = parent
    category.save(update_fields=['name', 'parent'])
    log_action(request.user, 'category.update', category)
    return JsonResponse({'ok': True, 'id': category.id, 'name': category.name})


@login_required
def product_detail_by_code(request, code):
    match = re.fullmatch(r'i-(\d+)', (code or '').lower())
    if not match:
        return HttpResponse('Məhsul kodu yanlışdır', status=404)
    product = get_object_or_404(Product, inventory_number=int(match.group(1)))
    return product_detail(request, product.pk)


@login_required
def product_detail(request, pk):
    product = get_object_or_404(Product, pk=pk)
    balances = InventoryBalance.objects.filter(product=product).select_related('location')
    movements = StockMovement.objects.filter(product=product).select_related('location', 'created_by')[:30]
    active_assignments = (
        DeviceAssignment.objects
        .filter(product=product)
        .filter(_active_assignment_filter())
        .select_related('team')
    )
    locations = list(Location.objects.order_by('name').values_list('name', flat=True))
    if 'Əsas Anbar' not in locations:
        locations = ['Əsas Anbar'] + locations
    error = None
    status = request.GET.get('status')

    if request.method == 'POST':
        if not _can_operate(request.user):
            return _forbidden()
        quick_action = (request.POST.get('quick_action') or '').strip().upper() or 'ADD'
        quantity = to_decimal(request.POST.get('quantity'))
        location_name = (request.POST.get('location') or 'Əsas Anbar').strip()
        note = (request.POST.get('note') or '').strip()
        if quantity <= 0:
            error = 'Miqdar 0-dan böyük olmalıdır.'
        else:
            unit_error = _validate_quantity_by_unit(
                product,
                quantity,
                allow_zero=(quick_action == 'SET')
            )
            if unit_error:
                error = unit_error
        if not error:
            location = get_or_create_location(location_name)
            location_balance = (
                InventoryBalance.objects
                .filter(product=product, location=location)
                .aggregate(total=Coalesce(Sum('quantity'), Decimal('0')))['total'] or Decimal('0')
            )

            if quick_action == 'SET':
                if not can_set_balance(request.user):
                    error = 'Stok təyin etmə yalnız admin üçün icazəlidir.'
                else:
                    try:
                        set_balance(
                            product=product,
                            location=location,
                            new_quantity=quantity,
                            user=request.user,
                            note=note or 'Sürətli əməliyyat: stoku təyin et',
                            allow_negative=can_force_negative_stock(request.user),
                        )
                    except ValidationError as exc:
                        error = str(exc)
                    movement_type = StockMovement.MovementType.ADJUST
            elif quick_action == 'REDUCE':
                if quantity > location_balance:
                    error = f"Bu anbarda yalnız {_format_quantity(location_balance)} var."
                else:
                    try:
                        apply_movement(
                            product=product,
                            location=location,
                            delta=-abs(quantity),
                            movement_type=StockMovement.MovementType.OUT,
                            user=request.user,
                            note=note or 'Sürətli əməliyyat: stok azalt',
                            allow_negative=can_force_negative_stock(request.user),
                        )
                    except ValidationError as exc:
                        error = str(exc)
                    movement_type = StockMovement.MovementType.OUT
            elif quick_action == 'DEFECT':
                if quantity > location_balance:
                    error = f"Bu anbarda yalnız {_format_quantity(location_balance)} var."
                else:
                    defect_note = f"Defekt kimi qeyd edildi. {note}".strip()
                    try:
                        apply_movement(
                            product=product,
                            location=location,
                            delta=-abs(quantity),
                            movement_type=StockMovement.MovementType.DEFECT,
                            user=request.user,
                            note=defect_note,
                            allow_negative=can_force_negative_stock(request.user),
                        )
                    except ValidationError as exc:
                        error = str(exc)
                    movement_type = StockMovement.MovementType.DEFECT
            elif quick_action == 'DEFECT_RESTORE':
                current_defect = (
                    StockMovement.objects
                    .filter(product=product)
                    .filter(_defect_note_filter())
                    .aggregate(total=Coalesce(Sum('quantity'), Decimal('0')))['total'] or Decimal('0')
                )
                current_defect = _defect_current_from_total(current_defect)
                if quantity > current_defect:
                    error = f"Defektdə yalnız {_format_quantity(current_defect)} var."
                else:
                    defect_restore_note = f"Defekt düzəlişi: geri qaytarıldı. {note}".strip()
                    try:
                        apply_movement(
                            product=product,
                            location=location,
                            delta=abs(quantity),
                            movement_type=StockMovement.MovementType.DEFECT_RETURN,
                            user=request.user,
                            note=defect_restore_note,
                            allow_negative=can_force_negative_stock(request.user),
                        )
                    except ValidationError as exc:
                        error = str(exc)
                    movement_type = StockMovement.MovementType.DEFECT_RETURN
            elif quick_action == 'ADD':
                try:
                    apply_movement(
                        product=product,
                        location=location,
                        delta=abs(quantity),
                        movement_type=StockMovement.MovementType.IN,
                        user=request.user,
                        note=note or 'Sürətli əməliyyat: stok əlavə et',
                        allow_negative=can_force_negative_stock(request.user),
                    )
                except ValidationError as exc:
                    error = str(exc)
                movement_type = StockMovement.MovementType.IN
            else:
                error = 'Əməliyyat növü yanlışdır.'

            if not error:
                log_action(request.user, 'product.movement', product, changes={
                    'quick_action': quick_action,
                    'movement_type': movement_type,
                    'quantity': str(quantity),
                    'location': location.name,
                })
                return redirect(f'/products/{product.id}/view/?status=updated')

    warehouse_quantity = balances.aggregate(total=Coalesce(Sum('quantity'), Decimal('0')))['total'] or Decimal('0')
    assigned_quantity = active_assignments.aggregate(total=Coalesce(Sum('quantity'), Decimal('0')))['total'] or Decimal('0')
    defect_total_signed = (
        StockMovement.objects
        .filter(product=product)
        .filter(_defect_note_filter())
        .aggregate(total=Coalesce(Sum('quantity'), Decimal('0')))['total'] or Decimal('0')
    )
    defect_quantity = _defect_current_from_total(defect_total_signed)
    current_stock = warehouse_quantity
    total_quantity = warehouse_quantity + assigned_quantity
    registered_stock = warehouse_quantity + assigned_quantity + defect_quantity

    assignment_by_team = (
        active_assignments
        .values('team__name')
        .annotate(total=Coalesce(Sum('quantity'), Decimal('0')))
        .order_by('team__name')
    )
    movement_rows = []
    for mv in movements:
        qty = to_decimal(mv.quantity, Decimal('0'))
        if qty > 0:
            mv.qty_display = f"+{_format_quantity(qty)}"
            mv.qty_class = 'qty-pos'
        elif qty < 0:
            mv.qty_display = f"-{_format_quantity(abs(qty))}"
            mv.qty_class = 'qty-neg'
        else:
            mv.qty_display = '0'
            mv.qty_class = 'qty-zero'
        mv.is_defect_note = _is_defect_movement(mv)
        movement_rows.append(mv)
    context = {
        'active_page': 'products',
        'product': product,
        'balances': balances,
        'movements': movement_rows,
        'total_quantity': total_quantity,
        'registered_stock': registered_stock,
        'warehouse_quantity': warehouse_quantity,
        'assigned_quantity': assigned_quantity,
        'defect_quantity': defect_quantity,
        'current_stock': current_stock,
        'assignment_by_team': assignment_by_team,
        'error': error,
        'status': status,
        'locations': locations,
        'is_meter_unit': _is_meter_unit(product.unit),
    }
    return render(request, 'warehouse/product_detail.html', context)


@login_required
def product_qr(request, pk):
    product = get_object_or_404(Product, pk=pk)
    try:
        import qrcode
    except ImportError:
        return HttpResponse('qrcode is required', status=500)
    canonical_url = request.build_absolute_uri(
        reverse('product_detail_by_code', kwargs={'code': product.inventory_code})
    )
    img = qrcode.make(canonical_url)
    buffer = BytesIO()
    img.save(buffer, format='PNG')
    buffer.seek(0)
    return HttpResponse(buffer.getvalue(), content_type='image/png')


@login_required
def product_barcode(request, pk):
    product = get_object_or_404(Product, pk=pk)
    token = _ensure_barcode_token(product)
    try:
        import barcode
        from barcode.writer import ImageWriter
    except ImportError:
        return HttpResponse('python-barcode is required', status=500)
    code = barcode.get('code128', token, writer=ImageWriter())
    buffer = BytesIO()
    code.write(buffer)
    buffer.seek(0)
    return HttpResponse(buffer.getvalue(), content_type='image/png')


@login_required
def notifications_list(request):
    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'mark_all':
            Notification.objects.filter(is_read=False).update(is_read=True)
        elif action == 'mark':
            notif_id = request.POST.get('id')
            Notification.objects.filter(id=notif_id).update(is_read=True)
        return redirect('/notifications/')

    show = request.GET.get('show', 'all')
    qs = Notification.objects.all()
    if show == 'unread':
        qs = qs.filter(is_read=False)
    notifications = qs.order_by('-created_at')[:200]
    context = {
        'active_page': 'notifications',
        'notifications': notifications,
        'show': show,
    }
    return render(request, 'warehouse/notifications.html', context)


@login_required
@require_POST
def notifications_mark_read(request):
    ids = request.POST.getlist('ids[]') or request.POST.getlist('ids')
    if not ids and request.body:
        try:
            payload = json.loads(request.body.decode('utf-8'))
            ids = payload.get('ids', [])
        except Exception:
            ids = []
    if ids:
        Notification.objects.filter(id__in=ids).update(is_read=True)
    else:
        Notification.objects.filter(is_read=False).update(is_read=True)
    return JsonResponse({'ok': True})


@login_required
def admin_timer_page(request):
    if not (_can_admin(request.user) or request.user.is_superuser):
        return _forbidden()
    return render(request, 'warehouse/admin_timer.html', {})


@login_required
@role_required([ROLE_ADMIN])
def audit_log_list(request):
    qs = AuditLog.objects.select_related('created_by')
    q = (request.GET.get('q') or '').strip()
    model = (request.GET.get('model') or '').strip()
    user = (request.GET.get('user') or '').strip()
    if q:
        qs = qs.filter(
            Q(action__icontains=q) |
            Q(model_name__icontains=q) |
            Q(object_repr__icontains=q)
        )
    if model:
        qs = qs.filter(model_name=model)
    if user:
        qs = qs.filter(created_by__username__icontains=user)
    logs = qs.order_by('-created_at')[:200]
    models = AuditLog.objects.values_list('model_name', flat=True).distinct().order_by('model_name')
    context = {
        'active_page': 'audit',
        'logs': logs,
        'models': models,
        'query': q,
        'model_filter': model,
        'user_filter': user,
    }
    return render(request, 'warehouse/audit_log.html', context)


@login_required
def suppliers_list(request):
    suppliers = Supplier.objects.all()
    context = {
        'active_page': 'suppliers',
        'suppliers': suppliers,
        'status': request.GET.get('status'),
    }
    return render(request, 'warehouse/suppliers_list.html', context)


@login_required
@role_required([ROLE_ADMIN])
def supplier_create(request):
    if request.method == 'POST':
        form = SupplierForm(request.POST)
        if form.is_valid():
            supplier = form.save()
            log_action(request.user, 'supplier.create', supplier, changes={'name': supplier.name})
            return redirect('/suppliers/?status=created')
    else:
        form = SupplierForm()
    return render(request, 'warehouse/supplier_form.html', {'active_page': 'suppliers', 'form': form, 'mode': 'create'})


@login_required
@role_required([ROLE_ADMIN])
def supplier_edit(request, pk):
    supplier = get_object_or_404(Supplier, pk=pk)
    if request.method == 'POST':
        old_name = supplier.name
        form = SupplierForm(request.POST, instance=supplier)
        if form.is_valid():
            supplier = form.save()
            if old_name != supplier.name:
                log_action(request.user, 'supplier.edit', supplier, changes={'name': {'from': old_name, 'to': supplier.name}})
            return redirect('/suppliers/?status=updated')
    else:
        form = SupplierForm(instance=supplier)
    return render(request, 'warehouse/supplier_form.html', {'active_page': 'suppliers', 'form': form, 'mode': 'edit', 'supplier': supplier})


@login_required
@role_required([ROLE_ADMIN])
def supplier_delete(request, pk):
    supplier = get_object_or_404(Supplier, pk=pk)
    if request.method == 'POST':
        log_action(request.user, 'supplier.delete', supplier, changes={'name': supplier.name})
        supplier.delete()
        return redirect('/suppliers/?status=deleted')
    return render(request, 'warehouse/supplier_delete.html', {'active_page': 'suppliers', 'supplier': supplier})


def _receive_purchase(purchase, user, force=False):
    if purchase.status == Purchase.Status.RECEIVED and not force:
        return False
    purchase.status = Purchase.Status.RECEIVED
    purchase.received_at = timezone.now()
    purchase.save(update_fields=['status', 'received_at'])
    location = get_or_create_location('Əsas Anbar')
    apply_movement(
        product=purchase.product,
        location=location,
        delta=abs(purchase.quantity),
        movement_type=StockMovement.MovementType.IN,
        user=user,
        note='Alış qəbul edildi',
    )
    log_action(user, 'purchase.receive', purchase, changes={
        'supplier': purchase.supplier.name if purchase.supplier else '',
        'product': purchase.product.name if purchase.product else '',
        'quantity': str(purchase.quantity),
    })
    return True


@login_required
def purchases_list(request):
    status_filter = request.GET.get('filter')
    qs = Purchase.objects.select_related('supplier', 'product')
    if status_filter in {Purchase.Status.ORDERED, Purchase.Status.RECEIVED}:
        qs = qs.filter(status=status_filter)
    purchases = qs.order_by('-created_at')
    context = {
        'active_page': 'purchases',
        'purchases': purchases,
        'status': request.GET.get('status'),
        'status_filter': status_filter or '',
    }
    return render(request, 'warehouse/purchases_list.html', context)


@login_required
@role_required([ROLE_ADMIN, ROLE_OPERATOR])
def purchase_create(request):
    if request.method == 'POST':
        form = PurchaseForm(request.POST)
        if form.is_valid():
            purchase = form.save(commit=False)
            receive_now = form.cleaned_data.get('receive_now')
            if receive_now:
                purchase.status = Purchase.Status.RECEIVED
                purchase.received_at = timezone.now()
            purchase.save()
            if purchase.status == Purchase.Status.RECEIVED:
                _receive_purchase(purchase, request.user, force=True)
            log_action(request.user, 'purchase.create', purchase, changes={
                'supplier': purchase.supplier.name if purchase.supplier else '',
                'product': purchase.product.name if purchase.product else '',
                'quantity': str(purchase.quantity),
                'status': purchase.status,
            })
            return redirect('/purchases/?status=created')
    else:
        form = PurchaseForm()
    return render(request, 'warehouse/purchase_form.html', {'active_page': 'purchases', 'form': form, 'mode': 'create'})


@login_required
@role_required([ROLE_ADMIN, ROLE_OPERATOR])
def purchase_edit(request, pk):
    purchase = get_object_or_404(Purchase, pk=pk)
    if request.method == 'POST':
        old_status = purchase.status
        form = PurchaseForm(request.POST, instance=purchase)
        if form.is_valid():
            purchase = form.save(commit=False)
            receive_now = form.cleaned_data.get('receive_now')
            if receive_now or (old_status != Purchase.Status.RECEIVED and purchase.status == Purchase.Status.RECEIVED):
                purchase.received_at = timezone.now()
            purchase.save()
            if old_status != Purchase.Status.RECEIVED and purchase.status == Purchase.Status.RECEIVED:
                _receive_purchase(purchase, request.user, force=True)
            log_action(request.user, 'purchase.edit', purchase, changes={
                'status': purchase.status,
                'quantity': str(purchase.quantity),
            })
            return redirect('/purchases/?status=updated')
    else:
        form = PurchaseForm(instance=purchase)
    return render(request, 'warehouse/purchase_form.html', {'active_page': 'purchases', 'form': form, 'mode': 'edit', 'purchase': purchase})


@login_required
@require_POST
@role_required([ROLE_ADMIN, ROLE_OPERATOR])
def purchase_receive(request, pk):
    purchase = get_object_or_404(Purchase, pk=pk)
    if purchase.status == Purchase.Status.RECEIVED:
        return redirect('/purchases/?status=received')
    _receive_purchase(purchase, request.user, force=True)
    return redirect('/purchases/?status=received')


@login_required
@role_required([ROLE_ADMIN])
def purchase_delete(request, pk):
    purchase = get_object_or_404(Purchase, pk=pk)
    if request.method == 'POST':
        log_action(request.user, 'purchase.delete', purchase, changes={
            'supplier': purchase.supplier.name if purchase.supplier else '',
            'product': purchase.product.name if purchase.product else '',
            'quantity': str(purchase.quantity),
        })
        purchase.delete()
        return redirect('/purchases/?status=deleted')
    return render(request, 'warehouse/purchase_delete.html', {'active_page': 'purchases', 'purchase': purchase})


# ── Student Dashboard (User Panel) ──

@login_required
def student_dashboard(request):
    student = getattr(request.user, 'student_profile', None)
    team = student.team if student else None
    assignments = DeviceAssignment.objects.filter(team=team).select_related('product') if team else DeviceAssignment.objects.none()
    ideas = Idea.objects.filter(team=team) if team else Idea.objects.none()
    teammates = Student.objects.filter(team=team).exclude(pk=student.pk if student else 0) if team else Student.objects.none()
    pending_surveys = Survey.objects.filter(status='active').exclude(
        responses__respondent=request.user
    ) if request.user.is_authenticated else Survey.objects.none()
    programs = ProgramEnrollment.objects.filter(team=team).select_related('program') if team else ProgramEnrollment.objects.none()
    notifications = Notification.objects.filter(is_read=False).order_by('-created_at')[:5]
    news = NewsItem.objects.filter(is_published=True, content_type='NEWS').order_by('-published_at')[:5]
    context = {
        'active_page': 'dashboard',
        'student': student,
        'team': team,
        'assignments': assignments,
        'ideas': ideas,
        'teammates': teammates,
        'pending_surveys': pending_surveys,
        'programs': programs,
        'notifications': notifications,
        'news': news,
    }
    return render(request, 'warehouse/user_panel.html', context)


# ── Incubation Programs ──

@login_required
def programs_list(request):
    status_filter = request.GET.get('status', '')
    qs = IncubationProgram.objects.annotate(
        team_count=Count('enrollments'),
        student_count=Count('applications', filter=Q(applications__status=ProgramApplication.Status.APPROVED), distinct=True),
        application_count=Count('applications', distinct=True),
    )
    if status_filter:
        qs = qs.filter(status=status_filter)
    context = {
        'active_page': 'programs',
        'programs': qs,
        'status_filter': status_filter,
        'statuses': IncubationProgram.Status.choices,
    }
    return render(request, 'warehouse/programs_list.html', context)


@login_required
def program_detail(request, pk):
    program = get_object_or_404(IncubationProgram, pk=pk)
    enrollments = program.enrollments.select_related('team').prefetch_related('team__students')
    available_teams = Team.objects.filter(is_active=True).exclude(
        pk__in=enrollments.values_list('team_id', flat=True)
    )
    surveys = program.surveys.all()
    applications = program.applications.select_related('student', 'team', 'reviewed_by')
    student = getattr(request.user, 'student_profile', None)
    own_application = applications.filter(student=student).first() if student else None
    context = {
        'active_page': 'programs',
        'program': program,
        'enrollments': enrollments,
        'available_teams': available_teams,
        'surveys': surveys,
        'applications': applications if _can_admin(request.user) else applications.none(),
        'own_application': own_application,
        'application_open': (
            program.status == IncubationProgram.Status.ACTIVE
            and (not program.application_deadline or program.application_deadline >= timezone.now())
        ),
        'application_statuses': ProgramApplication.Status.choices,
    }
    return render(request, 'warehouse/program_detail.html', context)


@login_required
@role_required([ROLE_ADMIN])
def program_create(request):
    if request.method == 'POST':
        form = IncubationProgramForm(request.POST, request.FILES)
        if form.is_valid():
            program = form.save(commit=False)
            program.created_by = request.user
            program.save()
            log_action(request.user, 'program.create', program)
            return redirect(f'/programs/{program.pk}/')
    else:
        form = IncubationProgramForm()
    context = {
        'active_page': 'programs',
        'mode': 'create',
        'statuses': IncubationProgram.Status.choices,
        'form': form,
    }
    return render(request, 'warehouse/program_form.html', context)


@login_required
@role_required([ROLE_ADMIN])
def program_edit(request, pk):
    program = get_object_or_404(IncubationProgram, pk=pk)
    if request.method == 'POST':
        form = IncubationProgramForm(request.POST, request.FILES, instance=program)
        if form.is_valid():
            program = form.save()
            log_action(request.user, 'program.edit', program)
            return redirect(f'/programs/{program.pk}/')
    else:
        form = IncubationProgramForm(instance=program)
    context = {
        'active_page': 'programs',
        'mode': 'edit',
        'program': program,
        'statuses': IncubationProgram.Status.choices,
        'form': form,
    }
    return render(request, 'warehouse/program_form.html', context)


@login_required
@role_required([ROLE_ADMIN])
def program_delete(request, pk):
    program = get_object_or_404(IncubationProgram, pk=pk)
    if request.method == 'POST':
        log_action(request.user, 'program.delete', program, changes={'name': program.name})
        program.delete()
        return redirect('/programs/?status=deleted')
    return render(request, 'warehouse/program_delete.html', {'active_page': 'programs', 'program': program})


@login_required
@role_required([ROLE_ADMIN])
@require_POST
def program_enroll_team(request, pk):
    program = get_object_or_404(IncubationProgram, pk=pk)
    team_id = request.POST.get('team_id')
    team = get_object_or_404(Team, pk=team_id)
    ProgramEnrollment.objects.get_or_create(program=program, team=team)
    log_action(request.user, 'program.enroll', program, changes={'team': team.name})
    return redirect(f'/programs/{program.pk}/')


@login_required
@role_required([ROLE_ADMIN])
@require_POST
def program_remove_team(request, pk, enrollment_pk):
    enrollment = get_object_or_404(ProgramEnrollment, pk=enrollment_pk, program_id=pk)
    log_action(request.user, 'program.remove_team', enrollment.program, changes={'team': enrollment.team.name})
    enrollment.delete()
    return redirect(f'/programs/{pk}/')


@login_required
@require_POST
def program_apply(request, pk):
    program = get_object_or_404(IncubationProgram, pk=pk)
    student = getattr(request.user, 'student_profile', None)
    if not student:
        return _forbidden()
    if program.status != IncubationProgram.Status.ACTIVE:
        return redirect(f'/programs/{pk}/?status=closed')
    if program.application_deadline and program.application_deadline < timezone.now():
        return redirect(f'/programs/{pk}/?status=deadline')
    if program.applications.filter(student=student).exists():
        return redirect(f'/programs/{pk}/?status=duplicate')
    approved_count = program.applications.filter(status=ProgramApplication.Status.APPROVED).count()
    if program.max_students and approved_count >= program.max_students:
        return redirect(f'/programs/{pk}/?status=full')
    form = ProgramApplicationForm(request.POST)
    form.fields['team'].queryset = Team.objects.filter(
        memberships__student=student, memberships__is_active=True
    ).distinct()
    if not form.is_valid():
        return redirect(f'/programs/{pk}/?status=invalid')
    application = form.save(commit=False)
    application.program = program
    application.student = student
    application.status = ProgramApplication.Status.PENDING
    application.submitted_at = timezone.now()
    application.save()
    log_action(request.user, 'program.application.create', application, changes={'program': program.name})
    return redirect(f'/programs/{pk}/?status=applied')


@login_required
@require_POST
@role_required([ROLE_ADMIN])
def program_application_review(request, pk, application_pk):
    application = get_object_or_404(ProgramApplication, pk=application_pk, program_id=pk)
    status_value = (request.POST.get('status') or '').strip()
    if status_value not in dict(ProgramApplication.Status.choices):
        return redirect(f'/programs/{pk}/?status=invalid_review')
    if status_value == ProgramApplication.Status.APPROVED:
        approved_count = application.program.applications.filter(
            status=ProgramApplication.Status.APPROVED
        ).exclude(pk=application.pk).count()
        if application.program.max_students and approved_count >= application.program.max_students:
            return redirect(f'/programs/{pk}/?status=full')
    application.status = status_value
    application.admin_note = (request.POST.get('admin_note') or '').strip()
    application.reviewed_by = request.user
    application.reviewed_at = timezone.now()
    application.save(update_fields=['status', 'admin_note', 'reviewed_by', 'reviewed_at'])
    if application.student.user_id:
        create_notification(
            f'{application.program.name} müraciətinizin statusu: {application.get_status_display()}.',
            recipient=application.student.user,
            title='Proqram müraciəti',
            notification_type='program_application',
            action_url=f'/portal/programs/applications/{application.pk}',
        )
    log_action(request.user, 'program.application.review', application, changes={'status': status_value})
    return redirect(f'/programs/{pk}/?status=reviewed')


# ── Surveys ──

@login_required
def surveys_list(request):
    flags = role_flags(request.user)
    if flags.get('is_admin') or flags.get('is_operator'):
        qs = Survey.objects.annotate(
            question_count=Count('questions'),
            response_count=Count('responses'),
        )
    else:
        qs = Survey.objects.filter(status='active').annotate(
            question_count=Count('questions'),
            response_count=Count('responses'),
        )
    context = {
        'active_page': 'surveys',
        'surveys': qs,
        'statuses': Survey.Status.choices,
    }
    return render(request, 'warehouse/surveys_list.html', context)


@login_required
@role_required([ROLE_ADMIN])
def survey_create(request):
    programs = IncubationProgram.objects.filter(status__in=['active', 'draft'])
    if request.method == 'POST':
        title = request.POST.get('title', '').strip()
        description = request.POST.get('description', '').strip()
        program_id = request.POST.get('program') or None
        status = request.POST.get('status', 'draft')
        deadline = request.POST.get('deadline') or None
        survey = Survey.objects.create(
            title=title, description=description,
            program_id=program_id, status=status,
            deadline=deadline, created_by=request.user,
        )
        _save_survey_questions(request, survey)
        log_action(request.user, 'survey.create', survey)
        return redirect(f'/surveys/{survey.pk}/')
    context = {
        'active_page': 'surveys',
        'mode': 'create',
        'statuses': Survey.Status.choices,
        'question_types': SurveyQuestion.QuestionType.choices,
        'programs': programs,
    }
    return render(request, 'warehouse/survey_form.html', context)


@login_required
@role_required([ROLE_ADMIN])
def survey_edit(request, pk):
    survey = get_object_or_404(Survey, pk=pk)
    programs = IncubationProgram.objects.filter(status__in=['active', 'draft'])
    if request.method == 'POST':
        survey.title = request.POST.get('title', '').strip()
        survey.description = request.POST.get('description', '').strip()
        survey.program_id = request.POST.get('program') or None
        survey.status = request.POST.get('status', survey.status)
        survey.deadline = request.POST.get('deadline') or None
        survey.save()
        survey.questions.all().delete()
        _save_survey_questions(request, survey)
        log_action(request.user, 'survey.edit', survey)
        return redirect(f'/surveys/{survey.pk}/')
    context = {
        'active_page': 'surveys',
        'mode': 'edit',
        'survey': survey,
        'statuses': Survey.Status.choices,
        'question_types': SurveyQuestion.QuestionType.choices,
        'programs': programs,
    }
    return render(request, 'warehouse/survey_form.html', context)


def _save_survey_questions(request, survey):
    idx = 0
    while True:
        text = request.POST.get(f'q_{idx}_text', '').strip()
        if not text:
            break
        q_type = request.POST.get(f'q_{idx}_type', 'text')
        required = request.POST.get(f'q_{idx}_required') == 'on'
        choices_raw = request.POST.get(f'q_{idx}_choices', '').strip()
        choices = [c.strip() for c in choices_raw.split('\n') if c.strip()] if choices_raw else []
        SurveyQuestion.objects.create(
            survey=survey, question_text=text,
            question_type=q_type, is_required=required,
            choices_json=choices, order=idx,
        )
        idx += 1


@login_required
def survey_detail(request, pk):
    survey = get_object_or_404(Survey, pk=pk)
    questions = survey.questions.all()
    responses = survey.responses.select_related('respondent', 'respondent_student').prefetch_related('answers')
    already_filled = survey.responses.filter(respondent=request.user).exists()
    context = {
        'active_page': 'surveys',
        'survey': survey,
        'questions': questions,
        'responses': responses,
        'already_filled': already_filled,
    }
    return render(request, 'warehouse/survey_detail.html', context)


@login_required
def survey_fill(request, pk):
    survey = get_object_or_404(Survey, pk=pk, status='active')
    if survey.responses.filter(respondent=request.user).exists():
        return redirect(f'/surveys/{pk}/')
    questions = survey.questions.all()
    if request.method == 'POST':
        student = getattr(request.user, 'student_profile', None)
        response = SurveyResponse.objects.create(
            survey=survey, respondent=request.user,
            respondent_student=student,
        )
        for q in questions:
            if q.question_type in ('checkbox',):
                values = request.POST.getlist(f'q_{q.pk}')
                SurveyAnswer.objects.create(response=response, question=q, answer_json=values)
            else:
                val = request.POST.get(f'q_{q.pk}', '')
                SurveyAnswer.objects.create(response=response, question=q, answer_text=val)
        return redirect(f'/surveys/{pk}/')
    context = {
        'active_page': 'surveys',
        'survey': survey,
        'questions': questions,
    }
    return render(request, 'warehouse/survey_fill.html', context)


@login_required
@role_required([ROLE_ADMIN])
def survey_delete(request, pk):
    survey = get_object_or_404(Survey, pk=pk)
    if request.method == 'POST':
        log_action(request.user, 'survey.delete', survey, changes={'title': survey.title})
        survey.delete()
        return redirect('/surveys/?status=deleted')
    return render(request, 'warehouse/survey_delete.html', {'active_page': 'surveys', 'survey': survey})
