import factory

from apps.accounts.models import User
from apps.core.roles import Role
from apps.shops.tests.factories import ShopFactory

DEFAULT_PASSWORD = "Test-pass-123"


class UserFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = User
        skip_postgeneration_save = True

    username = factory.Sequence(lambda n: f"user{n}")
    full_name = factory.Sequence(lambda n: f"Foydalanuvchi {n}")
    role = Role.SHOP_ADMIN
    shop = factory.SubFactory(ShopFactory)

    @factory.post_generation
    def password(self, create, extracted, **kwargs):
        self.set_password(extracted or DEFAULT_PASSWORD)
        if create:
            self.save(update_fields=["password"])


class SuperAdminFactory(UserFactory):
    role = Role.SUPER_ADMIN
    shop = None
    is_staff = True
    is_superuser = True


class AgentFactory(UserFactory):
    role = Role.AGENT


class DriverFactory(UserFactory):
    role = Role.DRIVER
