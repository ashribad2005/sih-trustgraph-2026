from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('api', '0004_disable_legacy_bootstrap_user'),
    ]

    operations = [
        migrations.AddField(
            model_name='transaction',
            name='location',
            field=models.CharField(blank=True, default='', max_length=255),
        ),
        migrations.AddField(
            model_name='transaction',
            name='source_dataset',
            field=models.CharField(blank=True, default='', max_length=120),
        ),
        migrations.AddField(
            model_name='transaction',
            name='source_record_id',
            field=models.CharField(blank=True, default='', max_length=255),
        ),
        migrations.AddField(
            model_name='fraudcase',
            name='anchor_attempts',
            field=models.PositiveSmallIntegerField(default=0),
        ),
        migrations.AddField(
            model_name='fraudcase',
            name='anchor_status',
            field=models.CharField(
                choices=[
                    ('NOT_REQUIRED', 'Not Required'),
                    ('PENDING', 'Pending'),
                    ('MOCK_VERIFIED', 'Mock Verified'),
                    ('LIVE_ANCHORED', 'Live Anchored'),
                    ('FAILED', 'Failed'),
                ],
                default='PENDING',
                max_length=20,
            ),
        ),
        migrations.AddField(
            model_name='fraudcase',
            name='anchored_at',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='fraudcase',
            name='evidence_version',
            field=models.PositiveSmallIntegerField(default=2),
        ),
        migrations.AddIndex(
            model_name='transaction',
            index=models.Index(fields=['timestamp', 'sender'], name='api_transac_timesta_3e12c5_idx'),
        ),
        migrations.AddIndex(
            model_name='transaction',
            index=models.Index(fields=['timestamp', 'receiver'], name='api_transac_timesta_0bf0a5_idx'),
        ),
        migrations.AddIndex(
            model_name='transaction',
            index=models.Index(fields=['device_id', 'timestamp'], name='api_transac_device__7fb2d4_idx'),
        ),
        migrations.AddIndex(
            model_name='transaction',
            index=models.Index(fields=['source_dataset', 'timestamp'], name='api_transac_source_d6c974_idx'),
        ),
        migrations.AddIndex(
            model_name='fraudcase',
            index=models.Index(fields=['status', '-risk_score'], name='api_fraudca_status_7c5e1a_idx'),
        ),
        migrations.AddIndex(
            model_name='fraudcase',
            index=models.Index(fields=['anchor_status', '-created_at'], name='api_fraudca_anchor_s_8d2a1e_idx'),
        ),
        migrations.CreateModel(
            name='GovernmentObservation',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('dataset_slug', models.CharField(max_length=120)),
                ('resource_url', models.URLField(max_length=500)),
                ('publisher', models.CharField(default='Open Government Data Platform India', max_length=255)),
                ('observation_period', models.CharField(max_length=80)),
                ('geography', models.CharField(blank=True, default='India', max_length=160)),
                ('category', models.CharField(blank=True, default='', max_length=160)),
                ('metric_name', models.CharField(max_length=160)),
                ('metric_value', models.DecimalField(decimal_places=4, max_digits=24)),
                ('metric_unit', models.CharField(blank=True, default='', max_length=80)),
                ('source_record_id', models.CharField(blank=True, default='', max_length=255)),
                ('source_updated_at', models.DateTimeField(blank=True, null=True)),
                ('raw_record', models.JSONField(default=dict)),
                ('imported_at', models.DateTimeField(auto_now_add=True)),
            ],
            options={
                'indexes': [
                    models.Index(fields=['dataset_slug', 'observation_period'], name='api_governm_dataset_01e2b4_idx'),
                    models.Index(fields=['geography', 'category'], name='api_governm_geograp_6d4caa_idx'),
                ],
                'constraints': [
                    models.UniqueConstraint(
                        fields=('dataset_slug', 'observation_period', 'geography', 'category', 'metric_name'),
                        name='unique_government_observation',
                    ),
                ],
            },
        ),
    ]
