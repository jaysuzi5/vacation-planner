from django.db import migrations
import datetime


def forwards(apps, schema_editor):
    VacationSavings = apps.get_model('planner', 'VacationSavings')
    SavingsContributionRange = apps.get_model('planner', 'SavingsContributionRange')
    today = datetime.date.today()
    for savings in VacationSavings.objects.filter(monthly_contribution__isnull=False):
        SavingsContributionRange.objects.create(
            savings=savings,
            start_date=today,
            end_date=None,
            amount=savings.monthly_contribution,
        )


class Migration(migrations.Migration):
    dependencies = [
        ('planner', '0019_savings_contribution_ranges'),
    ]

    operations = [
        migrations.RunPython(forwards, migrations.RunPython.noop),
    ]
