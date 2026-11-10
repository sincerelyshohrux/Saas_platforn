import factory

from apps.customers.models import Customer
from apps.shops.tests.factories import ShopFactory


class CustomerFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Customer

    shop = factory.SubFactory(ShopFactory)
    name = factory.Sequence(lambda n: f"Mijoz {n:04d}")
    phone = factory.Sequence(lambda n: f"+99890{n:07d}")
    region = "tashkent_city"
