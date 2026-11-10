import pytest

pytestmark = [pytest.mark.django_db, pytest.mark.urls("apps.core.tests.urls")]


def test_validation_error_shape(auth_client, shop_admin):
    response = auth_client(shop_admin).post("/t/validate/", {"name": "too-long-name"}, format="json")
    assert response.status_code == 400
    body = response.json()
    assert body["code"] == "validation_error"
    assert isinstance(body["detail"], str)
    assert list(body["fields"]) == ["name"]
    assert isinstance(body["fields"]["name"], list)


def test_nested_validation_error_paths(auth_client, shop_admin):
    response = auth_client(shop_admin).post("/t/validate/", {"name": "ok", "items": ["x"]}, format="json")
    assert response.status_code == 400
    assert "items.0" in response.json()["fields"]


def test_business_error_shape(auth_client, shop_admin):
    response = auth_client(shop_admin).post("/t/stock-error/", {}, format="json")
    assert response.status_code == 400
    assert response.json() == {
        "code": "insufficient_stock",
        "detail": "Omborda yetarli mahsulot yo'q.",
        "fields": {"items": ["A1 Daftar: kerak 5, bor 2"]},
    }


def test_not_authenticated_is_401(api_client):
    response = api_client.get("/t/ping/")
    assert response.status_code == 401
    assert response.json()["code"] == "not_authenticated"


def test_garbage_token_is_401_token_not_valid(api_client):
    api_client.credentials(HTTP_AUTHORIZATION="Bearer not-a-jwt")
    response = api_client.get("/t/ping/")
    assert response.status_code == 401
    assert response.json()["code"] == "token_not_valid"


def test_not_found_shape(auth_client, shop_admin):
    response = auth_client(shop_admin).get("/t/tenant-users/00000000-0000-0000-0000-000000000000/")
    assert response.status_code == 404
    assert response.json() == {"code": "not_found", "detail": "Topilmadi."}


def test_method_not_allowed_shape(auth_client, shop_admin):
    response = auth_client(shop_admin).delete("/t/ping/")
    assert response.status_code == 405
    assert response.json()["code"] == "method_not_allowed"


def test_parse_error_shape(auth_client, shop_admin):
    response = auth_client(shop_admin).post("/t/validate/", "{bad json", content_type="application/json")
    assert response.status_code == 400
    assert response.json()["code"] == "parse_error"


def test_role_permission_denied(auth_client, shop_admin):
    response = auth_client(shop_admin).get("/t/admin-only/")
    assert response.status_code == 403
    assert response.json()["code"] == "permission_denied"
