from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('materials', '0009_bulkassignmentauditlog_generatedfile_and_more'),
    ]

    operations = [
        migrations.AddIndex(
            model_name='subjectenrollment',
            index=models.Index(
                fields=['teacher', 'status'],
                name='materials_subjectenrollment_teacher_status_idx',
            ),
        ),
    ]
