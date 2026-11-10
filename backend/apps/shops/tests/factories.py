import factory

from apps.shops.models import Shop


class ShopFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Shop

    name = factory.Sequence(lambda n: f"Do'kon {n}")
    slug = factory.Sequence(lambda n: f"shop-{n:04d}")
    phone = "+998901234567"
    region = "tashkent_city"
