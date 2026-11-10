"""Startup guards for production secrets."""

WEAK_MARKERS = ("dev-insecure", "change-me", "changeme", "secret")


class InsecureSettingError(RuntimeError):
    pass


def validate_secret(name: str, value: str, min_length: int) -> None:
    if len(value.encode()) < min_length:
        raise InsecureSettingError(f"{name} must be at least {min_length} bytes long")
    lowered = value.lower()
    if any(marker in lowered for marker in WEAK_MARKERS):
        raise InsecureSettingError(f"{name} looks like a placeholder; generate a random value")
    if len(set(value)) < 10:
        raise InsecureSettingError(f"{name} has too little entropy")


def validate_production_secrets(secret_key: str, jwt_signing_key: str) -> None:
    validate_secret("SECRET_KEY", secret_key, 50)
    validate_secret("JWT_SIGNING_KEY", jwt_signing_key, 32)
    if secret_key == jwt_signing_key:
        raise InsecureSettingError("JWT_SIGNING_KEY must differ from SECRET_KEY")
