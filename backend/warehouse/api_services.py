import hashlib
import json
from decimal import Decimal

from django.db.models import Q, Sum
from django.db.models.functions import Coalesce

from .models import ApiIdempotencyKey, DeviceAssignment, InventoryBalance, Product, StockMovement
from .permissions import can_api_read_products, can_api_write_movements, can_force_negative_stock
from .services import apply_movement, get_or_create_location, to_decimal


def can_api_read(user):
    return can_api_read_products(user)


def can_api_write(user):
    return can_api_write_movements(user)


def active_assignment_filter():
    return Q(status__in=[DeviceAssignment.Status.ACTIVE, DeviceAssignment.Status.PARTIAL])


def defect_filter():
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


def defect_current(total):
    total_dec = to_decimal(total, Decimal('0'))
    return abs(total_dec) if total_dec < 0 else Decimal('0')


def dec_string(value, precision='0.001'):
    return str(to_decimal(value, Decimal('0')).quantize(Decimal(precision)))


def parse_limit_offset(raw_limit, raw_offset, default_limit=50, max_limit=200):
    try:
        limit = int(raw_limit or default_limit)
    except (TypeError, ValueError):
        limit = default_limit
    try:
        offset = int(raw_offset or 0)
    except (TypeError, ValueError):
        offset = 0
    return min(max(limit, 1), max_limit), max(offset, 0)


def build_product_maps():
    defect_map = {
        row['product_id']: defect_current(row['total'])
        for row in (
            StockMovement.objects
            .filter(defect_filter())
            .values('product_id')
            .annotate(total=Coalesce(Sum('quantity'), Decimal('0')))
        )
    }
    in_use_map = {
        row['product_id']: row['total'] or Decimal('0')
        for row in (
            DeviceAssignment.objects
            .filter(active_assignment_filter())
            .values('product_id')
            .annotate(total=Coalesce(Sum('quantity'), Decimal('0')))
        )
    }
    stock_map = {
        row['product_id']: row['total'] or Decimal('0')
        for row in (
            InventoryBalance.objects
            .values('product_id')
            .annotate(total=Coalesce(Sum('quantity'), Decimal('0')))
        )
    }
    return stock_map, in_use_map, defect_map


def build_product_payload(product, stock_map, in_use_map, defect_map):
    on_hand = stock_map.get(product.id, Decimal('0'))
    in_use = in_use_map.get(product.id, Decimal('0'))
    defect = defect_map.get(product.id, Decimal('0'))
    return {
        'id': product.id,
        'sku': product.sku,
        'inventory_code': product.inventory_code,
        'tracking_mode': product.tracking_mode,
        'name': product.name,
        'category_id': product.category_id,
        'category_name': product.category.name if product.category_id else '',
        'image_url': product.image.url if product.image else '',
        'unit': product.unit,
        'price_azn': dec_string(product.price, precision='0.01'),
        'stock_on_hand': dec_string(on_hand),
        'in_use': dec_string(in_use),
        'defect': dec_string(defect),
        'registered_total': dec_string(on_hand + in_use + defect),
    }


def build_product_detail_payload(product):
    balances = list(
        InventoryBalance.objects
        .filter(product=product)
        .select_related('location')
        .order_by('location__name')
    )
    assignments = list(
        DeviceAssignment.objects
        .filter(product=product)
        .filter(active_assignment_filter())
        .select_related('team')
        .order_by('team__name')
    )
    defect_total = (
        StockMovement.objects
        .filter(product=product)
        .filter(defect_filter())
        .aggregate(total=Coalesce(Sum('quantity'), Decimal('0')))['total'] or Decimal('0')
    )
    defect_qty = defect_current(defect_total)
    on_hand = sum((b.quantity for b in balances), Decimal('0'))
    in_use = sum((a.quantity for a in assignments), Decimal('0'))
    return {
        'id': product.id,
        'sku': product.sku,
        'inventory_code': product.inventory_code,
        'tracking_mode': product.tracking_mode,
        'name': product.name,
        'category_id': product.category_id,
        'category_name': product.category.name if product.category_id else '',
        'image_url': product.image.url if product.image else '',
        'unit': product.unit,
        'price_azn': dec_string(product.price, precision='0.01'),
        'stock_on_hand': dec_string(on_hand),
        'in_use': dec_string(in_use),
        'defect': dec_string(defect_qty),
        'registered_total': dec_string(on_hand + in_use + defect_qty),
        'balances': [{'location': b.location.name, 'quantity': dec_string(b.quantity)} for b in balances],
        'assignments': [{'team': a.team.name if a.team else '-', 'quantity': dec_string(a.quantity), 'status': a.status} for a in assignments],
    }


def _request_hash(payload):
    encoded = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode('utf-8')
    return hashlib.sha256(encoded).hexdigest()


def execute_movement_with_idempotency(*, payload, user, endpoint):
    request_id = str(payload.get('request_id') or '').strip()
    if not request_id:
        return False, 400, {'code': 'validation_error', 'message': 'request_id tələb olunur.'}

    req_payload = {
        'product_id': payload.get('product_id'),
        'location': payload.get('location') or 'Əsas Anbar',
        'movement_type': payload.get('movement_type'),
        'quantity': str(payload.get('quantity')) if payload.get('quantity') is not None else None,
        'delta': str(payload.get('delta')) if payload.get('delta') is not None else None,
        'note': payload.get('note') or '',
    }
    req_hash = _request_hash(req_payload)
    existing = ApiIdempotencyKey.objects.filter(key=request_id, endpoint=endpoint).first()
    if existing:
        if existing.request_hash != req_hash:
            return False, 409, {'code': 'idempotency_conflict', 'message': 'Bu request_id başqa payload ilə artıq istifadə olunub.'}
        return True, existing.response_status, existing.response_body

    product_id = payload.get('product_id')
    if not product_id:
        return False, 400, {'code': 'validation_error', 'message': 'product_id tələb olunur.'}
    product = Product.objects.filter(pk=product_id).first()
    if not product:
        return False, 404, {'code': 'not_found', 'message': 'Məhsul tapılmadı.'}

    movement_type = (str(payload.get('movement_type') or '')).strip().upper()
    allowed = {c[0] for c in StockMovement.MovementType.choices}
    if movement_type not in allowed:
        return False, 400, {'code': 'validation_error', 'message': 'movement_type yanlışdır.'}

    quantity = to_decimal(payload.get('quantity'), Decimal('0'))
    if movement_type == StockMovement.MovementType.ADJUST:
        delta = to_decimal(payload.get('delta'), None)
        if delta is None:
            delta = quantity
        if delta == 0:
            return False, 400, {'code': 'validation_error', 'message': 'ADJUST üçün delta 0 ola bilməz.'}
    else:
        if quantity <= 0:
            return False, 400, {'code': 'validation_error', 'message': 'quantity 0-dan böyük olmalıdır.'}
        delta = quantity if movement_type in {StockMovement.MovementType.IN, StockMovement.MovementType.DEFECT_RETURN} else -quantity

    location = get_or_create_location((str(payload.get('location') or 'Əsas Anbar')).strip())
    note = str(payload.get('note') or '').strip()
    try:
        balance, movement = apply_movement(
            product=product,
            location=location,
            delta=delta,
            movement_type=movement_type,
            user=user,
            note=note,
            allow_negative=can_force_negative_stock(user),
        )
    except Exception as exc:
        return False, 400, {'code': 'validation_error', 'message': str(exc)}

    body = {
        'ok': True,
        'meta': {'version': 'v1', 'request_id': request_id},
        'item': {
            'movement_id': movement.id,
            'product_id': product.id,
            'location': location.name,
            'movement_type': movement.movement_type,
            'quantity': dec_string(movement.quantity),
            'balance_after': dec_string(balance.quantity),
            'created_at': movement.created_at.isoformat(),
        },
    }
    ApiIdempotencyKey.objects.create(
        key=request_id,
        endpoint=endpoint,
        request_hash=req_hash,
        response_status=200,
        response_body=body,
        created_by=user if user and user.is_authenticated else None,
    )
    return True, 200, body
