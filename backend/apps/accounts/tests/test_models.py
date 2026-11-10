import pytest
from django.db import IntegrityError, transaction

from apps.accounts.models import User
from apps.accounts.tests.factories import UserFactory
from apps.core.roles import Role

pytestmark = pytest.mark.django_db


def test_super_admin_cannot_have_shop(shop):
    with pytest.raises(IntegrityError), transaction.atomic():
        UserFactory(role=Role.SUPER_ADMIN, shop=shop)


@pytest.mark.parametrize("role", [Role.SHOP_ADMIN, Role.AGENT, Role.CUSTOMER])
def test_shop_roles_require_shop(role):
    with pytest.raises(IntegrityError), transaction.atomic():
        UserFactory(role=role, shop=None)


def test_invalid_role_rejected(shop):
    with pytest.raises(IntegrityError), transaction.atomic():
        UserFactory(role="HACKER", shop=shop)


def test_username_unique_case_insensitive(shop):
    UserFactory(username="Ali", shop=shop)
    with pytest.raises(IntegrityError), transaction.atomic():
        UserFactory(username="ali", shop=shop)


def test_natural_key_lookup_is_case_insensitive(shop):
    user = UserFactory(username="Vali", shop=shop)
    assert User.objects.get_by_natural_key("VALI") == user


def test_create_superuser_defaults():
    user = User.objects.create_superuser("owner", password="Very-strong-pass-1")
    assert user.role == Role.SUPER_ADMIN
    assert user.shop is None
    assert user.id.version == 7


def test_bump_token_version_is_atomic_increment(shop_admin):
    shop_admin.bump_token_version()
    shop_admin.bump_token_version()
    shop_admin.refresh_from_db()
    assert shop_admin.token_version == 2
