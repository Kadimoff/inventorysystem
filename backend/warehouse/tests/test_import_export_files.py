"""Spreadsheet import and export, as files (T-20).

Written against the pandas implementation first and kept when pandas was
replaced by openpyxl + csv, so both sides read and write the same files.
Inputs are built with openpyxl and plain CSV text: no pandas in the tests.
"""

from datetime import timedelta
from decimal import Decimal
from io import BytesIO

from django.contrib.auth.models import Group, User
from django.test import TestCase, override_settings
from django.utils import timezone
from openpyxl import Workbook, load_workbook

from warehouse.importers import import_products_from_dataframe, load_dataframe
from warehouse.models import InventoryBalance, Location, MovementArchive, Product, StockMovement
from warehouse.services import set_balance


def xlsx(sheets):
    """``{sheet name: [row, ...]}`` → an uploaded-file-like BytesIO."""
    book = Workbook()
    book.remove(book.active)
    for name, rows in sheets.items():
        sheet = book.create_sheet(name)
        for row in rows:
            sheet.append(row)
    buffer = BytesIO()
    book.save(buffer)
    buffer.seek(0)
    return buffer


def csv_file(text):
    return BytesIO(text.encode('utf-8'))


def read_xlsx(content):
    book = load_workbook(BytesIO(content))
    return {name: [list(row) for row in book[name].iter_rows(values_only=True)] for name in book.sheetnames}


class LoadTablesTests(TestCase):
    def test_header_is_found_below_a_title_and_empty_rows_are_dropped(self):
        upload = xlsx({
            'Anbar': [
                ['ASOIU Startap — inventar siyahısı'],
                [],
                ['Sıra', 'Avadanlığın adı', 'Ölçü vahidi', 'Miqdarı', 'Vahidin qiyməti'],
                [1, 'Tranzistor', 'ədəd', 12, 0.5],
                [None, None, None, None, None],
                [2, 'Dinamik', 'ədəd', 60, '2,25'],
            ],
            'Qeydlər': [['heç bir başlıq yoxdur'], ['sadəcə mətn']],
        })
        tables = load_dataframe(upload, filename='anbar.xlsx')
        self.assertEqual([name for name, _ in tables], ['Anbar'])
        table = tables[0][1]
        self.assertEqual(list(table.columns), ['Sıra', 'Avadanlığın adı', 'Ölçü vahidi', 'Miqdarı', 'Vahidin qiyməti'])
        rows = [row for _, row in table.iterrows()]
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[1]['Avadanlığın adı'], 'Dinamik')

    def test_csv_with_header_on_top(self):
        tables = load_dataframe(csv_file('sku,name,unit,quantity\nA-1,Arduino,ədəd,4\nA-2,Kabel,m,\n'), filename='x.csv')
        self.assertEqual(len(tables), 1)
        name, table = tables[0]
        self.assertEqual(name, 'csv')
        self.assertEqual(list(table.columns), ['sku', 'name', 'unit', 'quantity'])
        self.assertEqual(len(list(table.iterrows())), 2)

    def test_csv_with_a_preamble(self):
        text = 'Hesabat 2026\n\nkod,məhsulun adı,miqdar\nB-1,Lehim,3\n'
        tables = load_dataframe(csv_file(text), filename='y.csv')
        table = tables[0][1]
        self.assertEqual(list(table.columns)[:3], ['kod', 'məhsulun adı', 'miqdar'])
        rows = [row for _, row in table.iterrows()]
        self.assertEqual(len(rows), 1)
        self.assertEqual(str(rows[0]['məhsulun adı']).strip(), 'Lehim')


class ImportProductsTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('importer', password='x')

    def _import(self, upload, filename, **kwargs):
        name, table = load_dataframe(upload, filename=filename)[0]
        return import_products_from_dataframe(table, user=self.user, **kwargs)

    def test_xlsx_import_creates_products_and_sets_stock(self):
        upload = xlsx({'S': [
            ['sku', 'name', 'unit', 'price', 'quantity', 'location'],
            [1001, 'Arduino Uno', 'ədəd', 12.5, 4, 'Lab Anbar'],
            ['X-2', 'Kabel', 'm', '3,40', '10 m', ''],
        ]})
        stats = self._import(upload, 'p.xlsx')
        self.assertEqual((stats['created'], stats['updated'], stats['movements']), (2, 0, 2), stats['errors'])
        arduino = Product.objects.get(sku='1001')  # a numeric cell does not become "1001.0"
        self.assertEqual(arduino.price, Decimal('12.50'))
        self.assertEqual(
            InventoryBalance.objects.get(product=arduino, location__name='Lab Anbar').quantity, Decimal('4'),
        )
        self.assertEqual(InventoryBalance.objects.get(product__sku='X-2').quantity, Decimal('10'))

    def test_csv_import_reimport_updates_instead_of_duplicating(self):
        text = 'sku,name,unit,quantity\nA-1,Arduino,ədəd,4\n'
        self._import(csv_file(text), 'a.csv')
        stats = self._import(csv_file('sku,name,unit,quantity\nA-1,Arduino Mega,ədəd,6\n'), 'a.csv')
        self.assertEqual((stats['created'], stats['updated']), (0, 1))
        product = Product.objects.get()
        self.assertEqual(product.name, 'Arduino Mega')
        self.assertEqual(InventoryBalance.objects.get(product=product).quantity, Decimal('6'))

    def test_bad_rows_are_reported_and_the_rest_imported(self):
        text = 'sku,name,quantity\nA-1,,2\nA-2,Lehim,çox\nA-3,Kabel,5\n'
        stats = self._import(csv_file(text), 'bad.csv')
        self.assertEqual(Product.objects.filter(sku='A-3').count(), 1)
        self.assertEqual(len(stats['errors']), 2, stats['errors'])
        self.assertIn('name is required', stats['errors'][0])
        self.assertIn('quantity is invalid', stats['errors'][1])


class ImportPageTests(TestCase):
    """The operator import page end to end: upload → preview → import."""

    def setUp(self):
        import shutil
        import tempfile
        from pathlib import Path

        self.tmp = Path(tempfile.mkdtemp(prefix='import-test-'))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.client.force_login(User.objects.create_superuser('import-root', 'root@example.test', 'x'))

    def test_upload_preview_then_import(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        upload = SimpleUploadedFile('mallar.csv', 'sku,name,unit,quantity\nC-1,Lehim,ədəd,7\n'.encode('utf-8'))
        with self.settings(IMPORT_TMP_DIR=self.tmp):
            preview = self.client.post('/operations/', {'stage': 'preview', 'file': upload})
            self.assertEqual(preview.status_code, 200)
            data = preview.context['preview']
            self.assertIsNone(preview.context['preview_error'])
            self.assertEqual(data['columns'], ['sku', 'name', 'unit', 'quantity'])
            self.assertEqual(data['rows'], [['C-1', 'Lehim', 'ədəd', '7']])
            done = self.client.post('/operations/', {
                'stage': 'import', 'file_id': data['file_id'], 'file_name': 'mallar.csv', 'sheet_name': 'csv',
                'default_location': 'Əsas Anbar', 'map_sku': 'sku', 'map_name': 'name', 'map_unit': 'unit',
                'map_quantity': 'quantity',
            })
        self.assertIn(done.status_code, (200, 302))
        self.assertEqual(InventoryBalance.objects.get(product__sku='C-1').quantity, Decimal('7'))

    def test_old_xls_gets_a_clear_message(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        with self.settings(IMPORT_TMP_DIR=self.tmp):
            response = self.client.post('/operations/', {
                'stage': 'preview', 'file': SimpleUploadedFile('kohne.xls', b'\xd0\xcf\x11\xe0'),
            })
        self.assertIn('.xls', response.context['preview_error'])


class ExportFilesTests(TestCase):
    def setUp(self):
        self.root = User.objects.create_superuser('export-root', 'root@example.test', 'x')
        self.client.force_login(self.root)
        self.location = Location.objects.create(name='Əsas Anbar')
        self.product = Product.objects.create(sku='E-1', name='Osiloskop', unit='ədəd', price=Decimal('250.00'))
        set_balance(product=self.product, location=self.location, new_quantity=Decimal('3'), user=self.root)
        Product.objects.create(sku='E-2', name='Stoksuz', unit='ədəd', price=Decimal('1.00'))

    def test_products_export(self):
        response = self.client.get('/operations/export/')
        self.assertEqual(response.status_code, 200)
        rows = read_xlsx(response.content)['products']
        self.assertEqual(rows[0], ['sku', 'name', 'unit', 'price', 'category', 'location', 'quantity'])
        self.assertIn(['E-1', 'Osiloskop', 'ədəd', 250, None, 'Əsas Anbar', 3], rows)
        self.assertEqual(rows[-1][:2], ['E-2', 'Stoksuz'])

    def test_template_export(self):
        response = self.client.get('/operations/template/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(read_xlsx(response.content)['template'], [['sku', 'name', 'unit', 'quantity']])

    def test_extract_export(self):
        response = self.client.get('/extract/export/', {'format': 'xlsx'})
        self.assertEqual(response.status_code, 200)
        rows = read_xlsx(response.content)['extract']
        self.assertEqual(rows[0][:2], ['#', 'Məhsul'])
        self.assertIn('YEKUN', [row[1] for row in rows])

    def test_movement_archive(self):
        with self.settings(ARCHIVE_DIR=self._tmpdir()):
            StockMovement.objects.update(created_at=timezone.now() - timedelta(days=1))
            response = self.client.post('/operations/archive/', {'range': 'all'})
            self.assertIn('archive=success', response.url)
            archive = MovementArchive.objects.get()
            with open(archive.file_path, 'rb') as handle:
                rows = read_xlsx(handle.read())['movements']
        self.assertEqual(rows[0], ['created_at', 'product', 'sku', 'location', 'movement_type', 'quantity', 'note', 'user'])
        self.assertEqual(rows[1][1:3], ['Osiloskop', 'E-1'])
        self.assertFalse(StockMovement.objects.exists())

    def _tmpdir(self):
        import shutil
        import tempfile
        from pathlib import Path

        path = Path(tempfile.mkdtemp(prefix='archive-test-'))
        self.addCleanup(shutil.rmtree, path, True)
        return path
