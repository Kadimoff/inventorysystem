"""The two spaces of the SRS, each tied to the inventory location that holds its equipment.

AİM (location) = ADNSU–AİM İnnovasiya Mərkəzi, SABAH.city (location) = Prototip Dizayn Lab,
as the owner decided on 2026-12-18. Existing rows are left alone, so re-running is a no-op.
"""

from django.db import migrations


CENTERS = [
    {
        'slug': 'aim',
        'name': 'ADNSU–AİM İnnovasiya Mərkəzi',
        'short_name': 'AİM Mərkəzi',
        'location': 'AİM',
        'sort_order': 1,
    },
    {
        'slug': 'prototip-lab',
        'name': 'Prototip Dizayn Lab',
        'short_name': 'Prototip Lab',
        'location': 'SABAH.city',
        'sort_order': 2,
    },
]


def seed(apps, schema_editor):
    Center = apps.get_model('warehouse', 'Center')
    Location = apps.get_model('warehouse', 'Location')
    for row in CENTERS:
        if Center.objects.filter(slug=row['slug']).exists():
            continue
        location, _ = Location.objects.get_or_create(name=row['location'])
        if Center.objects.filter(location=location).exists():
            location = None
        Center.objects.create(
            slug=row['slug'],
            name=row['name'],
            short_name=row['short_name'],
            location=location,
            sort_order=row['sort_order'],
        )


class Migration(migrations.Migration):

    dependencies = [
        ('warehouse', '0054_innovation_reservations'),
    ]

    operations = [
        migrations.RunPython(seed, migrations.RunPython.noop),
    ]
