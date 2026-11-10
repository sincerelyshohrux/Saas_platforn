from django.conf import settings


def get_client_ip(request) -> str | None:
    """Client IP honouring exactly NUM_PROXIES trusted reverse proxies (never trust arbitrary XFF)."""
    meta = getattr(request, "META", {})
    num_proxies = settings.REST_FRAMEWORK.get("NUM_PROXIES") or 0
    xff = meta.get("HTTP_X_FORWARDED_FOR")
    if num_proxies and xff:
        addrs = [a.strip() for a in xff.split(",") if a.strip()]
        if addrs:
            return addrs[-min(num_proxies, len(addrs))]
    return meta.get("REMOTE_ADDR")
