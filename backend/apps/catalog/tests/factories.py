from decimal import Decimal

import factory

from apps.catalog.models import Product
from apps.shops.tests.factories import ShopFactory


class ProductFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Product

    shop = factory.SubFactory(ShopFactory)
    code = factory.Sequence(lambda n: f"P{n:05d}")
    name = factory.Sequence(lambda n: f"Mahsulot {n}")
    price = Decimal("12500.00")
    cost_price = Decimal("9000.00")
    unit = "dona"
