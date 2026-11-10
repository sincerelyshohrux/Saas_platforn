from decimal import Decimal

import factory

from apps.bonuses.models import BonusRule
from apps.shops.tests.factories import ShopFactory


class BonusRuleFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = BonusRule

    shop = factory.SubFactory(ShopFactory)
    product = None
    buy_qty = Decimal("10")
    bonus_qty = Decimal("1")
    is_repeatable = True
