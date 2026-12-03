from django.db import migrations, models
from django.core.validators import MaxValueValidator, MinValueValidator


class Migration(migrations.Migration):

    dependencies = [
        ("banking", "0006_notification"),
    ]

    operations = [
        migrations.AddField(
            model_name="loanapplication",
            name="term_months",
            field=models.PositiveIntegerField(default=12, validators=[MinValueValidator(1), MaxValueValidator(360)]),
        ),
        migrations.AddField(
            model_name="loanapplication",
            name="requirements_document",
            field=models.FileField(blank=True, null=True, upload_to="loan_requirements/"),
        ),
    ]
