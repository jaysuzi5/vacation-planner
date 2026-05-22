import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('planner', '0013_dayphoto_comment'),
    ]

    operations = [
        migrations.CreateModel(
            name='SiteConfig',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('max_video_upload_mb', models.PositiveIntegerField(
                    default=200,
                    help_text='Maximum video upload size in megabytes.',
                )),
            ],
            options={
                'verbose_name': 'Site Configuration',
                'verbose_name_plural': 'Site Configuration',
            },
        ),
        migrations.CreateModel(
            name='TripVideo',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('video', models.FileField(upload_to='videos/%Y/%m/')),
                ('caption', models.CharField(blank=True, max_length=300)),
                ('comment', models.TextField(blank=True)),
                ('uploaded_at', models.DateTimeField(auto_now_add=True)),
                ('vacation', models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name='videos',
                    to='planner.vacation',
                )),
                ('day', models.ForeignKey(
                    blank=True,
                    null=True,
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name='day_videos',
                    to='planner.day',
                )),
                ('categories', models.ManyToManyField(
                    blank=True,
                    related_name='videos',
                    to='planner.photocategory',
                )),
            ],
            options={
                'ordering': ['uploaded_at'],
            },
        ),
    ]
