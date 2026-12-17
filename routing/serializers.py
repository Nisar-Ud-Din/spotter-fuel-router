from rest_framework import serializers


class RouteRequestSerializer(serializers.Serializer):
    start = serializers.JSONField()
    finish = serializers.JSONField()

    def _validate_location(self, value, field_name):
        if isinstance(value, str):
            if not value.strip():
                raise serializers.ValidationError(f"{field_name} cannot be empty.")
            return value.strip()
        if isinstance(value, dict):
            if "lat" not in value or "lon" not in value:
                raise serializers.ValidationError(f"{field_name} object must include 'lat' and 'lon'.")
            try:
                lat = float(value["lat"])
                lon = float(value["lon"])
            except (TypeError, ValueError) as exc:
                raise serializers.ValidationError(f"{field_name} lat/lon must be numeric.") from exc
            return {"lat": lat, "lon": lon}
        raise serializers.ValidationError(
            f"{field_name} must be a US city/state, ZIP code, 'lat,lon' string, or {{lat, lon}} object."
        )

    def validate_start(self, value):
        return self._validate_location(value, "start")

    def validate_finish(self, value):
        return self._validate_location(value, "finish")
