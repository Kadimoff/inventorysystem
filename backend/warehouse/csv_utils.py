"""Small helpers for Excel-friendly CSV exports (UTF-8 with BOM)."""

import csv
import io
import re

from django.http import HttpResponse
from django.utils import timezone


_PHONE_LIKE = re.compile(r'^[+-][0-9\s\-()]*$')


def safe_cell(value):
    """Neutralise spreadsheet formula injection while keeping phone numbers intact."""
    if value is None:
        return ''
    if hasattr(value, 'isoformat') and not isinstance(value, str):
        value = timezone.localtime(value).strftime('%Y-%m-%d %H:%M') if getattr(value, 'tzinfo', None) else value.isoformat()
    text = str(value)
    if text and text[0] in ('=', '@', '\t', '\r'):
        return "'" + text
    if text and text[0] in ('+', '-') and not _PHONE_LIKE.match(text):
        return "'" + text
    return text


def csv_response(filename, header, rows):
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(header)
    for row in rows:
        writer.writerow([safe_cell(cell) for cell in row])
    response = HttpResponse(('﻿' + buffer.getvalue()).encode('utf-8'), content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    return response
