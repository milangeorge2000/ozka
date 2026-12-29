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


def test_place_reserves_stock(shop):
    cart, inventory, orders = shop
    cart.add("MUG", 2)
    assert orders.place(cart).total == 2500
    assert inventory.available("MUG") == 3


def test_cancel_returns_stock(shop):
    cart, inventory, orders = shop
    cart.add("MUG", 2)
    order = orders.place(cart)
    orders.cancel(order.id)
    assert inventory.available("MUG") == 5
    assert order.status == "cancelled"


def test_cannot_pay_cancelled(shop):
    cart, _, orders = shop
    cart.add("MUG")
    order = orders.place(cart)
    orders.cancel(order.id)
    with pytest.raises(ShopError):
        orders.pay(order.id)
