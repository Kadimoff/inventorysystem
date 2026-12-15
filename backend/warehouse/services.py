from decimal import Decimal, InvalidOperation
import math
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Sum
from .models import Category, Product, Location, InventoryBalance, StockMovement
from .audit import maybe_notify_stock, create_notification


def to_decimal(value, default=Decimal('0')):
    if value is None:
        return default
    if isinstance(value, Decimal):
        return value
    if isinstance(value, float) and math.isnan(value):
        return default
    try:
        raw = str(value).strip()
        if raw == '' or raw.lower() in {'nan', 'none', 'null'}:
            return default
        raw = raw.replace(' ', '')
        if ',' in raw and '.' in raw:
            raw = raw.replace(',', '')
        elif ',' in raw and '.' not in raw:
            raw = raw.replace(',', '.')
        return Decimal(raw)
    except (InvalidOperation, ValueError, TypeError):
        return default


def get_or_create_category(name):
    if not name:
        return None
    category, _ = Category.objects.get_or_create(name=name)
    return category


def get_or_create_location(name):
    if not name:
        name = 'Əsas Anbar'
    location, _ = Location.objects.get_or_create(name=name)
    return location


def upsert_product(*, sku, name, unit=None, price=None, category_name=None, description=None, min_stock=None, is_active=True):
    defaults = {
        'name': name,
        'unit': unit or '',
        'price': to_decimal(price, Decimal('0.00')),
        'description': description or '',
        'min_stock': to_decimal(min_stock, Decimal('0.000')),
        'is_active': is_active,
    }
    if category_name:
        defaults['category'] = get_or_create_category(category_name)

    product, created = Product.objects.get_or_create(sku=sku, defaults=defaults)
    if not created:
        # Update existing product with new data
        for field, value in defaults.items():
            setattr(product, field, value)
        product.save()
    return product, created


@transaction.atomic
def apply_movement(*, product, location, delta, movement_type, user=None, note='', allow_negative=False):
    balance = _get_or_create_locked_balance(product=product, location=location)
    delta_dec = _normalize_delta(delta=delta, movement_type=movement_type)
    if product.tracking_mode == Product.TrackingMode.DEVICE and delta_dec != delta_dec.to_integral_value():
        raise ValidationError('Cihaz məhsulları yalnız tam ədəd ilə əməliyyat oluna bilər.')
    old_quantity = to_decimal(balance.quantity)
    new_quantity = old_quantity + delta_dec
    if not allow_negative and new_quantity < 0:
        raise ValidationError('Insufficient stock')

    balance.quantity = new_quantity
    balance.save(update_fields=['quantity', 'updated_at'])
    maybe_notify_stock(product, balance.quantity)

    # Mandatory notifications for stock-decrease/exhaust actions.
    if delta_dec < 0:
        create_notification(
            f"Stok azaldı: {product.name} ({location.name}) {abs(delta_dec)}",
            level='WARN',
            product=product,
        )
        if balance.quantity <= 0:
            create_notification(
                f"Stok bitdi: {product.name} ({location.name})",
                level='ERROR',
                product=product,
            )

    movement = StockMovement.objects.create(
        product=product,
        location=location,
        movement_type=movement_type,
        quantity=delta_dec,
        note=note,
        created_by=user,
    )
    return balance, movement


@transaction.atomic
def set_balance(*, product, location, new_quantity, user=None, note='', allow_negative=False):
    balance = _get_or_create_locked_balance(product=product, location=location)
    new_qty = to_decimal(new_quantity)
    if product.tracking_mode == Product.TrackingMode.DEVICE and new_qty != new_qty.to_integral_value():
        raise ValidationError('Cihaz məhsulları yalnız tam ədəd ilə əməliyyat oluna bilər.')
    delta = new_qty - to_decimal(balance.quantity)
    if not allow_negative and new_qty < 0:
        raise ValidationError('Insufficient stock')
    if delta != 0:
        result = apply_movement(
            product=product,
            location=location,
            delta=delta,
            movement_type=StockMovement.MovementType.ADJUST,
            user=user,
            note=note,
            allow_negative=allow_negative,
        )
        return result
    maybe_notify_stock(product, new_qty)
    return balance, None


def _get_or_create_locked_balance(*, product, location):
    balance = (
        InventoryBalance.objects
        .select_for_update()
        .filter(product=product, location=location)
        .first()
    )
    if balance:
        return balance
    try:
        # Use a savepoint so a concurrent unique-conflict does not poison the outer transaction.
        with transaction.atomic():
            InventoryBalance.objects.create(product=product, location=location, quantity=Decimal('0'))
    except IntegrityError as exc:
        # Only swallow expected race-condition conflicts on unique balance key.
        # Any other integrity issue (FK, NOT NULL, etc.) should fail fast.
        message = str(exc).lower()
        if 'unique' not in message and 'unique_balance_per_location' not in message:
            raise

    balance = (
        InventoryBalance.objects
        .select_for_update()
        .filter(product=product, location=location)
        .first()
    )
    if balance:
        return balance
    raise ValidationError('Stok balansı yaradıla bilmədi.')


def _normalize_delta(*, delta, movement_type):
    delta_dec = to_decimal(delta)
    if delta_dec == 0:
        raise ValidationError('Miqdar 0 ola bilməz.')

    if movement_type == StockMovement.MovementType.IN:
        return abs(delta_dec)
    if movement_type == StockMovement.MovementType.OUT:
        return -abs(delta_dec)
    if movement_type == StockMovement.MovementType.DEFECT:
        return -abs(delta_dec)
    if movement_type == StockMovement.MovementType.DEFECT_RETURN:
        return abs(delta_dec)
    if movement_type == StockMovement.MovementType.ADJUST:
        return delta_dec
    raise ValidationError('Naməlum hərəkət növü.')


def check_inventory_consistency(*, product_ids=None, location_ids=None):
    balance_qs = InventoryBalance.objects.select_related('product', 'location')
    movement_qs = StockMovement.objects.values('product_id', 'location_id').annotate(total=Sum('quantity'))

    if product_ids:
        balance_qs = balance_qs.filter(product_id__in=product_ids)
        movement_qs = movement_qs.filter(product_id__in=product_ids)
    if location_ids:
        balance_qs = balance_qs.filter(location_id__in=location_ids)
        movement_qs = movement_qs.filter(location_id__in=location_ids)

    movement_map = {
        (row['product_id'], row['location_id']): to_decimal(row['total'], Decimal('0'))
        for row in movement_qs
    }

    mismatches = []
    seen_keys = set()
    for balance in balance_qs:
        key = (balance.product_id, balance.location_id)
        seen_keys.add(key)
        balance_qty = to_decimal(balance.quantity, Decimal('0'))
        movement_qty = movement_map.get(key, Decimal('0'))
        if balance_qty != movement_qty:
            mismatches.append({
                'product_id': balance.product_id,
                'product': balance.product.name,
                'location_id': balance.location_id,
                'location': balance.location.name,
                'balance_quantity': str(balance_qty),
                'movement_quantity': str(movement_qty),
                'difference': str(balance_qty - movement_qty),
            })

    for key, movement_qty in movement_map.items():
        if key in seen_keys:
            continue
        product_id, location_id = key
        product = Product.objects.filter(id=product_id).first()
        location = Location.objects.filter(id=location_id).first()
        mismatches.append({
            'product_id': product_id,
            'product': product.name if product else str(product_id),
            'location_id': location_id,
            'location': location.name if location else str(location_id),
            'balance_quantity': '0',
            'movement_quantity': str(movement_qty),
            'difference': str(Decimal('0') - movement_qty),
        })
    return mismatches
