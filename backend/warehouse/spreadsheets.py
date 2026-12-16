"""Write simple one-sheet .xlsx files (exports, the import template, movement archives).

A header row in bold, then one row per dict, columns in the first row's key
order. Empty strings are left as empty cells.
"""

from openpyxl import Workbook
from openpyxl.styles import Font


def write_xlsx(target, *, sheet_name, rows, columns=None):
    """Write ``rows`` (dicts) to ``target`` (a path or a binary buffer)."""
    columns = list(columns if columns is not None else (rows[0].keys() if rows else []))
    book = Workbook()
    sheet = book.active
    sheet.title = sheet_name
    sheet.append(columns)
    for cell in sheet[1]:
        cell.font = Font(bold=True)
    for row in rows:
        sheet.append([None if row.get(column, '') == '' else row.get(column) for column in columns])
    book.save(target)
