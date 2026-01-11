# Generated migration for adding DB constraints to Lesson model

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('scheduling', '0018_lessonhistory'),
    ]

    operations = [
        migrations.AddConstraint(
            model_name='lesson',
            constraint=models.CheckConstraint(
                condition=models.Q(start_time__lt=models.F('end_time')) | models.Q(start_time__gt=models.F('end_time')),
                name='check_start_not_equal_end_time',
                violation_error_message='Start time and end time cannot be equal. Midnight crossing is allowed (e.g., 23:00 to 01:00).'
            ),
        ),
    ]
