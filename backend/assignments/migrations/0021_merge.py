# Generated merge migration to resolve conflicting branches

from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("assignments", "0012_plagiarism_detection"),
        ("assignments", "0020_submissionfeedback_and_more"),
    ]

    operations = []
