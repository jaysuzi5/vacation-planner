import uuid
import django.db.models.deletion
import django.utils.timezone
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('planner', '0015_vacation_published'),
    ]

    operations = [
        migrations.CreateModel(
            name='VacationSummary',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('content', models.TextField(blank=True)),
                ('published_token', models.UUIDField(blank=True, default=None, null=True, unique=True)),
                ('published_html', models.TextField(blank=True)),
                ('published_at', models.DateTimeField(blank=True, null=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('vacation', models.OneToOneField(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name='summary',
                    to='planner.vacation',
                )),
            ],
        ),
    ]
