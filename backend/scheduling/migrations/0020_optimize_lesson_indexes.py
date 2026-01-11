from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('scheduling', '0019_add_lesson_constraints'),
    ]

    operations = [
        migrations.RemoveIndex(
            model_name='lesson',
            name='scheduling__date_555ba9_idx',
        ),
        migrations.RemoveIndex(
            model_name='lesson',
            name='scheduling__teacher_69847a_idx',
        ),
        migrations.RemoveIndex(
            model_name='lesson',
            name='scheduling__student_8aac8c_idx',
        ),
        migrations.RemoveIndex(
            model_name='lesson',
            name='scheduling__subject_acb90c_idx',
        ),
        migrations.RemoveIndex(
            model_name='lesson',
            name='scheduling__status_a674e5_idx',
        ),
        migrations.RemoveIndex(
            model_name='lesson',
            name='scheduling__teacher_bbfd61_idx',
        ),
        migrations.RemoveIndex(
            model_name='lesson',
            name='scheduling__teacher_9f0f25_idx',
        ),
        migrations.RemoveIndex(
            model_name='lesson',
            name='scheduling__student_ddf12a_idx',
        ),
        migrations.AddIndex(
            model_name='lesson',
            index=models.Index(
                fields=('status', 'date'),
                name='scheduling__status__date_optimized_idx',
            ),
        ),
        migrations.AddIndex(
            model_name='lesson',
            index=models.Index(
                fields=('teacher', 'date'),
                name='scheduling__teacher__date_optimized_idx',
            ),
        ),
        migrations.AddIndex(
            model_name='lesson',
            index=models.Index(
                fields=('student', 'date'),
                name='scheduling__student__date_optimized_idx',
            ),
        ),
        migrations.AddIndex(
            model_name='lesson',
            index=models.Index(
                fields=('teacher', 'student', 'date'),
                name='scheduling__teacher__student__date_conflict_idx',
            ),
        ),
    ]
