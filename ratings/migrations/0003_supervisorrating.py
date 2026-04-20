from django.conf import settings
from django.db import migrations, models
import django.core.validators
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('ratings', '0002_rating_daily_flags'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='SupervisorRating',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('score', models.PositiveSmallIntegerField(
                    help_text='Score from 1 (poor) to 5 (excellent)',
                    validators=[
                        django.core.validators.MinValueValidator(1),
                        django.core.validators.MaxValueValidator(5),
                    ],
                )),
                ('notes', models.TextField(blank=True)),
                ('date', models.DateField()),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('supervisor', models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name='received_supervisor_ratings',
                    to=settings.AUTH_USER_MODEL,
                )),
                ('rated_by', models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name='given_supervisor_ratings',
                    to=settings.AUTH_USER_MODEL,
                )),
            ],
            options={
                'verbose_name': 'supervisor rating',
                'ordering': ['-date', '-created_at'],
                'unique_together': {('supervisor', 'rated_by', 'date')},
            },
        ),
    ]
