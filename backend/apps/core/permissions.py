from rest_framework.permissions import SAFE_METHODS, BasePermission

from .errors import AccessDenied
from .roles import Role

__all__ = [
    "IsActiveAccount",
    "IsAgent",
    "IsCustomer",
    "IsShopAdmin",
    "IsShopStaff",
    "IsSuperAdmin",
    "Role",
    "ShopAdminWriteStaffRead",
]


class IsActiveAccount(BasePermission):
    """Base gate for every authenticated endpoint.

    - authenticated and active (inactive/revoked tokens are rejected by the auth class);
    - password not pending change, unless the view sets `allow_password_change_pending = True`;
    - shop active, unless the view sets `allow_shop_blocked = True` (e.g. /auth/me/, logout);
    - subscription valid: expired → SHOP_ADMIN read-only, AGENT/CUSTOMER blocked
      (unless the view sets `allow_subscription_expired = True`).
    """

    def has_permission(self, request, view) -> bool:
        user = request.user
        if not user or not user.is_authenticated:
            return False

        if user.must_change_password and not getattr(view, "allow_password_change_pending", False):
            raise AccessDenied("password_change_required", "Avval parolni o'zgartiring.")

        if user.role == Role.SUPER_ADMIN:
            return True

        shop = user.shop
        if shop is None:
            return False
        if not shop.is_active and not getattr(view, "allow_shop_blocked", False):
            raise AccessDenied("shop_blocked", "Do'kon bloklangan. Administrator bilan bog'laning.")
        if not shop.is_subscription_active and not getattr(view, "allow_subscription_expired", False):
            if user.role == Role.SHOP_ADMIN and request.method in SAFE_METHODS:
                return True
            raise AccessDenied("subscription_expired", "Obuna muddati tugagan.")
        return True


class _RolePermission(IsActiveAccount):
    roles: tuple[str, ...] = ()

    def has_permission(self, request, view) -> bool:
        return super().has_permission(request, view) and request.user.role in self.roles


class IsSuperAdmin(_RolePermission):
    roles = (Role.SUPER_ADMIN,)


class IsShopAdmin(_RolePermission):
    roles = (Role.SHOP_ADMIN,)


class IsShopStaff(_RolePermission):
    """Shop admin or agent."""

    roles = (Role.SHOP_ADMIN, Role.AGENT)


class IsAgent(_RolePermission):
    roles = (Role.AGENT,)


class IsDriver(_RolePermission):
    roles = (Role.DRIVER,)


class IsFieldUser(_RolePermission):
    """Agents and drivers (GPS pings)."""

    roles = (Role.AGENT, Role.DRIVER)


class IsCourier(_RolePermission):
    """Whoever can be given a delivery trip: drivers, agents and the shop admin."""

    roles = (Role.DRIVER, Role.AGENT, Role.SHOP_ADMIN)


class IsCustomer(_RolePermission):
    roles = (Role.CUSTOMER,)


class ShopAdminWriteStaffRead(IsShopStaff):
    """Agents read-only, shop admin full access."""

    def has_permission(self, request, view) -> bool:
        if not super().has_permission(request, view):
            return False
        return request.method in SAFE_METHODS or request.user.role == Role.SHOP_ADMIN
