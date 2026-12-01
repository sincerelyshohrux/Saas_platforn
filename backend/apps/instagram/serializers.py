from rest_framework import serializers

from .models import ScheduledPost

CAPTION_MAX = 2200
HASHTAG_MAX = 30


def _check_caption(value: str) -> str:
    if value.count("#") > HASHTAG_MAX:
        raise serializers.ValidationError(f"Instagram {HASHTAG_MAX} tadan ko'p heshtegni qabul qilmaydi.")
    return value


class PostSerializer(serializers.ModelSerializer):
    video_url = serializers.SerializerMethodField()
    cover_url = serializers.SerializerMethodField()
    approved_by_name = serializers.SerializerMethodField()

    class Meta:
        model = ScheduledPost
        fields = [
            "id",
            "title",
            "caption",
            "ai_generated",
            "publish_at",
            "status",
            "video_size",
            "video_url",
            "cover_url",
            "permalink",
            "error",
            "approved_at",
            "approved_by_name",
            "published_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_video_url(self, obj: ScheduledPost) -> str:
        from .posts import media_url

        return media_url(obj, "video")

    def get_cover_url(self, obj: ScheduledPost) -> str:
        from .posts import media_url

        return media_url(obj, "cover") if obj.cover else ""

    def get_approved_by_name(self, obj: ScheduledPost) -> str:
        user = obj.approved_by
        return (user.full_name or user.username) if user else ""


class PostCreateSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=120)
    caption = serializers.CharField(max_length=CAPTION_MAX)
    ai_generated = serializers.BooleanField(default=True)
    publish_at = serializers.DateTimeField()
    video = serializers.FileField()
    cover = serializers.ImageField(required=False, allow_null=True)

    def validate_caption(self, value: str) -> str:
        return _check_caption(value)


class PostUpdateSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=120, required=False)
    caption = serializers.CharField(max_length=CAPTION_MAX, required=False)
    ai_generated = serializers.BooleanField(required=False)
    publish_at = serializers.DateTimeField(required=False)

    def validate_caption(self, value: str) -> str:
        return _check_caption(value)


class InstagramStatusSerializer(serializers.Serializer):
    configured = serializers.BooleanField()
    account_id = serializers.CharField()
    token_expires_at = serializers.DateTimeField(allow_null=True)
    video_max_bytes = serializers.IntegerField()
