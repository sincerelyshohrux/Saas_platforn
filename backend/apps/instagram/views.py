import hashlib
import hmac
import json

from django.conf import settings
from django.http import FileResponse, Http404, HttpResponse, HttpResponseForbidden, HttpResponseNotFound
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.csrf import csrf_exempt
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.pagination import StandardPagination
from apps.core.permissions import IsSuperAdmin
from apps.core.storage import private_storage

from . import graph, posts
from .models import InstagramToken, ScheduledPost
from .serializers import InstagramStatusSerializer, PostCreateSerializer, PostSerializer, PostUpdateSerializer
from .tasks import process_comment


def valid_signature(body: bytes, header: str) -> bool:
    expected = "sha256=" + hmac.new(settings.INSTAGRAM_APP_SECRET.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header or "")


@method_decorator(csrf_exempt, name="dispatch")
class WebhookView(View):
    """Meta → us. GET: the one-time subscription check. POST: change notifications signed with the app
    secret (X-Hub-Signature-256). Work is queued so Meta gets its 200 at once."""

    def get(self, request):
        if not settings.INSTAGRAM_VERIFY_TOKEN:
            return HttpResponseNotFound()
        token = request.GET.get("hub.verify_token", "")
        if request.GET.get("hub.mode") != "subscribe" or not hmac.compare_digest(
            token.encode(), settings.INSTAGRAM_VERIFY_TOKEN.encode()
        ):
            return HttpResponseForbidden()
        return HttpResponse(request.GET.get("hub.challenge", ""), content_type="text/plain")

    def post(self, request):
        if not graph.is_configured():
            return HttpResponseNotFound()
        if not valid_signature(request.body, request.headers.get("X-Hub-Signature-256", "")):
            return HttpResponseForbidden()
        try:
            payload = json.loads(request.body)
        except ValueError:
            return HttpResponse(status=400)
        if payload.get("object") != "instagram":
            return HttpResponse(status=200)
        for entry in payload.get("entry") or []:
            account_id = str(entry.get("id") or "")
            if account_id != str(settings.INSTAGRAM_ACCOUNT_ID):
                continue  # only our own account
            for change in entry.get("changes") or []:
                if change.get("field") == "comments" and isinstance(change.get("value"), dict):
                    process_comment.delay(change["value"], account_id)
        return HttpResponse(status=200)


# ---------------------------------------------------------------- signed media for Meta's fetcher


class MediaView(View):
    """GET /api/v1/instagram/media/<token>/ — the video or cover of one post, for a few hours.

    No session: Meta's servers fetch it. The signed token is the only key; files never become public.
    """

    def get(self, request, token: str):
        parsed = posts.read_token(token)
        if parsed is None:
            raise Http404
        post_id, kind = parsed
        post = ScheduledPost.objects.filter(pk=post_id).first()
        path = {"video": post.video, "cover": post.cover}.get(kind) if post else None
        if not path or not private_storage.exists(path):
            raise Http404
        content_type = "video/mp4" if kind == "video" else "image/jpeg"
        response = FileResponse(private_storage.open(path, "rb"), content_type=content_type)
        response["Cache-Control"] = "private, max-age=3600"
        response["X-Content-Type-Options"] = "nosniff"
        return response


# ---------------------------------------------------------------- owner: scheduled posts


class AdminPostViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    """Scheduled Reels. Upload → edit while draft → approve (explicit) → the task publishes on time."""

    permission_classes = [IsSuperAdmin]
    serializer_class = PostSerializer
    pagination_class = StandardPagination
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_queryset(self):
        return ScheduledPost.objects.select_related("approved_by").order_by("-publish_at")

    @extend_schema(request=PostCreateSerializer, responses={201: PostSerializer})
    def create(self, request, *args, **kwargs):
        serializer = PostCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        video, cover = data.pop("video"), data.pop("cover", None)
        post = posts.create(data, video, cover, request.user, request)
        return Response(PostSerializer(post).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=PostUpdateSerializer, responses=PostSerializer)
    def partial_update(self, request, *args, **kwargs):
        serializer = PostUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        post = posts.update(self.get_object(), dict(serializer.validated_data), request.user, request)
        return Response(PostSerializer(post).data)

    def destroy(self, request, *args, **kwargs):
        posts.delete(self.get_object(), request.user, request)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(request=None, responses=PostSerializer)
    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        post = posts.approve(self.get_object(), request.user, request)
        return Response(PostSerializer(post).data)

    @extend_schema(request=None, responses=PostSerializer)
    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        post = posts.cancel(self.get_object(), request.user, request)
        return Response(PostSerializer(post).data)


class InstagramStatusView(APIView):
    permission_classes = [IsSuperAdmin]

    @extend_schema(responses=InstagramStatusSerializer)
    def get(self, request):
        token = InstagramToken.objects.filter(pk=1).first()
        return Response(
            InstagramStatusSerializer(
                {
                    "configured": graph.is_configured(),
                    "account_id": settings.INSTAGRAM_ACCOUNT_ID,
                    "token_expires_at": token.expires_at if token else None,
                    "video_max_bytes": settings.INSTAGRAM_VIDEO_MAX_BYTES,
                }
            ).data
        )
