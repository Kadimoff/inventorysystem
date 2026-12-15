from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


def backfill_foundation(apps, schema_editor):
    Product = apps.get_model('warehouse', 'Product')
    Sequence = apps.get_model('warehouse', 'InventoryNumberSequence')
    Student = apps.get_model('warehouse', 'Student')
    Membership = apps.get_model('warehouse', 'TeamMembership')
    Idea = apps.get_model('warehouse', 'Idea')

    used = set()
    deferred = []
    for product in Product.objects.order_by('id').iterator():
        raw = (product.sku or '').strip()
        number = int(raw) if raw.isdigit() else 0
        if number > 0 and number not in used:
            product.inventory_number = number
            product.save(update_fields=['inventory_number'])
            used.add(number)
        else:
            deferred.append(product)

    next_number = 1
    for product in deferred:
        while next_number in used:
            next_number += 1
        product.inventory_number = next_number
        product.save(update_fields=['inventory_number'])
        used.add(next_number)

    Sequence.objects.update_or_create(pk=1, defaults={'next_value': (max(used) + 1) if used else 1})

    for student in Student.objects.exclude(team_id=None).prefetch_related('roles'):
        role = student.roles.order_by('name').first()
        Membership.objects.get_or_create(
            student_id=student.id,
            team_id=student.team_id,
            defaults={'role_id': role.id if role else None, 'is_primary': True, 'is_active': True},
        )

    status_map = {
        'NEW': 'DRAFT',
        'IN_PROGRESS': 'PROTOTYPE',
        'DONE': 'COMPLETED',
    }
    for old, new in status_map.items():
        Idea.objects.filter(status=old).update(status=new)


class Migration(migrations.Migration):
    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('warehouse', '0050_drop_legacy_yenihub_tables'),
    ]

    operations = [
        migrations.CreateModel(
            name='InventoryNumberSequence',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('next_value', models.PositiveBigIntegerField(default=1)),
            ],
        ),
        migrations.AddField(
            model_name='product',
            name='inventory_number',
            field=models.PositiveBigIntegerField(editable=False, null=True, unique=True),
        ),
        migrations.AddField(
            model_name='product',
            name='tracking_mode',
            field=models.CharField(choices=[('stock', 'Stok məhsulu'), ('device', 'Cihaz')], default='stock', max_length=12),
        ),
        migrations.AddField(model_name='team', name='contact_email', field=models.EmailField(blank=True, max_length=254)),
        migrations.AddField(model_name='team', name='development_stage', field=models.CharField(blank=True, max_length=80)),
        migrations.AddField(model_name='team', name='founded_at', field=models.DateField(blank=True, null=True)),
        migrations.AddField(model_name='team', name='industry', field=models.CharField(blank=True, max_length=160)),
        migrations.AddField(model_name='team', name='logo', field=models.ImageField(blank=True, null=True, upload_to='teams/')),
        migrations.AddField(model_name='team', name='tagline', field=models.CharField(blank=True, max_length=220)),
        migrations.AddField(model_name='team', name='website', field=models.URLField(blank=True)),
        migrations.AddField(model_name='student', name='group_number', field=models.CharField(blank=True, max_length=80)),
        migrations.AddField(model_name='student', name='specialty', field=models.CharField(blank=True, max_length=180)),
        migrations.AddField(model_name='idea', name='owner', field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='owned_ideas', to='warehouse.student')),
        migrations.AddField(model_name='idea', name='priority', field=models.PositiveSmallIntegerField(choices=[(1, 'Yüksək'), (2, 'Orta'), (3, 'Aşağı')], default=2)),
        migrations.AddField(model_name='idea', name='problem', field=models.TextField(blank=True)),
        migrations.AddField(model_name='idea', name='score', field=models.PositiveSmallIntegerField(default=0)),
        migrations.AddField(model_name='idea', name='solution', field=models.TextField(blank=True)),
        migrations.AddField(model_name='idea', name='target_audience', field=models.TextField(blank=True)),
        migrations.AddField(model_name='idea', name='value_proposition', field=models.TextField(blank=True)),
        migrations.AddField(model_name='incubationprogram', name='application_deadline', field=models.DateTimeField(blank=True, null=True)),
        migrations.AddField(model_name='incubationprogram', name='cover', field=models.ImageField(blank=True, null=True, upload_to='programs/')),
        migrations.AddField(model_name='incubationprogram', name='eligibility', field=models.TextField(blank=True)),
        migrations.AddField(model_name='incubationprogram', name='format', field=models.CharField(blank=True, max_length=80)),
        migrations.AddField(model_name='incubationprogram', name='location', field=models.CharField(blank=True, max_length=180)),
        migrations.AddField(model_name='incubationprogram', name='max_students', field=models.PositiveIntegerField(default=0, help_text='0 = limitsiz')),
        migrations.AddField(model_name='incubationprogram', name='summary', field=models.CharField(blank=True, max_length=320)),
        migrations.CreateModel(
            name='TeamMembership',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('responsibilities', models.TextField(blank=True)),
                ('is_primary', models.BooleanField(default=False)),
                ('is_active', models.BooleanField(default=True)),
                ('joined_at', models.DateField(blank=True, null=True)),
                ('left_at', models.DateField(blank=True, null=True)),
                ('role', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='memberships', to='warehouse.studentrole')),
                ('student', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='team_memberships', to='warehouse.student')),
                ('team', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='memberships', to='warehouse.team')),
            ],
            options={'ordering': ['-is_primary', 'student__full_name']},
        ),
        migrations.CreateModel(
            name='IdeaStageHistory',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('from_status', models.CharField(blank=True, max_length=20)),
                ('to_status', models.CharField(choices=[('DRAFT', 'Qaralama'), ('VALIDATION', 'Validasiya'), ('PROTOTYPE', 'Prototip'), ('PILOT', 'Pilot'), ('GROWTH', 'İnkişaf'), ('ON_HOLD', 'Gözləmədə'), ('COMPLETED', 'Tamamlandı')], max_length=20)),
                ('changed_at', models.DateTimeField(auto_now_add=True)),
                ('changed_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, to=settings.AUTH_USER_MODEL)),
                ('idea', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='stage_history', to='warehouse.idea')),
            ],
            options={'ordering': ['-changed_at']},
        ),
        migrations.CreateModel(
            name='ProgramApplication',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('motivation', models.TextField()),
                ('status', models.CharField(choices=[('pending', 'Gözləyir'), ('approved', 'Təsdiqləndi'), ('rejected', 'Rədd edildi'), ('waitlisted', 'Gözləmə siyahısı')], default='pending', max_length=20)),
                ('admin_note', models.TextField(blank=True)),
                ('applied_at', models.DateTimeField(auto_now_add=True)),
                ('reviewed_at', models.DateTimeField(blank=True, null=True)),
                ('program', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='applications', to='warehouse.incubationprogram')),
                ('reviewed_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='reviewed_program_applications', to=settings.AUTH_USER_MODEL)),
                ('student', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='program_applications', to='warehouse.student')),
                ('team', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='program_applications', to='warehouse.team')),
            ],
            options={'ordering': ['-applied_at']},
        ),
        migrations.AddConstraint(model_name='teammembership', constraint=models.UniqueConstraint(fields=('student', 'team'), name='unique_student_team_membership')),
        migrations.AddConstraint(model_name='teammembership', constraint=models.UniqueConstraint(condition=models.Q(('is_active', True), ('is_primary', True)), fields=('student',), name='unique_active_primary_team_per_student')),
        migrations.AddConstraint(model_name='programapplication', constraint=models.UniqueConstraint(fields=('program', 'student'), name='unique_program_student_application')),
        migrations.RunPython(backfill_foundation, migrations.RunPython.noop),
        migrations.AlterField(model_name='product', name='inventory_number', field=models.PositiveBigIntegerField(editable=False, unique=True)),
        migrations.AlterField(model_name='idea', name='status', field=models.CharField(choices=[('DRAFT', 'Qaralama'), ('VALIDATION', 'Validasiya'), ('PROTOTYPE', 'Prototip'), ('PILOT', 'Pilot'), ('GROWTH', 'İnkişaf'), ('ON_HOLD', 'Gözləmədə'), ('COMPLETED', 'Tamamlandı')], default='DRAFT', max_length=20)),
    ]
