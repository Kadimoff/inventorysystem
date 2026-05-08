from django.db import migrations


def seed_xeber_category(apps, schema_editor):
    NewsCategory = apps.get_model('warehouse', 'NewsCategory')
    existing = NewsCategory.objects.filter(slug='xeber').first()
    if existing:
        if not existing.name:
            existing.name = 'Xəbər'
            existing.save(update_fields=['name'])
        return
    by_name = NewsCategory.objects.filter(name__iexact='Xəbər').first()
    if by_name:
        if not by_name.slug:
            by_name.slug = 'xeber'
            by_name.save(update_fields=['slug'])
        return
    NewsCategory.objects.create(name='Xəbər', slug='xeber', color_hex='#14B8A6')


def noop_reverse(apps, schema_editor):
    return


class Migration(migrations.Migration):

    dependencies = [
        ('warehouse', '0032_communitychannel_access_code_plain'),
    ]

    operations = [
        migrations.RunPython(seed_xeber_category, noop_reverse),
    ]
