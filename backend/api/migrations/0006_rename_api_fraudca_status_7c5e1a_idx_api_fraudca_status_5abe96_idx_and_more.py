from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('api', '0005_banking_investigation_upgrade'),
    ]

    operations = [
        migrations.RenameIndex(
            model_name='fraudcase',
            new_name='api_fraudca_status_5abe96_idx',
            old_name='api_fraudca_status_7c5e1a_idx',
        ),
        migrations.RenameIndex(
            model_name='fraudcase',
            new_name='api_fraudca_anchor__fa6914_idx',
            old_name='api_fraudca_anchor_s_8d2a1e_idx',
        ),
        migrations.RenameIndex(
            model_name='governmentobservation',
            new_name='api_governm_dataset_d12a7c_idx',
            old_name='api_governm_dataset_01e2b4_idx',
        ),
        migrations.RenameIndex(
            model_name='governmentobservation',
            new_name='api_governm_geograp_10a799_idx',
            old_name='api_governm_geograp_6d4caa_idx',
        ),
        migrations.RenameIndex(
            model_name='transaction',
            new_name='api_transac_timesta_f53055_idx',
            old_name='api_transac_timesta_3e12c5_idx',
        ),
        migrations.RenameIndex(
            model_name='transaction',
            new_name='api_transac_timesta_677d48_idx',
            old_name='api_transac_timesta_0bf0a5_idx',
        ),
        migrations.RenameIndex(
            model_name='transaction',
            new_name='api_transac_device__d4cf3f_idx',
            old_name='api_transac_device__7fb2d4_idx',
        ),
        migrations.RenameIndex(
            model_name='transaction',
            new_name='api_transac_source__8b37da_idx',
            old_name='api_transac_source_d6c974_idx',
        ),
    ]
