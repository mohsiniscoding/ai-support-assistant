from django.conf import settings
from django.template.defaultfilters import filesizeformat
from rest_framework import serializers

from .models import Company


class GuidelineFileField(serializers.FileField):
    """A text file, returned as {"filename": ..., "content": ...}."""

    def to_internal_value(self, data):
        file = super().to_internal_value(data)
        if not file.name.lower().endswith(".txt"):
            raise serializers.ValidationError("Upload a .txt file.")
        if file.size > settings.MAX_GUIDELINE_BYTES:
            limit = filesizeformat(settings.MAX_GUIDELINE_BYTES)
            raise serializers.ValidationError(f"The file is larger than {limit}.")
        try:
            content = file.read().decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise serializers.ValidationError(
                "The file is not valid UTF-8 text."
            ) from exc
        if "\x00" in content:
            raise serializers.ValidationError("The file is not a text file.")
        if not content.strip():
            raise serializers.ValidationError("The file is empty.")
        return {"filename": file.name, "content": content}


class CompanySerializer(serializers.ModelSerializer):
    conversation_count = serializers.IntegerField(read_only=True)
    guidelines_filename = serializers.CharField(read_only=True)
    guidelines_version = serializers.IntegerField(read_only=True)
    guidelines_updated_at = serializers.DateTimeField(read_only=True)

    class Meta:
        model = Company
        fields = [
            "id",
            "name",
            "description",
            "conversation_count",
            "guidelines_filename",
            "guidelines_version",
            "guidelines_updated_at",
        ]

    def validate_name(self, value):
        # DRF does not check the Lower("name") + owner constraint for us.
        owner = self.context["request"].user
        others = Company.objects.filter(owner=owner, name__iexact=value)
        if self.instance:
            others = others.exclude(pk=self.instance.pk)
        if others.exists():
            raise serializers.ValidationError(
                "You already have a company with this name."
            )
        return value


class CompanyCreateSerializer(CompanySerializer):
    file = GuidelineFileField(write_only=True)

    class Meta(CompanySerializer.Meta):
        fields = [*CompanySerializer.Meta.fields, "file"]


class GuidelineUploadSerializer(serializers.Serializer):
    file = GuidelineFileField()
