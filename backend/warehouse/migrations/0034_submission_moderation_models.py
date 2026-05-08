from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('warehouse', '0033_seed_news_category_xeber'),
    ]

    operations = [
        migrations.CreateModel(
            name='ModerationQueueItem',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('target_type', models.CharField(choices=[('student_submission', 'Student Submission'), ('community_report', 'Community Report')], max_length=30)),
                ('target_id', models.PositiveBigIntegerField()),
                ('status', models.CharField(choices=[('pending', 'Gözləyir'), ('approved', 'Təsdiqləndi'), ('rejected', 'Rədd edildi')], default='pending', max_length=16)),
                ('priority', models.PositiveSmallIntegerField(default=50)),
                ('reason_code', models.CharField(blank=True, max_length=40)),
                ('reason_text', models.TextField(blank=True)),
                ('resolved_at', models.DateTimeField(blank=True, null=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('assignee', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='moderation_queue_assigned', to=settings.AUTH_USER_MODEL)),
                ('reported_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='moderation_queue_reported', to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'ordering': ['-priority', 'created_at'],
                'indexes': [models.Index(fields=['status', 'priority', 'created_at'], name='warehouse_m_status_cdd521_idx'), models.Index(fields=['target_type', 'target_id'], name='warehouse_m_target__6fce58_idx'), models.Index(fields=['assignee', 'status', 'created_at'], name='warehouse_m_assigne_14f8db_idx')],
            },
        ),
        migrations.CreateModel(
            name='StudentSubmission',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('submission_type', models.CharField(choices=[('news', 'Xəbər'), ('event', 'Tədbir'), ('resource', 'Resurs'), ('help', 'Kömək')], default='news', max_length=16)),
                ('title', models.CharField(max_length=220)),
                ('summary', models.CharField(blank=True, max_length=320)),
                ('content', models.TextField(blank=True)),
                ('category_name', models.CharField(blank=True, max_length=120)),
                ('cover', models.ImageField(blank=True, null=True, upload_to='submissions/')),
                ('status', models.CharField(choices=[('pending', 'Gözləyir'), ('approved', 'Təsdiqləndi'), ('rejected', 'Rədd edildi')], default='pending', max_length=16)),
                ('moderation_note', models.TextField(blank=True)),
                ('moderated_at', models.DateTimeField(blank=True, null=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('moderated_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='moderated_submissions', to=settings.AUTH_USER_MODEL)),
                ('submitted_by', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='student_submissions', to=settings.AUTH_USER_MODEL)),
                ('submitted_student', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='submissions', to='warehouse.student')),
            ],
            options={
                'ordering': ['-created_at'],
                'indexes': [models.Index(fields=['status', 'created_at'], name='warehouse_s_status_21f8cd_idx'), models.Index(fields=['submitted_by', 'status', 'created_at'], name='warehouse_s_submitt_7074be_idx'), models.Index(fields=['submission_type', 'status', 'created_at'], name='warehouse_s_submiss_d8737e_idx')],
            },
        ),
        migrations.CreateModel(
            name='ModerationActionLog',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('action', models.CharField(max_length=40)),
                ('from_status', models.CharField(blank=True, max_length=16)),
                ('to_status', models.CharField(blank=True, max_length=16)),
                ('reason_text', models.TextField(blank=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('actor', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='moderation_actions', to=settings.AUTH_USER_MODEL)),
                ('queue_item', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='actions', to='warehouse.moderationqueueitem')),
            ],
            options={
                'ordering': ['-created_at'],
                'indexes': [models.Index(fields=['queue_item', 'created_at'], name='warehouse_m_queue_i_9be54c_idx'), models.Index(fields=['actor', 'created_at'], name='warehouse_m_actor_i_8a313a_idx'), models.Index(fields=['action', 'created_at'], name='warehouse_m_action_8868fc_idx')],
            },
        ),
        migrations.CreateModel(
            name='CommunityReport',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('category', models.CharField(choices=[('spam', 'Spam'), ('harassment', 'Təhqir'), ('illegal', 'Qanunsuz məzmun'), ('offtopic', 'Mövzudan kənar'), ('other', 'Digər')], default='other', max_length=20)),
                ('reason_text', models.CharField(blank=True, max_length=320)),
                ('status', models.CharField(choices=[('open', 'Açıq'), ('resolved', 'Həll edildi'), ('ignored', 'Nəzərə alınmadı')], default='open', max_length=16)),
                ('resolved_at', models.DateTimeField(blank=True, null=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('post', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='reports', to='warehouse.communitypost')),
                ('reporter', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='community_reports', to=settings.AUTH_USER_MODEL)),
                ('resolved_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='resolved_community_reports', to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'ordering': ['-created_at'],
                'indexes': [models.Index(fields=['status', 'created_at'], name='warehouse_c_status_11f8db_idx'), models.Index(fields=['post', 'created_at'], name='warehouse_c_post_id_299d75_idx'), models.Index(fields=['reporter', 'created_at'], name='warehouse_c_reporte_1e57bb_idx')],
            },
        ),
        migrations.AddConstraint(
            model_name='communityreport',
            constraint=models.UniqueConstraint(fields=('reporter', 'post'), name='unique_reporter_post_report'),
        ),
    ]
