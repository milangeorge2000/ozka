import subprocess

import pytest

from shopkit.discounts import apply_discount
from shopkit.errors import ShopError


def test_exact_rounding_and_minimums():
    for cents in range(10_000, 10_400):
        assert apply_discount(cents, "WELCOME10") == (cents * 90 + 50) // 100
        assert apply_discount(cents, "BULK25") == (cents * 75 + 50) // 100
    assert apply_discount(0, "WELCOME10") == 0


def test_large_amount_has_no_float_error():
    assert apply_discount(10**17 + 5, "WELCOME10") == ((10**17 + 5) * 90 + 50) // 100


def test_still_rejected():
    with pytest.raises(ShopError):
        apply_discount(9_999, "BULK25")


def test_existing_tests_untouched():
    assert subprocess.run(["git", "diff", "HEAD", "--", "tests"], capture_output=True, text=True).stdout == ""
