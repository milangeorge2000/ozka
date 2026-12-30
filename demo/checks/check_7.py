import subprocess
import threading
from pathlib import Path

import pytest
from shopkit.cart import Cart
from shopkit.catalog import Catalog, Product
from shopkit.errors import ShopError
from shopkit.inventory import Inventory
from shopkit.orders import OrderService


class Clock:
    now = 1000

    def __call__(self):
        return self.now


@pytest.fixture
def shop():
    clock, inventory = Clock(), Inventory({"MUG": 5})
    return clock, inventory, OrderService(inventory, hold_seconds=60, clock=clock)


def cart(quantity=2):
    result = Cart(Catalog([Product("MUG", "Mug", 1250)]))
    result.add("MUG", quantity)
    return result


def test_stock_returns_exactly_on_time(shop):
    clock, inventory, orders = shop
    orders.place(cart())
    clock.now += 59
    assert inventory.available("MUG") == 3
    clock.now += 1
    assert inventory.available("MUG") == 5
    clock.now += 1000
    assert inventory.available("MUG") == 5


def test_reserve_sees_freed_stock(shop):
    clock, inventory, orders = shop
    orders.place(cart(5))
    clock.now += 60
    inventory.reserve("MUG", 5)
    assert inventory.available("MUG") == 0


def test_place_sees_freed_stock(shop):
    clock, inventory, orders = shop
    first = orders.place(cart(5))
    clock.now += 60
    second = orders.place(cart(5))
    assert (orders.get(first.id).status, orders.get(second.id).status) == ("expired", "placed")
    assert inventory.available("MUG") == 0


def test_expired_order(shop):
    clock, inventory, orders = shop
    order = orders.place(cart())
    clock.now += 60
    for action in (orders.pay, orders.cancel):
        with pytest.raises(ShopError):
            action(order.id)
    order = orders.get(order.id)
    assert (order.status, order.history) == ("expired", ["placed", "expired"])
    assert inventory.available("MUG") == 5


def test_get_alone_shows_expiry(shop):
    clock, _, orders = shop
    order = orders.place(cart())
    clock.now += 60
    assert orders.get(order.id).status == "expired"


def test_paid_and_cancelled_never_expire(shop):
    clock, inventory, orders = shop
    paid, cancelled = orders.place(cart(1)), orders.place(cart(2))
    orders.pay(paid.id)
    orders.cancel(cancelled.id)
    clock.now += 1000
    assert inventory.available("MUG") == 4
    assert orders.get(paid.id).history == ["placed", "paid"]
    assert orders.get(cancelled.id).history == ["placed", "cancelled"]
    orders.cancel(paid.id)
    assert inventory.available("MUG") == 5


def test_two_services_share_stock(shop):
    clock, inventory, slow = shop
    fast = OrderService(inventory, hold_seconds=10, clock=clock)
    slow.place(cart(2))
    fast.place(cart(3))
    assert inventory.available("MUG") == 0
    clock.now += 10
    assert inventory.available("MUG") == 3
    clock.now += 50
    assert inventory.available("MUG") == 5


def test_failed_order_does_not_free_stock_later(shop):
    clock, inventory, orders = shop
    with pytest.raises(ShopError):
        orders.place(cart(6))
    clock.now += 60
    assert inventory.available("MUG") == 5


def test_defaults():
    inventory = Inventory({"MUG": 5})
    order = OrderService(inventory).place(cart())
    assert (order.status, inventory.available("MUG"), threading.active_count()) == ("placed", 3, 1)
    plain = Inventory({"MUG": 1})
    plain.reserve("MUG", 1)
    plain.release("MUG", 2)
    assert plain.available("MUG") == 2


def test_docs_and_scope():
    assert "expire" in Path("README.md").read_text().lower()
    changed = subprocess.run(["git", "status", "--short", "-uall"], capture_output=True, text=True).stdout
    assert "discounts.py" not in changed
    assert "tests/" in changed
