from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = []

    operations = [
        migrations.CreateModel(
            name="FuelStation",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("opis_id", models.IntegerField(db_index=True, unique=True)),
                ("name", models.CharField(max_length=255)),
                ("address", models.CharField(max_length=255)),
                ("city", models.CharField(db_index=True, max_length=120)),
                ("state", models.CharField(db_index=True, max_length=2)),
                ("rack_id", models.IntegerField()),
                ("retail_price", models.DecimalField(db_index=True, decimal_places=5, max_digits=8)),
                ("latitude", models.FloatField(db_index=True)),
                ("longitude", models.FloatField(db_index=True)),
            ],
            options={
                "ordering": ["retail_price", "opis_id"],
            },
        ),
        migrations.CreateModel(
            name="USLocation",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("city", models.CharField(db_index=True, max_length=120)),
                ("normalized_city", models.CharField(db_index=True, max_length=120)),
                ("state", models.CharField(db_index=True, max_length=2)),
                ("postal_code", models.CharField(blank=True, db_index=True, max_length=10)),
                ("latitude", models.FloatField()),
                ("longitude", models.FloatField()),
            ],
            options={
                "indexes": [
                    models.Index(fields=["normalized_city", "state"], name="routing_usl_normali_54d6f6_idx"),
                ],
            },
        ),
    ]
