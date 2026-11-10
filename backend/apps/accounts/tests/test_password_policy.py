import pytest
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError

from apps.accounts.tests.factories import DEFAULT_PASSWORD, UserFactory
from apps.accounts.validators import StrongPasswordValidator

pytestmark = pytest.mark.django_db

CHANGE = "/api/v1/auth/change-password/"


class FakeUser:
    username = "baraka_admin"
    full_name = "Aziz Karimov"


@pytest.mark.parametrize(
    "password",
    ["Kuchli-Parol-2026", "Zx9!qwerty7Lm", "Savdo#Tizim_77", "aB3$aB3$aB3$"],
)
def test_strong_passwords_pass(password):
    StrongPasswordValidator().validate(password, FakeUser())


@pytest.mark.parametrize(
    ("password", "fragment"),
    [
        ("Ab1!xyz", "10 belgi"),
        ("kuchli-parol-2026", "katta"),
        ("KUCHLI-PAROL-2026", "kichik"),
        ("Kuchli-Parol-Yangi", "raqam"),
        ("KuchliParol2026x", "maxsus"),
        ("Kuchli-Paaarol-2026", "3 marta"),
        ("Kuchli Parol-2026", "bo'sh joy"),
        ("Baraka_admin-2026!", "login yoki ism"),
        ("Super-Aziz-2026x", "login yoki ism"),
    ],
)
def test_weak_passwords_are_rejected_with_reason(password, fragment):
    with pytest.raises(ValidationError) as exc:
        StrongPasswordValidator().validate(password, FakeUser())
    assert any(fragment in message for message in exc.value.messages)


def test_all_reasons_reported_at_once():
    with pytest.raises(ValidationError) as exc:
        StrongPasswordValidator().validate("abc", FakeUser())
    assert len(exc.value.messages) >= 4


def test_full_django_chain_rejects_common_and_numeric(shop_admin):
    for password in ("123456789012", "password1234"):
        with pytest.raises(ValidationError):
            validate_password(password, shop_admin)


class TestChangePasswordApi:
    def test_weak_password_lists_every_failed_rule(self, auth_client, shop_admin):
        response = auth_client(shop_admin).post(
            CHANGE, {"old_password": DEFAULT_PASSWORD, "new_password": "parol123"}, format="json"
        )
        assert response.status_code == 400
        messages = response.json()["fields"]["new_password"]
        assert len(messages) >= 3

    def test_strong_password_accepted(self, auth_client, shop_admin):
        response = auth_client(shop_admin).post(
            CHANGE, {"old_password": DEFAULT_PASSWORD, "new_password": "Yangi#Kuchli_2026"}, format="json"
        )
        assert response.status_code == 200
        shop_admin.refresh_from_db()
        assert shop_admin.check_password("Yangi#Kuchli_2026")

    def test_voluntary_change_without_forced_flag(self, auth_client, shop):
        user = UserFactory(shop=shop, must_change_password=False)
        response = auth_client(user).post(
            CHANGE, {"old_password": DEFAULT_PASSWORD, "new_password": "Ixtiyoriy#Parol9"}, format="json"
        )
        assert response.status_code == 200
