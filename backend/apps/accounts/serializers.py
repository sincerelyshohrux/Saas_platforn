from datetime import datetime

from rest_framework import serializers

from apps.core.roles import Role

from .models import DevicePlatform, Language, MobileDevice, User


class LoginSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150, trim_whitespace=True)
    password = serializers.CharField(max_length=128, trim_whitespace=False, write_only=True)


class ChangePasswordSerializer(serializers.Serializer):
    old_password = serializers.CharField(max_length=128, trim_whitespace=False, write_only=True)
    new_password = serializers.CharField(max_length=128, trim_whitespace=False, write_only=True)


class MeSerializer(serializers.ModelSerializer):
    shop_id = serializers.UUIDField(read_only=True, allow_null=True)
    shop_name = serializers.SerializerMethodField()
    shop_is_active = serializers.SerializerMethodField()
    plan_expires_at = serializers.SerializerMethodField()
    subscription_expired = serializers.SerializerMethodField()
    subscription_read_only = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id",
            "username",
            "full_name",
            "role",
            "shop_id",
            "shop_name",
            "shop_is_active",
            "plan_expires_at",
            "subscription_expired",
            "subscription_read_only",
            "must_change_password",
            "language",
        ]
        read_only_fields = fields

    def get_shop_name(self, user: User) -> str | None:
        return user.shop.name if user.shop else None

    def get_shop_is_active(self, user: User) -> bool:
        return user.shop.is_active if user.shop else True

    def get_plan_expires_at(self, user: User) -> datetime | None:
        return user.shop.plan_expires_at if user.shop else None

    def get_subscription_expired(self, user: User) -> bool:
        return bool(user.shop) and not user.shop.is_subscription_active

    def get_subscription_read_only(self, user: User) -> bool:
        return user.role == Role.SHOP_ADMIN and self.get_subscription_expired(user)


class ProfileUpdateSerializer(serializers.Serializer):
    full_name = serializers.CharField(max_length=150, required=False, allow_blank=True)
    language = serializers.ChoiceField(choices=Language.choices, required=False)

    def validate_full_name(self, value: str) -> str:
        return " ".join(value.split())


class MobileLoginSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150, trim_whitespace=True)
    password = serializers.CharField(max_length=128, trim_whitespace=False, write_only=True)
    device_id = serializers.UUIDField()
    device_name = serializers.CharField(max_length=100, allow_blank=True, default="")
    platform = serializers.ChoiceField(choices=DevicePlatform.choices)
    app_version = serializers.RegexField(r"^\d{1,3}\.\d{1,3}\.\d{1,3}$", max_length=20)


class MobileRefreshSerializer(serializers.Serializer):
    refresh = serializers.CharField(max_length=2000)


class MobileDeviceSerializer(serializers.ModelSerializer):
    is_current = serializers.SerializerMethodField()

    class Meta:
        model = MobileDevice
        fields = ["id", "name", "platform", "app_version", "created_at", "last_seen_at", "is_current"]
        read_only_fields = fields

    def get_is_current(self, obj) -> bool:
        return str(obj.pk) == self.context.get("current_device_id")
