from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('ratings', '0001_initial'),
    ]

    operations = [
        migrations.AddField(
            model_name='rating',
            name='late',
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name='rating',
            name='absent',
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name='rating',
            name='good_performance',
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name='rating',
            name='complaint',
            field=models.BooleanField(default=False),
        ),
    ]
