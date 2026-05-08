from decimal import Decimal
from django import template

register = template.Library()


@register.filter(name='azn')
def azn(value):
    if value is None or value == '':
        return '-'
    try:
        amount = Decimal(str(value))
    except Exception:
        return f"{value} ₼"
    text = f"{amount:.2f}"
    return f"{text} ₼"


@register.filter(name='azn_compact')
def azn_compact(value):
    if value is None or value == '':
        return '-'
    try:
        amount = Decimal(str(value))
    except Exception:
        return f"{value} ₼"
    quantized = amount.quantize(Decimal('0.01'))
    if quantized == quantized.to_integral():
        return f"{quantized.to_integral():f} ₼"
    text = f"{quantized:.2f}".rstrip('0').rstrip('.')
    return f"{text} ₼"


@register.filter(name='qty_compact')
def qty_compact(value):
    if value is None or value == '':
        return '0'
    try:
        amount = Decimal(str(value))
    except Exception:
        return str(value)
    normalized = amount.quantize(Decimal('0.001'))
    text = f"{normalized:f}".rstrip('0').rstrip('.')
    return text or '0'


@register.filter(name='qty_full')
def qty_full(value):
    if value is None or value == '':
        return '0'
    try:
        amount = Decimal(str(value))
    except Exception:
        return str(value)
    normalized = amount.quantize(Decimal('0.001'))
    return f"{normalized:.3f}"


@register.filter(name='azn_full')
def azn_full(value):
    if value is None or value == '':
        return '-'
    try:
        amount = Decimal(str(value))
    except Exception:
        return f"{value} ₼"
    return f"{amount:.2f} ₼"
