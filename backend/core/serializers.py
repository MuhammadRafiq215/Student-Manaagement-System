from rest_framework import serializers

from .models import Student


class StudentSerializer(serializers.ModelSerializer):
    school = serializers.UUIDField(source="school_id", read_only=True)

    class Meta:
        model = Student
        fields = [
            "id", "school", "admission_number", "first_name", "last_name",
            "email", "grade", "section", "status", "joined_on", "created_at", "updated_at",
        ]
        read_only_fields = ["id", "school", "created_at", "updated_at"]
