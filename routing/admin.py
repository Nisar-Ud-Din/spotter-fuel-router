from django.contrib import admin
from routing.models import FuelStation, USLocation


@admin.register(FuelStation)
class FuelStationAdmin(admin.ModelAdmin):
    list_display = ("opis_id", "name", "city", "state", "retail_price", "latitude", "longitude")
    list_filter = ("state",)
    search_fields = ("name", "city", "state", "address")


@admin.register(USLocation)
class USLocationAdmin(admin.ModelAdmin):
    list_display = ("city", "state", "postal_code", "latitude", "longitude")
    list_filter = ("state",)
    search_fields = ("city", "state", "postal_code")
