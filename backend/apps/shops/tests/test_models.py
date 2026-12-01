from datetime import timedelta

import pytest
import time_machine
from django.db import DataError, IntegrityError, transaction
from django.utils import timezone

from apps.shops.models import Region
from apps.shops.tests.factories import ShopFactory

pytestmark = pytest.mark.django_db


def test_new_shop_gets_30_day_trial():
    with time_machine.travel("2026-11-09 10:00:00+05:00", tick=False):
        shop = ShopFactory()
        assert shop.plan_expires_at == timezone.now() + timedelta(days=30)
        assert shop.is_subscription_active


def test_subscription_expiry():
    shop = ShopFactory(plan_expires_at=timezone.now() - timedelta(seconds=1))
    assert not shop.is_subscription_active
    shop.plan_expires_at = None
    assert shop.is_subscription_active


@pytest.mark.parametrize("slug", ["ab", "-abc", "abc-", "ABC", "a b c", "abc_d", "x" * 41])
def test_slug_format_enforced_by_db(slug):
    with pytest.raises((IntegrityError, DataError)), transaction.atomic():
        ShopFactory(slug=slug)


def test_slug_unique():
    ShopFactory(slug="my-shop")
    with pytest.raises(IntegrityError), transaction.atomic():
        ShopFactory(slug="my-shop")


def test_fourteen_regions():
    assert len(Region.choices) == 14
