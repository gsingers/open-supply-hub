from django.db import migrations


class Migration(migrations.Migration):
    # Joins the map OpenSearch migrations (0285-0286) with upstream's
    # 0285-0293, which were numbered in parallel from 0284.

    dependencies = [
        ('api', '0286_add_map_opensearch_switches'),
        ('api', '0293_api_facility_autoanalyze_scale_factor'),
    ]

    operations = []
