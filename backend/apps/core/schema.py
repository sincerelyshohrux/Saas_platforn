from drf_spectacular.contrib.rest_framework_simplejwt import SimpleJWTScheme


class TenantJWTScheme(SimpleJWTScheme):
    """OpenAPI description of TenantJWTAuthentication (Bearer JWT)."""

    target_class = "apps.core.authentication.TenantJWTAuthentication"
    name = "jwtAuth"
