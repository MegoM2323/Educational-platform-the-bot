# Generated migration for Telegram token rotation security improvements

from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0029_add_indexes'),
    ]

    operations = [
        # Add is_expired field to track token rotation
        migrations.AddField(
            model_name='telegramLinktoken',
            name='is_expired',
            field=models.BooleanField(db_index=True, default=False, verbose_name='Токен истечен (ротирован)'),
        ),

        # Add rotated_from field to track rotation history
        migrations.AddField(
            model_name='telegramLinktoken',
            name='rotated_from',
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name='rotated_to',
                to='accounts.telegramLinktoken',
                verbose_name='Ротирован из токена'
            ),
        ),

        # Add indexes for performance
        migrations.AddIndex(
            model_name='telegramLinktoken',
            index=models.Index(fields=['user', '-created_at'], name='accounts_te_user_created_idx'),
        ),
        migrations.AddIndex(
            model_name='telegramLinktoken',
            index=models.Index(fields=['is_used', '-created_at'], name='accounts_te_used_created_idx'),
        ),
        migrations.AddIndex(
            model_name='telegramLinktoken',
            index=models.Index(fields=['is_expired', '-created_at'], name='accounts_te_expired_created_idx'),
        ),
    ]
