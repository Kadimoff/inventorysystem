from datetime import timedelta
from django.utils import timezone
from .client_ip import client_ip
from .models import AuditLog, Notification


def _build_meta(request=None, meta=None):
    payload = dict(meta or {})
    if request is not None:
        payload.setdefault('ip', client_ip(request) or '')
        payload.setdefault('user_agent', request.META.get('HTTP_USER_AGENT', '')[:255])
    return payload


def _normalize_changes(changes=None, before=None, after=None, meta=None):
    raw = changes if isinstance(changes, dict) else {}
    if {'before', 'after', 'meta'}.issubset(raw.keys()):
        return raw
    return {
        'before': before or {},
        'after': after or {},
        'changes': raw,
        'meta': meta or {},
    }


def log_action(user, action, obj=None, changes=None, request=None, before=None, after=None, meta=None):
    model_name = ''
    object_id = ''
    object_repr = ''
    if obj is not None:
        model_name = obj.__class__.__name__
        object_id = str(getattr(obj, 'id', ''))
        object_repr = str(obj)[:250]
    normalized_changes = _normalize_changes(
        changes=changes,
        before=before,
        after=after,
        meta=_build_meta(request=request, meta=meta),
    )
    AuditLog.objects.create(
        action=action,
        model_name=model_name,
        object_id=object_id,
        object_repr=object_repr,
        changes=normalized_changes,
        created_by=user if user and user.is_authenticated else None,
    )


def create_notification(
    message,
    level='INFO',
    product=None,
    *,
    recipient=None,
    title='',
    notification_type='',
    action_url='',
):
    Notification.objects.create(
        message=message,
        level=level,
        product=product,
        recipient=recipient,
        title=title,
        notification_type=notification_type,
        action_url=action_url,
    )


def maybe_notify_stock(product, quantity):
    if product is None:
        return
    threshold = product.min_stock
    now = timezone.now()
    window = now - timedelta(hours=12)

    if quantity <= 0:
        recent = Notification.objects.filter(product=product, level=Notification.Level.ERROR, created_at__gte=window).exists()
        if not recent:
            create_notification(f"Stok bitdi: {product.name}", level=Notification.Level.ERROR, product=product)
    elif threshold and quantity <= threshold:
        recent = Notification.objects.filter(product=product, level=Notification.Level.WARN, created_at__gte=window).exists()
        if not recent:
            create_notification(f"Minimum stok altı: {product.name}", level=Notification.Level.WARN, product=product)
