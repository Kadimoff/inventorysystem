from __future__ import annotations

import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from graphql import get_introspection_query, graphql_sync, print_schema

from warehouse.graphql.schema import schema


class Command(BaseCommand):
    help = 'Export GraphQL schema to SDL and introspection JSON files.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--out-sdl',
            default='docs/graphql/schema.graphql',
            help='Output path for SDL schema file.',
        )
        parser.add_argument(
            '--out-json',
            default='docs/graphql/schema.introspection.json',
            help='Output path for introspection JSON file.',
        )
        parser.add_argument(
            '--no-json',
            action='store_true',
            help='Skip writing introspection JSON file.',
        )

    def handle(self, *args, **options):
        out_sdl = Path(options['out_sdl']).expanduser()
        out_json = Path(options['out_json']).expanduser()
        no_json = bool(options.get('no_json'))

        out_sdl.parent.mkdir(parents=True, exist_ok=True)
        out_sdl.write_text(print_schema(schema._schema), encoding='utf-8')
        self.stdout.write(self.style.SUCCESS(f'SDL exported: {out_sdl}'))

        if no_json:
            return

        out_json.parent.mkdir(parents=True, exist_ok=True)
        result = graphql_sync(
            schema._schema,
            get_introspection_query(descriptions=True),
        )
        if result.errors:
            messages = '; '.join(str(err) for err in result.errors)
            raise CommandError(f'Introspection export failed: {messages}')
        out_json.write_text(
            json.dumps(result.data or {}, ensure_ascii=False, indent=2),
            encoding='utf-8',
        )
        self.stdout.write(self.style.SUCCESS(f'Introspection exported: {out_json}'))

