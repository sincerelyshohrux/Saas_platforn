"""Exception classes. Must not import rest_framework.views (DRF settings import permissions → cycle)."""

from rest_framework import exceptions, status


class BusinessError(exceptions.APIException):
    """Domain error with an explicit code, e.g. insufficient_stock."""

    status_code = status.HTTP_400_BAD_REQUEST
    default_code = "business_error"
    default_detail = "So'rovni bajarib bo'lmadi."

    def __init__(self, code: str, detail: str, *, fields: dict | None = None, status_code: int | None = None):
        super().__init__(detail=detail, code=code)
        self.code = code
        self.fields = fields
        if status_code is not None:
            self.status_code = status_code


class AccessDenied(exceptions.PermissionDenied):
    """403 with a specific code (password_change_required, shop_blocked, subscription_expired)."""

    def __init__(self, code: str, detail: str):
        super().__init__(detail=detail, code=code)
        self.code = code
