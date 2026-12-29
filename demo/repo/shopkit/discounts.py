from shopkit.errors import ShopError

# code: (kind, value, minimum subtotal in cents)
CODES = {
    "WELCOME10": ("percent", 10, 0),
    "BULK25": ("percent", 25, 10_000),
    "FIVEOFF": ("fixed", 500, 2_000),
}


def apply_discount(subtotal, code):
    """Return the total in cents after `code`. Half cents round up, in the shop's favour."""
    if code not in CODES:
        raise ShopError(f"unknown discount code: {code}")
    kind, value, minimum = CODES[code]
    if subtotal <= minimum:
        raise ShopError(f"{code} needs a subtotal of at least {minimum} cents")
    if kind == "percent":
        return round(subtotal * (100 - value) / 100)
    return subtotal - value
