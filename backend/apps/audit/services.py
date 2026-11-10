import json

from django.core.serializers.json import DjangoJSONEncoder

from apps.core.request import get_client_ip

from .models import AuditLog

SENSITIVE_KEYS = frozenset({"password", "temp_password", "token", "access", "refresh", "init_data", "secret"})


def _clean(data):
    """JSON-safe copy (Decimal/UUID/datetime → str) with sensitive keys removed."""
    if data is None:
        return None
    if isinstance(data, dict):
        data = {k: ("***" if k in SENSITIVE_KEYS else v) for k, v in data.items()}
    return json.loads(json.dumps(data, cls=DjangoJSONEncoder))


def record(
    action: str,
    *,
    user=None,
    shop=None,
    obj=None,
    object_type: str = "",
    object_id: str = "",
    old=None,
    new=None,
    request=None,
) -> AuditLog:
    if obj is not None:
        object_type = object_type or obj._meta.label_lower
        object_id = object_id or str(obj.pk)
    if shop is None and user is not None:
        shop_id = getattr(user, "shop_id", None)
    else:
        shop_id = getattr(shop, "pk", shop)
    return AuditLog.objects.create(
        action=action,
        user=user if getattr(user, "is_authenticated", False) else None,
        shop_id=shop_id,
        object_type=object_type,
        object_id=str(object_id),
        old=_clean(old),
        new=_clean(new),
        ip=get_client_ip(request) if request is not None else None,
    )
