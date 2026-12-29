import pytest

from shopkit.cart import Cart
from shopkit.catalog import Catalog, Product
from shopkit.errors import ShopError


@pytest.fixture
def cart():
    return Cart(Catalog([Product("MUG", "Mug", 1250), Product("PEN", "Pen", 199)]))


def test_subtotal_adds_lines(cart):
    cart.add("MUG", 2)
    cart.add(" pen ")
    assert cart.subtotal() == 2699


@pytest.mark.parametrize("quantity", [0, -1, 1.5, True, "2"])
def test_bad_quantity(cart, quantity):
    with pytest.raises(ShopError, match="positive integer"):
        cart.add("MUG", quantity)


def test_blank_sku(cart):
    with pytest.raises(ShopError, match="non-empty"):
        cart.add("  ")
