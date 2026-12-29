import pytest

from shopkit.discounts import apply_discount
from shopkit.errors import ShopError


def test_percent():
    assert apply_discount(5000, "WELCOME10") == 4500


def test_half_cents_round_up():
    assert apply_discount(1005, "WELCOME10") == 905  # 904.5
    assert apply_discount(1025, "WELCOME10") == 923  # 922.5


def test_minimum_is_inclusive():
    assert apply_discount(2000, "FIVEOFF") == 1500


def test_below_minimum():
    with pytest.raises(ShopError):
        apply_discount(1999, "FIVEOFF")
