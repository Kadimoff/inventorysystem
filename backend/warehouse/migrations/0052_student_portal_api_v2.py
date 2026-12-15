from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion
import warehouse.storage


def backfill_account_status(apps, schema_editor):
    Student = apps.get_model('warehouse', 'Student')
    RegistrationRequest = apps.get_model('warehouse', 'RegistrationRequest')
    approved_ids = RegistrationRequest.objects.filter(status='approved', student_id__isnull=False).values_list('student_id', flat=True)
    rejected_ids = RegistrationRequest.objects.filter(status='rejected', student_id__isnull=False).values_list('student_id', flat=True)
    Student.objects.filter(id__in=approved_ids).update(account_status='approved')
    Student.objects.filter(id__in=rejected_ids).exclude(id__in=approved_ids).update(account_status='rejected')
    Student.objects.filter(user_id__isnull=True).exclude(account_status='rejected').update(account_status='approved')


class Migration(migrations.Migration):
    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('warehouse', '0051_inventory_redesign_foundation'),
    ]

    operations = [
        migrations.CreateModel(
            name='PasswordResetChallenge',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('token_hash', models.CharField(max_length=64, unique=True)),
                ('expires_at', models.DateTimeField()),
                ('used_at', models.DateTimeField(blank=True, null=True)),
                ('requested_ip', models.GenericIPAddressField(blank=True, null=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('user', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='password_reset_challenges', to=settings.AUTH_USER_MODEL)),
            ],
            options={'ordering': ['-created_at']},
        ),
        migrations.AddField('notification', 'action_url', models.CharField(blank=True, max_length=300)),
        migrations.AddField('notification', 'notification_type', models.CharField(blank=True, db_index=True, max_length=60)),
        migrations.AddField('notification', 'read_at', models.DateTimeField(blank=True, null=True)),
        migrations.AddField('notification', 'recipient', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name='portal_notifications', to=settings.AUTH_USER_MODEL)),
        migrations.AddField('notification', 'title', models.CharField(blank=True, max_length=160)),
        migrations.AddField('productrequest', 'requested_duration', models.CharField(choices=[('short', 'Qısa müddət (1–4 həftə)'), ('semester', 'Tam semestr')], default='short', max_length=20)),
        migrations.AddField('productrequest', 'team', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='product_requests', to='warehouse.team')),
        migrations.AddField('programapplication', 'business_plan', models.FileField(blank=True, null=True, storage=warehouse.storage.PrivateMediaStorage(), upload_to='program-applications/business-plans/')),
        migrations.AddField('programapplication', 'draft_updated_at', models.DateTimeField(auto_now=True)),
        migrations.AddField('programapplication', 'executive_summary', models.TextField(blank=True)),
        migrations.AddField('programapplication', 'pitch_deck', models.FileField(blank=True, null=True, storage=warehouse.storage.PrivateMediaStorage(), upload_to='program-applications/pitch-decks/')),
        migrations.AddField('programapplication', 'submitted_at', models.DateTimeField(blank=True, null=True)),
        migrations.AddField('programapplication', 'video_url', models.URLField(blank=True)),
        migrations.AddField('student', 'account_status', models.CharField(choices=[('pending', 'Gözləyir'), ('approved', 'Təsdiqlənib'), ('rejected', 'Rədd edilib')], db_index=True, default='pending', max_length=20)),
        migrations.AddField('student', 'bio', models.TextField(blank=True)),
        migrations.AlterField('programapplication', 'motivation', models.TextField(blank=True)),
        migrations.AlterField('programapplication', 'status', models.CharField(choices=[('draft', 'Qaralama'), ('pending', 'Gözləyir'), ('approved', 'Təsdiqləndi'), ('rejected', 'Rədd edildi'), ('waitlisted', 'Gözləmə siyahısı'), ('withdrawn', 'Geri çəkilib')], default='draft', max_length=20)),
        migrations.AddIndex('notification', models.Index(fields=['recipient', 'is_read', 'created_at'], name='warehouse_n_recipie_ad7433_idx')),
        migrations.AddIndex('passwordresetchallenge', models.Index(fields=['user', 'created_at'], name='warehouse_p_user_id_ef15c7_idx')),
        migrations.AddIndex('passwordresetchallenge', models.Index(fields=['expires_at', 'used_at'], name='warehouse_p_expires_258441_idx')),
        migrations.RunPython(backfill_account_status, migrations.RunPython.noop),
    ]
