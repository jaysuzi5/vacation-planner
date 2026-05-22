from django.db import migrations


def populate_vacation(apps, schema_editor):
    DayPhoto = apps.get_model('planner', 'DayPhoto')
    for photo in DayPhoto.objects.select_related('day__vacation').filter(day__isnull=False, vacation__isnull=True):
        photo.vacation = photo.day.vacation
        photo.save(update_fields=['vacation'])


class Migration(migrations.Migration):

    dependencies = [
        ('planner', '0011_photo_album'),
    ]

    operations = [
        migrations.RunPython(populate_vacation, migrations.RunPython.noop),
    ]
