from rest_framework import serializers

from apps.accounts.models import Language
from apps.core.phone import normalize_phone

from .models import BusinessType, Lead, LeadSource, LeadStatus


class LeadSubmitSerializer(serializers.Serializer):
    name = serializers.CharField(min_length=2, max_length=120)
    phone = serializers.CharField(max_length=32)
    business_type = serializers.ChoiceField(choices=BusinessType.choices)
    business_name = serializers.CharField(max_length=120, required=False, allow_blank=True, default="")
    message = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")
    source = serializers.ChoiceField(choices=LeadSource.choices, required=False, default=LeadSource.SITE)
    language = serializers.ChoiceField(choices=Language.choices, required=False, default=Language.UZ)
    # Honeypot: hidden from people, filled in by naive bots. A filled value is accepted and dropped.
    website = serializers.CharField(required=False, allow_blank=True, default="", write_only=True)

    def validate_phone(self, value: str) -> str:
        phone = normalize_phone(value)
        if phone is None:
            raise serializers.ValidationError("Telefon raqamini to'g'ri kiriting: +998 XX XXX XX XX.")
        return phone


class AdminLeadSerializer(serializers.ModelSerializer):
    handled_by_name = serializers.SerializerMethodField()

    class Meta:
        model = Lead
        fields = [
            "id",
            "name",
            "phone",
            "instagram_username",
            "business_type",
            "business_name",
            "message",
            "source",
            "language",
            "status",
            "note",
            "contacted_at",
            "handled_by_name",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_handled_by_name(self, obj: Lead) -> str:
        user = obj.handled_by
        return (user.full_name or user.username) if user else ""


class LeadUpdateSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=LeadStatus.choices, required=False)
    note = serializers.CharField(max_length=500, required=False, allow_blank=True)


class LeadSummarySerializer(serializers.Serializer):
    new = serializers.IntegerField()
    contacted = serializers.IntegerField()
    won = serializers.IntegerField()
    lost = serializers.IntegerField()
    all = serializers.IntegerField()
