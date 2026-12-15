from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ('warehouse', '0049_remove_social_matrix_profile_layers'),
    ]

    operations = [
        migrations.RunSQL(
            sql=[
                'DROP TABLE IF EXISTS warehouse_communityeventrsvp CASCADE',
                'DROP TABLE IF EXISTS warehouse_communityevent CASCADE',
                'DROP TABLE IF EXISTS warehouse_jobposting CASCADE',
                'DROP TABLE IF EXISTS warehouse_backuprecord CASCADE',
            ],
            reverse_sql=migrations.RunSQL.noop,
        ),
    ]
