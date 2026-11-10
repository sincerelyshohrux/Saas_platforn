import pytest

from apps.accounts.tests.factories import UserFactory

pytestmark = [pytest.mark.django_db, pytest.mark.urls("apps.core.tests.urls")]


def test_list_only_returns_own_shop(auth_client, shop_admin, agent, other_shop_admin):
    response = auth_client(shop_admin).get("/t/tenant-users/")
    assert response.status_code == 200
    ids = {row["id"] for row in response.json()["results"]}
    assert ids == {str(shop_admin.id), str(agent.id)}


def test_other_shop_object_is_404(auth_client, shop_admin, other_shop_admin):
    response = auth_client(shop_admin).get(f"/t/tenant-users/{other_shop_admin.id}/")
    assert response.status_code == 404
    assert response.json()["code"] == "not_found"


def test_super_admin_has_no_tenant_rows(auth_client, super_admin, shop_admin):
    response = auth_client(super_admin).get("/t/tenant-users/")
    assert response.json()["count"] == 0


def test_pagination_shape_and_max_page_size(auth_client, shop_admin):
    UserFactory.create_batch(105, shop=shop_admin.shop)
    client = auth_client(shop_admin)

    default = client.get("/t/tenant-users/").json()
    assert set(default) == {"count", "next", "previous", "results"}
    assert default["count"] == 106
    assert len(default["results"]) == 25

    capped = client.get("/t/tenant-users/?page_size=1000").json()
    assert len(capped["results"]) == 100
