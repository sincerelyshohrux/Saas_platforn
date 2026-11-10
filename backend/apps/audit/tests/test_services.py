from decimal import Decimal

import pytest
from django.test import RequestFactory

from apps.audit.models import AuditLog
from apps.audit.services import record

pytestmark = pytest.mark.django_db


def test_record_serializes_and_masks(shop_admin):
    request = RequestFactory().post("/", REMOTE_ADDR="192.168.1.5")
    entry = record(
        "product.price_changed",
        user=shop_admin,
        obj=shop_admin.shop,
        old={"price": Decimal("12500.00")},
        new={"price": Decimal("13000.00"), "temp_password": "secret!"},
        request=request,
    )
    entry.refresh_from_db()
    assert entry.shop_id == shop_admin.shop_id
    assert entry.object_type == "shops.shop"
    assert entry.object_id == str(shop_admin.shop_id)
    assert entry.old == {"price": "12500.00"}
    assert entry.new == {"price": "13000.00", "temp_password": "***"}
    assert entry.ip == "192.168.1.5"


def test_super_admin_action_has_no_shop_unless_given(super_admin, shop):
    assert record("x", user=super_admin).shop_id is None
    assert record("shop.created", user=super_admin, shop=shop).shop_id == shop.id
    assert AuditLog.objects.count() == 2
