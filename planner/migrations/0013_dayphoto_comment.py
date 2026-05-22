from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('planner', '0012_populate_photo_vacation'),
    ]

    operations = [
        migrations.AddField(
            model_name='dayphoto',
            name='comment',
            field=models.TextField(blank=True, default=''),
            preserve_default=False,
        ),
    ]
