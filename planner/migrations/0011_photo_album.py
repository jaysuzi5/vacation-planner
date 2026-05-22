import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('planner', '0010_journal_entries'),
    ]

    operations = [
        migrations.CreateModel(
            name='PhotoCategory',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('name', models.CharField(max_length=100)),
                ('vacation', models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name='photo_categories',
                    to='planner.vacation',
                )),
            ],
            options={
                'ordering': ['name'],
                'unique_together': {('vacation', 'name')},
            },
        ),
        migrations.AddField(
            model_name='dayphoto',
            name='vacation',
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name='photos',
                to='planner.vacation',
            ),
        ),
        migrations.AlterField(
            model_name='dayphoto',
            name='day',
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name='day_photos',
                to='planner.day',
            ),
        ),
        migrations.AddField(
            model_name='dayphoto',
            name='categories',
            field=models.ManyToManyField(
                blank=True,
                related_name='photos',
                to='planner.photocategory',
            ),
        ),
    ]
