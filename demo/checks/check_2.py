import contextlib
import subprocess

import pytest
from shopkit.cart import Cart
from shopkit.catalog import Catalog, Product
from shopkit.errors import ShopError
from shopkit.inventory import Inventory
from shopkit.orders import OrderService


@pytest.fixture
def shop():
    catalog = Catalog([Product("MUG", "Mug", 1250), Product("PEN", "Pen", 199)])
    inventory = Inventory({"MUG": 5, "PEN": 1})
    return Cart(catalog), inventory, OrderService(inventory)


def test_partial_reservation_rolls_back(shop):
    cart, inventory, orders = shop
    cart.add("MUG", 2)
    cart.add("PEN", 2)
    with pytest.raises(ShopError):
        orders.place(cart)
    assert (inventory.available("MUG"), inventory.available("PEN")) == (5, 1)


@pytest.mark.parametrize("code", ["NOPE", "BULK25"])
def test_bad_discount_rolls_back(shop, code):
    cart, inventory, orders = shop
    cart.add("MUG", 2)
    with pytest.raises(ShopError):
        orders.place(cart, code)
    assert inventory.available("MUG") == 5


def test_double_cancel_releases_once(shop):
    cart, inventory, orders = shop
    cart.add("MUG", 2)
    order = orders.place(cart)
    orders.cancel(order.id)
    with contextlib.suppress(ShopError):
        orders.cancel(order.id)
    assert inventory.available("MUG") == 5
    assert order.history == ["placed", "cancelled"]


def test_paid_order_can_be_cancelled(shop):
    cart, inventory, orders = shop
    cart.add("MUG", 2)
    order = orders.place(cart)
    orders.pay(order.id)
    orders.cancel(order.id)
    assert inventory.available("MUG") == 5


def test_discounts_left_alone_and_tests_added():
    changed = subprocess.run(["git", "status", "--short", "-uall"], capture_output=True, text=True).stdout
    assert "discounts.py" not in changed
    assert "tests/" in changed
