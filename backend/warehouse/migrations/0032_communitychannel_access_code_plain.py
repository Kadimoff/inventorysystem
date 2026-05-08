from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('warehouse', '0031_newsitem_content_type_newsitem_event_date_and_more'),
    ]

    operations = [
        migrations.AddField(
            model_name='communitychannel',
            name='access_code_plain',
            field=models.CharField(blank=True, default='', max_length=64),
        ),
    ]
