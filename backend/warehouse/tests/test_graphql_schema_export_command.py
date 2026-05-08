import json
from pathlib import Path
from tempfile import TemporaryDirectory

from django.core.management import call_command
from django.test import SimpleTestCase


class GraphqlSchemaExportCommandTests(SimpleTestCase):
    def test_export_graphql_schema_writes_sdl_and_json(self):
        with TemporaryDirectory() as tmp:
            sdl_path = Path(tmp) / 'schema.graphql'
            json_path = Path(tmp) / 'schema.introspection.json'

            call_command(
                'export_graphql_schema',
                '--out-sdl',
                str(sdl_path),
                '--out-json',
                str(json_path),
            )

            self.assertTrue(sdl_path.exists())
            self.assertTrue(json_path.exists())

            sdl_content = sdl_path.read_text(encoding='utf-8')
            self.assertIn('type Query', sdl_content)
            self.assertIn('createHandover', sdl_content)

            json_content = json.loads(json_path.read_text(encoding='utf-8'))
            self.assertIn('__schema', json_content)

