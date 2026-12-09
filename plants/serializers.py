from rest_framework import serializers

from .models import GardenPlant, Plant


class PlantSerializer(serializers.ModelSerializer):
    class Meta:
        model = Plant
        fields = [
            "id",
            "species_id",
            "common_name",
            "scientific_name",
            "thumbnail",
            "watering",
            "watering_days",
            "sunlight",
        ]
        read_only_fields = ["id"]


class GardenPlantSerializer(serializers.ModelSerializer):
    plant_detail = PlantSerializer(source="plant", read_only=True)
    next_watering = serializers.DateTimeField(read_only=True)
    needs_water = serializers.BooleanField(read_only=True)
    journal_count = serializers.SerializerMethodField()
    last_journal_at = serializers.SerializerMethodField()

    class Meta:
        model = GardenPlant
        fields = [
            "id",
            "plant",
            "plant_detail",
            "nickname",
            "notes",
            "last_watered",
            "added_at",
            "next_watering",
            "needs_water",
            "journal_count",
            "last_journal_at",
        ]
        read_only_fields = ["id", "added_at"]

    def get_journal_count(self, obj):
        annotated = getattr(obj, "journal_count", None)
        if annotated is not None:
            return annotated
        return obj.journal_entries.count()

    def get_last_journal_at(self, obj):
        return getattr(obj, "last_journal_at", None)

    def validate_plant(self, value):
        request = self.context.get("request")
        if request and request.user.is_authenticated:
            qs = GardenPlant.objects.filter(user=request.user, plant=value)
            if self.instance:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise serializers.ValidationError("Tanaman ini sudah ada di kebunmu.")
        return value
