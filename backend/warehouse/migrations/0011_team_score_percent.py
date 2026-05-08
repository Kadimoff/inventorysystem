from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('warehouse', '0010_apiidempotencykey_and_more'),
    ]

    operations = [
        migrations.AddField(
            model_name='team',
            name='score_percent',
            field=models.PositiveSmallIntegerField(
                choices=[(0, '0%'), (25, '25%'), (50, '50%'), (75, '75%'), (100, '100%')],
                default=0,
            ),
        ),
    ]
