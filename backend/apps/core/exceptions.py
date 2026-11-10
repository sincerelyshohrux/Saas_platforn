"""Uniform error shape: {"code": str, "detail": str, "fields"?: {field: [messages]}}."""

import logging

from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.http import Http404
from rest_framework import exceptions, status
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError

from .errors import AccessDenied, BusinessError

logger = logging.getLogger(__name__)

__all__ = ["AccessDenied", "BusinessError", "api_exception_handler"]


DEFAULT_MESSAGES = {
    "validation_error": "Ma'lumotlar noto'g'ri.",
    "not_authenticated": "Tizimga kirish talab qilinadi.",
    "token_not_valid": "Sessiya muddati tugagan. Qaytadan kiring.",
    "authentication_failed": "Autentifikatsiya muvaffaqiyatsiz.",
    "permission_denied": "Bu amal uchun ruxsat yo'q.",
    "not_found": "Topilmadi.",
    "method_not_allowed": "Bu metod qo'llab-quvvatlanmaydi.",
    "throttled": "Juda ko'p so'rov. Birozdan keyin urinib ko'ring.",
    "parse_error": "So'rov tanasi noto'g'ri formatda.",
    "unsupported_media_type": "Fayl yoki kontent turi qo'llab-quvvatlanmaydi.",
    "not_acceptable": "So'ralgan format qo'llab-quvvatlanmaydi.",
    "server_error": "Serverda xatolik yuz berdi.",
}


def _flatten_fields(data) -> dict[str, list[str]]:
    """Turn DRF's nested ValidationError detail into {field: [messages]}; nested paths use dots."""
    result: dict[str, list[str]] = {}

    def walk(value, prefix: str) -> None:
        if isinstance(value, dict):
            for key, inner in value.items():
                walk(inner, f"{prefix}.{key}" if prefix else str(key))
        elif isinstance(value, list):
            if all(not isinstance(v, (dict, list)) for v in value):
                result.setdefault(prefix or "non_field_errors", []).extend(str(v) for v in value)
            else:
                for index, inner in enumerate(value):
                    if inner:
                        walk(inner, f"{prefix}.{index}" if prefix else str(index))
        else:
            result.setdefault(prefix or "non_field_errors", []).append(str(value))

    walk(data, "")
    return result


def _body(code: str, detail: str, fields: dict | None = None) -> dict:
    body = {"code": code, "detail": detail}
    if fields:
        body["fields"] = fields
    return body


def api_exception_handler(exc, context):
    if isinstance(exc, Http404):
        exc = exceptions.NotFound()
    elif isinstance(exc, DjangoPermissionDenied):
        exc = exceptions.PermissionDenied()
    elif isinstance(exc, (InvalidToken, TokenError)):
        exc = exceptions.AuthenticationFailed(code="token_not_valid")

    response = drf_exception_handler(exc, context)
    if response is None:
        logger.exception("Unhandled API error", exc_info=exc)
        return Response(
            _body("server_error", DEFAULT_MESSAGES["server_error"]),
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    if isinstance(exc, BusinessError):
        response.data = _body(exc.code, str(exc.detail), exc.fields)
        return response

    if isinstance(exc, exceptions.ValidationError):
        response.data = _body(
            "validation_error", DEFAULT_MESSAGES["validation_error"], _flatten_fields(exc.detail)
        )
        return response

    if isinstance(exc, exceptions.NotAuthenticated):
        code = "not_authenticated"
    elif isinstance(exc, exceptions.AuthenticationFailed):
        code = "token_not_valid"
    elif isinstance(exc, exceptions.Throttled):
        code = "throttled"
    elif isinstance(exc, exceptions.NotFound):
        code = "not_found"
    elif isinstance(exc, exceptions.MethodNotAllowed):
        code = "method_not_allowed"
    elif isinstance(exc, exceptions.PermissionDenied):
        code = exc.code if isinstance(exc, AccessDenied) else "permission_denied"
    elif isinstance(exc, exceptions.ParseError):
        code = "parse_error"
    elif isinstance(exc, exceptions.UnsupportedMediaType):
        code = "unsupported_media_type"
    elif isinstance(exc, exceptions.NotAcceptable):
        code = "not_acceptable"
    else:
        codes = exc.get_codes() if isinstance(exc, exceptions.APIException) else None
        code = codes if isinstance(codes, str) else "error"

    if isinstance(exc, (exceptions.NotAuthenticated, exceptions.AuthenticationFailed)):
        # DRF uses 403 when no authenticate_header exists; our JWT auth always provides one.
        response.status_code = status.HTTP_401_UNAUTHORIZED

    detail = exc.detail if isinstance(exc, exceptions.APIException) else ""
    if isinstance(detail, (dict, list)):
        detail = ""
    message = str(detail) if isinstance(exc, AccessDenied) else ""
    response.data = _body(code, message or DEFAULT_MESSAGES.get(code, str(detail) or code))
    return response
