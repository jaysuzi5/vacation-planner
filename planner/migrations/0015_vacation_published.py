import uuid
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('planner', '0014_tripvideo_siteconfig'),
    ]

    operations = [
        migrations.AddField(
            model_name='vacation',
            name='published_token',
            field=models.UUIDField(blank=True, default=None, null=True, unique=True),
        ),
        migrations.AddField(
            model_name='vacation',
            name='published_html',
            field=models.TextField(blank=True, default=''),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name='vacation',
            name='published_at',
            field=models.DateTimeField(blank=True, null=True),
        ),
    ]
