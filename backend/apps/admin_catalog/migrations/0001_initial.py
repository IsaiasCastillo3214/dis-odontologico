import uuid
import django.db.models.deletion
import django.utils.timezone
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True
    dependencies = [('organizations', '__first__')]
    operations = [
        migrations.CreateModel(
            name='CatalogService',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('code', models.CharField(max_length=32)),
                ('name', models.CharField(max_length=160)),
                ('category', models.CharField(blank=True, default='', max_length=80)),
                ('description', models.CharField(blank=True, default='', max_length=500)),
                ('default_duration_minutes', models.PositiveSmallIntegerField(default=30)),
                ('is_active', models.BooleanField(default=True)),
                ('created_at', models.DateTimeField(default=django.utils.timezone.now, editable=False)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('organization', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,
                                                   related_name='catalog_services', to='organizations.organization')),
            ],
            options={'ordering': ['name', 'code']},
        ),
        migrations.AddConstraint(model_name='catalogservice', constraint=models.UniqueConstraint(
            fields=('organization', 'code'), name='admcatalog_org_service_code')),
        migrations.CreateModel(
            name='CatalogTariff',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('price_clp', models.PositiveIntegerField()),
                ('valid_from', models.DateField()),
                ('valid_until', models.DateField(blank=True, null=True)),
                ('is_active', models.BooleanField(default=True)),
                ('created_at', models.DateTimeField(default=django.utils.timezone.now, editable=False)),
                ('branch', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,
                                             related_name='catalog_tariffs', to='organizations.branch')),
                ('service', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,
                                              related_name='tariffs', to='admin_catalog.catalogservice')),
            ],
            options={'ordering': ['-valid_from', 'service__name']},
        ),
        migrations.AddConstraint(model_name='catalogtariff', constraint=models.UniqueConstraint(
            fields=('service', 'branch', 'valid_from'), name='admcatalog_service_branch_date')),
        migrations.AddIndex(model_name='catalogtariff', index=models.Index(
            fields=['branch', '-valid_from'], name='admcatalog_branch_date')),
    ]
