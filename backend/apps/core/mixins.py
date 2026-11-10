from django.shortcuts import get_object_or_404


class TenantViewSetMixin:
    """Scope every queryset to request.user.shop_id. shop_id is NEVER read from the request.

    Objects of other shops simply do not exist for the caller → 404.
    """

    tenant_field = "shop"

    def get_queryset(self):
        queryset = super().get_queryset()
        shop_id = getattr(self.request.user, "shop_id", None)
        if shop_id is None:
            return queryset.none()
        return queryset.filter(**{f"{self.tenant_field}_id": shop_id})

    def perform_create(self, serializer):
        serializer.save(**{f"{self.tenant_field}_id": self.request.user.shop_id})


def get_tenant_object_or_404(model_or_queryset, user, **lookup):
    """Resolve a foreign ID from a request body inside the caller's shop (404 otherwise)."""
    queryset = (
        model_or_queryset._default_manager.all()
        if hasattr(model_or_queryset, "_default_manager")
        else model_or_queryset
    )
    return get_object_or_404(queryset, shop_id=user.shop_id, **lookup)
