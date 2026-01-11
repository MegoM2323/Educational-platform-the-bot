# Generated migration for UserProfileArchive model

from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0020_alter_studentprofile_parent'),
    ]

    operations = [
        migrations.CreateModel(
            name='UserProfileArchive',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('old_role', models.CharField(
                    choices=[
                        ('student', 'Студент'),
                        ('teacher', 'Преподаватель'),
                        ('tutor', 'Тьютор'),
                        ('parent', 'Родитель'),
                        ('admin', 'Администратор'),
                    ],
                    max_length=20,
                    verbose_name='Старая роль'
                )),
                ('archived_data', models.JSONField(default=dict, verbose_name='Архивированные данные профиля')),
                ('archived_at', models.DateTimeField(auto_now_add=True, verbose_name='Дата архивирования')),
                ('user', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='profile_archives', to='accounts.user', verbose_name='Пользователь')),
            ],
            options={
                'verbose_name': 'Архив профиля пользователя',
                'verbose_name_plural': 'Архивы профилей пользователей',
                'ordering': ['-archived_at'],
            },
        ),
        migrations.AddIndex(
            model_name='userprofilearchive',
            index=models.Index(fields=['user', '-archived_at'], name='accounts_use_user_id_a_idx'),
        ),
        migrations.AddIndex(
            model_name='userprofilearchive',
            index=models.Index(fields=['old_role', '-archived_at'], name='accounts_use_old_rol_a_idx'),
        ),
    ]
