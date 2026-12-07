from rest_framework import serializers
from .models import PlantTask


class PlantTaskSerializer(serializers.ModelSerializer):
    task_type_label = serializers.CharField(
        source="get_task_type_display",
        read_only=True
    )

    class Meta:
        model = PlantTask

        fields = [
            "id",
            "plant_name",
            "task_type",
            "task_type_label",
            "due_date",
            "is_completed",
            "completed_at",
        ]

        read_only_fields = fields
