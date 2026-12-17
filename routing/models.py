from django.db import models


class FuelStation(models.Model):
    opis_id = models.IntegerField(unique=True, db_index=True)
    name = models.CharField(max_length=255)
    address = models.CharField(max_length=255)
    city = models.CharField(max_length=120, db_index=True)
    state = models.CharField(max_length=2, db_index=True)
    rack_id = models.IntegerField()
    retail_price = models.DecimalField(max_digits=8, decimal_places=5, db_index=True)
    latitude = models.FloatField(db_index=True)
    longitude = models.FloatField(db_index=True)

    class Meta:
        ordering = ["retail_price", "opis_id"]

    def __str__(self):
        return f"{self.name} ({self.city}, {self.state}) - ${self.retail_price}"


class USLocation(models.Model):
    city = models.CharField(max_length=120, db_index=True)
    normalized_city = models.CharField(max_length=120, db_index=True)
    state = models.CharField(max_length=2, db_index=True)
    postal_code = models.CharField(max_length=10, blank=True, db_index=True)
    latitude = models.FloatField()
    longitude = models.FloatField()

    class Meta:
        indexes = [
            models.Index(fields=["normalized_city", "state"]),
        ]

    def __str__(self):
        return f"{self.city}, {self.state} {self.postal_code}".strip()
