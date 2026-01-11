from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0028_data_fix_orphaned_states'),
    ]

    operations = [
        migrations.AddIndex(
            model_name='user',
            index=models.Index(
                fields=['role'],
                name='accounts_user_role_idx',
            ),
        ),
        migrations.AddIndex(
            model_name='user',
            index=models.Index(
                fields=['email'],
                name='accounts_user_email_idx',
            ),
        ),
        migrations.AddIndex(
            model_name='studentprofile',
            index=models.Index(
                fields=['grade'],
                name='accounts_studentprofile_grade_idx',
            ),
        ),
    ]
