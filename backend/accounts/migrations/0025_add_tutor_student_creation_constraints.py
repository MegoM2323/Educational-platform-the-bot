from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0024_fix_orphaned_parent_profiles"),
    ]

    operations = [
        migrations.AddConstraint(
            model_name="tutorstudentcreation",
            constraint=models.UniqueConstraint(
                fields=("tutor", "student"),
                name="unique_tutor_student_creation",
            ),
        ),
    ]
