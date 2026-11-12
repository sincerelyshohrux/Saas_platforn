"""Role constants. Kept free of DRF/Django model imports to avoid import cycles."""


class Role:
    SUPER_ADMIN = "SUPER_ADMIN"
    SHOP_ADMIN = "SHOP_ADMIN"
    AGENT = "AGENT"
    DRIVER = "DRIVER"
    CUSTOMER = "CUSTOMER"
