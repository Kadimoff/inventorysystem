from io import BytesIO

from django.contrib.auth import get_user_model
from django.test import TestCase
from openpyxl import Workbook

from warehouse.importers import Table, import_products_from_dataframe, load_dataframe
from warehouse.models import InventoryBalance, Product


class ImportersTests(TestCase):
    def test_load_dataframe_accepts_equipment_headers_and_detects_sheet(self):
        book = Workbook()
        sheet = book.active
        sheet.title = 'Sheet1'
        for row in (
            ['Sıra', 'Avadanlığın adı', 'Avadanlığın təsviri', 'Ölçü vahidi', 'Miqdarı'],
            [1, 'Tranzistor', 'BS170', 'ədəd', 12],
            [2, 'Dinamik', '2.25 speaker', 'ədəd', 60],
        ):
            sheet.append(row)
        content = BytesIO()
        book.save(content)
        content.seek(0)

        tables = load_dataframe(content, filename='inventory.xlsx')

        self.assertEqual(len(tables), 1)
        sheet_name, parsed_df = tables[0]
        self.assertEqual(sheet_name, 'Sheet1')
        self.assertEqual(
            list(parsed_df.columns),
            ['Sıra', 'Avadanlığın adı', 'Avadanlığın təsviri', 'Ölçü vahidi', 'Miqdarı'],
        )
        first_row = next(parsed_df.iterrows())[1]
        self.assertEqual(first_row['Avadanlığın təsviri'], 'BS170')

    def test_import_products_uses_selected_minimal_mapping(self):
        user = get_user_model().objects.create_user(username='importer', password='secret123')
        df = Table(
            ['Sıra', 'Avadanlığın adı', 'Avadanlığın təsviri', 'Ölçü vahidi', 'Miqdarı'],
            [[1, 'Tranzistor', 'BS170', 'ədəd', 12]],
            [2],
        )

        stats = import_products_from_dataframe(
            df,
            user=user,
            default_location='Əsas Anbar',
            mapping={
                'sku': 'Sıra',
                'name': 'Avadanlığın adı',
                'description': 'Avadanlığın təsviri',
                'unit': 'Ölçü vahidi',
                'quantity': 'Miqdarı',
            },
        )

        product = Product.objects.get()
        balance = InventoryBalance.objects.get(product=product)

        self.assertEqual(stats['created'], 1)
        self.assertEqual(stats['updated'], 0)
        self.assertEqual(stats['movements'], 1)
        self.assertEqual(product.sku, '1')
        self.assertEqual(product.name, 'Tranzistor')
        self.assertEqual(product.description, 'BS170')
        self.assertEqual(product.unit, 'ədəd')
        self.assertEqual(str(product.price), '0.00')
        self.assertEqual(str(balance.quantity), '12.000')
