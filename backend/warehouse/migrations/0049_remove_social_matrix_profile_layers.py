from django.db import migrations


REMOVED_PERMISSION_KEYS = (
    'web.matrix_messages',
    'web.community_profiles',
)


def delete_removed_permission_rules(apps, schema_editor):
    RolePermissionRule = apps.get_model('warehouse', 'RolePermissionRule')
    RolePermissionRule.objects.filter(permission_key__in=REMOVED_PERMISSION_KEYS).delete()


class Migration(migrations.Migration):
    dependencies = [
        ('warehouse', '0048_yenihub_reactions'),
    ]

    operations = [
        migrations.RunPython(delete_removed_permission_rules, migrations.RunPython.noop),
        migrations.DeleteModel(name='CommunityPostReaction'),
        migrations.DeleteModel(name='CommunityPostSave'),
        migrations.DeleteModel(name='CommunityMentionNotification'),
        migrations.DeleteModel(name='CommunityReport'),
        migrations.DeleteModel(name='ModerationActionLog'),
        migrations.DeleteModel(name='ModerationQueueItem'),
        migrations.DeleteModel(name='StudentSubmission'),
        migrations.DeleteModel(name='CommunityDirectMessage'),
        migrations.DeleteModel(name='CommunityPost'),
        migrations.DeleteModel(name='CommunityChannel'),
        migrations.DeleteModel(name='MatrixDirectConversation'),
        migrations.DeleteModel(name='MatrixWorkspaceMembership'),
        migrations.DeleteModel(name='MatrixWorkspaceArchiveEntry'),
        migrations.DeleteModel(name='MatrixWorkspaceRoom'),
        migrations.RemoveField(model_name='student', name='availability_status'),
        migrations.RemoveField(model_name='student', name='bio'),
        migrations.RemoveField(model_name='student', name='github_url'),
        migrations.RemoveField(model_name='student', name='interest_tags'),
        migrations.RemoveField(model_name='student', name='is_verified_profile'),
        migrations.RemoveField(model_name='student', name='linkedin_url'),
        migrations.RemoveField(model_name='student', name='location'),
        migrations.RemoveField(model_name='student', name='looking_for_role'),
        migrations.RemoveField(model_name='student', name='profile_embedding'),
        migrations.RemoveField(model_name='student', name='profile_embedding_updated_at'),
        migrations.RemoveField(model_name='student', name='profile_visibility'),
        migrations.RemoveField(model_name='student', name='website_url'),
    ]
