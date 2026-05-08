from decimal import Decimal
import re
from django.core.exceptions import ImproperlyConfigured

from .services import get_or_create_location, set_balance, apply_movement, upsert_product, to_decimal
from .models import StockMovement, Product


COLUMN_ALIASES = {
    'sku': ['sku', 'product code', 'product_code', 'kod', 'məhsul kodu', 'mehsul kodu', 'no', '#', 'bənd', '№', 'sıra', 'sira'],
    'name': [
        'name', 'product', 'məhsulun adı', 'məhsul adı', 'mehsulun adi', 'mehsul adi',
        'avadanlığın adı', 'avadanligin adi', 'avadanlıq adı', 'avadanliq adi',
    ],
    'description': [
        'description', 'açıqlama', 'aciqlama', 'təsvir', 'tesvir',
        'məhsulun təsviri', 'mehsulun tesviri', 'avadanlığın təsviri', 'avadanligin tesviri',
    ],
    'unit': ['unit', 'ölçü vahidi', 'olcu vahidi', 'vahid'],
    'price': ['price', 'vahidin qiyməti', 'vahidin qiymeti', 'qiymət', 'qiymet', 'vahid qiyməti', 'vahid qiymeti'],
    'category': ['category', 'kateqoriya', 'kateqoriya adı', 'kateqoriya adi'],
    'location': ['location', 'anbar', 'yer'],
    'quantity': ['quantity', 'ədəd', 'eded', 'miqdar', 'miqdarı', 'miqdari'],
}


def _normalize_columns(columns):
    mapping = {}
    lower_cols = {str(col).strip().lower(): col for col in columns}
    for canonical, aliases in COLUMN_ALIASES.items():
        for alias in aliases:
            if alias in lower_cols:
                mapping[canonical] = lower_cols[alias]
                break
    return mapping


def guess_mapping(columns):
    return _normalize_columns(columns)


def columns_signature(columns):
    normalized = [str(col).strip().lower() for col in columns if str(col).strip()]
    normalized.sort()
    return "|".join(normalized)


def _is_ordinal_column(col_label):
    if not col_label:
        return False
    name = str(col_label).strip().lower()
    return name in {'no', '#', 'bənd', '№', 'no.', 'bənd.'}


def _detect_header_row(df_raw, max_rows=30):
    import pandas as pd

    best_candidate = None
    best_score = -1
    for idx in range(min(max_rows, len(df_raw))):
        row = df_raw.iloc[idx].tolist()
        cells = []
        for cell in row:
            if cell is None or (isinstance(cell, float) and pd.isna(cell)):
                cells.append('')
            else:
                cells.append(str(cell).strip())
        if not any(cells):
            continue
        mapping = _normalize_columns(cells)
        if len(mapping) >= 2:
            score = len(mapping) + (3 if 'name' in mapping else 0)
            if score > best_score:
                best_candidate = (idx, cells)
                best_score = score
                if 'name' in mapping and len(mapping) >= 3:
                    return idx, cells
    if best_candidate is not None:
        return best_candidate
    return None, None


def _extract_numeric(value):
    if value is None:
        return None
    if isinstance(value, Decimal):
        return value
    if isinstance(value, (int, float)):
        return Decimal(str(value))
    text = str(value)
    cleaned = re.sub(r'[^0-9,\\.\\-\\+\\s]', '', text).strip()
    if not cleaned or not re.search(r'\\d', cleaned):
        return None
    parsed = to_decimal(cleaned, None)
    return parsed


def _normalize_sku(value):
    if value is None:
        return ''
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        if value.is_integer():
            return str(int(value))
        return str(value)
    text = str(value).strip()
    if re.match(r'^\\d+[\\.,]0+$', text):
        text = re.sub(r'[\\.,]0+$', '', text)
    return text


def load_dataframe(uploaded_file, filename=None):
    try:
        import pandas as pd
    except ImportError as exc:
        raise ImproperlyConfigured('pandas is required for Excel/CSV import') from exc

    name = filename or getattr(uploaded_file, 'name', '')
    tables = []
    if name.lower().endswith('.csv'):
        try:
            df = pd.read_csv(uploaded_file)
            if len(_normalize_columns(df.columns)) < 2:
                raise ValueError('missing header')
            tables.append(('csv', df.fillna('')))
        except Exception:
            df_raw = pd.read_csv(uploaded_file, header=None)
            header_idx, header = _detect_header_row(df_raw)
            if header is not None:
                df = df_raw.iloc[header_idx + 1 :].copy()
                df.columns = header
                tables.append(('csv', df.fillna('')))
    else:
        sheets = pd.read_excel(uploaded_file, sheet_name=None, header=None)
        for sheet_name, df_raw in sheets.items():
            header_idx, header = _detect_header_row(df_raw)
            if header is None:
                continue
            df = df_raw.iloc[header_idx + 1 :].copy()
            df.columns = header
            df = df.dropna(how='all')
            tables.append((sheet_name, df.fillna('')))

    return tables


def import_products_from_dataframe(df, *, user=None, mode='ADJUST', default_location='Əsas Anbar', mapping=None):
    if mapping:
        col_map = {k: v for k, v in mapping.items() if v}
    else:
        col_map = _normalize_columns(df.columns)
    required = ['name']
    for req in required:
        if req not in col_map:
            raise ValueError(f"Missing required column: {req}")

    stats = {
        'created': 0,
        'updated': 0,
        'movements': 0,
        'errors': [],
    }

    for index, row in df.iterrows():
        try:
            # Skip empty rows (all mapped fields are blank)
            mapped_values = []
            for col in col_map.values():
                val = row[col] if col in row else None
                mapped_values.append(val)
            def _is_blank(v):
                if v is None:
                    return True
                if isinstance(v, str) and v.strip() == '':
                    return True
                try:
                    import pandas as pd
                    if pd.isna(v):
                        return True
                except Exception:
                    pass
                return False
            if mapped_values and all(_is_blank(v) for v in mapped_values):
                continue

            mapping_explicit = bool(mapping)
            raw_sku = _normalize_sku(row[col_map['sku']]) if 'sku' in col_map else ''
            if (not mapping_explicit) and 'sku' in col_map and _is_ordinal_column(col_map['sku']):
                raw_sku = ''
            name = str(row[col_map['name']]).strip()
            if not name:
                stats['errors'].append(f"Row {index + 2}: name is required")
                continue

            sku = raw_sku or name
            unit = str(row[col_map['unit']]).strip() if 'unit' in col_map else ''
            description = str(row[col_map['description']]).strip() if 'description' in col_map else ''
            price = row[col_map['price']] if 'price' in col_map else Decimal('0.00')
            category = str(row[col_map['category']]).strip() if 'category' in col_map else ''
            location_name = str(row[col_map['location']]).strip() if 'location' in col_map else default_location
            quantity = row[col_map['quantity']] if 'quantity' in col_map else ''

            if price != '' and price is not None:
                extracted_price = _extract_numeric(price)
                if extracted_price is not None:
                    price = extracted_price

            existing = Product.objects.filter(sku=sku).first() if sku else None
            if not existing and sku and sku != name:
                existing_by_name = Product.objects.filter(name__iexact=name).first()
                if existing_by_name and (not existing_by_name.sku or existing_by_name.sku == existing_by_name.name):
                    if not Product.objects.filter(sku=sku).exists():
                        existing = existing_by_name
                        existing.sku = sku
            if existing:
                existing.name = name
                existing.description = description or ''
                existing.unit = unit or ''
                existing.price = to_decimal(price, Decimal('0.00'))
                if category:
                    existing.category = get_or_create_category(category)
                existing.save()
                product = existing
                created = False
            else:
                product, created = upsert_product(
                    sku=sku,
                    name=name,
                    unit=unit,
                    price=price,
                    category_name=category or None,
                    description=description or '',
                )

            if created:
                stats['created'] += 1
            else:
                stats['updated'] += 1

            if quantity != '' and quantity is not None:
                extracted_qty = _extract_numeric(quantity)
                if extracted_qty is None:
                    stats['errors'].append(f"Row {index + 2}: quantity is invalid")
                    continue
                location = get_or_create_location(location_name)
                qty = to_decimal(extracted_qty)
                if mode == 'ADJUST':
                    _, movement = set_balance(
                        product=product,
                        location=location,
                        new_quantity=qty,
                        user=user,
                        note='Bulk import',
                    )
                else:
                    _, movement = apply_movement(
                        product=product,
                        location=location,
                        delta=qty,
                        movement_type=StockMovement.MovementType.IN,
                        user=user,
                        note='Bulk import',
                    )

                if movement:
                    stats['movements'] += 1
        except Exception as exc:
            stats['errors'].append(f"Row {index + 2}: {exc}")

    return stats
