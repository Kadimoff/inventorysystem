from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('warehouse', '0012_team_category_color_active'),
    ]

    operations = [
        migrations.AddField(
            model_name='idea',
            name='tags',
            field=models.CharField(blank=True, max_length=255),
        ),
    ]
