from django.db import migrations, models
import django.core.validators

import store.models


class Migration(migrations.Migration):

    dependencies = [
        ('store', '0019_product_is_sold_alter_brand_logo_and_more'),
    ]

    operations = [
        migrations.AddField(
            model_name='homebanner',
            name='batch',
            field=models.PositiveIntegerField(
                default=1,
                help_text='Weekly set this banner belongs to. Only one set is displayed on the home page at a time.',
            ),
        ),
        migrations.AlterField(
            model_name='homebanner',
            name='slide_number',
            field=models.IntegerField(
                choices=[(1, 'Slide 1'), (2, 'Slide 2'), (3, 'Slide 3'), (4, 'Slide 4')],
                help_text='Position of the banner within its weekly set.',
            ),
        ),
        migrations.AlterField(
            model_name='homebanner',
            name='is_active',
            field=models.BooleanField(
                default=True,
                help_text='Uncheck to hide this banner. Hidden banners are skipped during rotation.',
            ),
        ),
        migrations.AlterModelOptions(
            name='homebanner',
            options={
                'ordering': ['batch', 'slide_number'],
                'verbose_name': 'Home Banner',
                'verbose_name_plural': 'Home Banners',
            },
        ),
        migrations.AddConstraint(
            model_name='homebanner',
            constraint=models.UniqueConstraint(
                fields=('batch', 'slide_number'),
                name='unique_banner_per_batch_slide',
            ),
        ),
        migrations.CreateModel(
            name='BannerRotationSettings',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('anchor_date', models.DateField(
                    default=store.models.default_banner_anchor_date,
                    help_text='Start date of set 1. Sets advance from this date every N days.',
                )),
                ('days_per_batch', models.PositiveIntegerField(
                    default=7,
                    help_text='Number of days each set stays live (7 = one week).',
                    validators=[django.core.validators.MinValueValidator(1)],
                )),
                ('rotation_enabled', models.BooleanField(
                    default=True,
                    help_text='Uncheck to pause automatic rotation and show set 1 (or a forced set below).',
                )),
                ('batch_override', models.PositiveIntegerField(
                    blank=True,
                    help_text='Force one set to stay live and pause automatic rotation. Leave blank for normal rotation.',
                    null=True,
                )),
                ('updated_at', models.DateTimeField(auto_now=True)),
            ],
            options={
                'verbose_name': 'Banner Rotation Settings',
                'verbose_name_plural': 'Banner Rotation Settings',
            },
        ),
    ]
