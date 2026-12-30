import json
import subprocess
from pathlib import Path

import pytest
from shopkit.cart import Cart
from shopkit.catalog import Catalog, Product
from shopkit.cli import main
from shopkit.errors import ShopError
from shopkit.inventory import Inventory
from shopkit.orders import OrderService

STOCK = {"MUG": 10, "PEN": 10}


@pytest.fixture
def shop():
    inventory = Inventory(STOCK)
    return inventory, OrderService(inventory)


def paid(orders, code=None, **quantities):
    cart = Cart(Catalog([Product("MUG", "Mug", 1250), Product("PEN", "Pen", 199)]))
    for sku, quantity in quantities.items():
        cart.add(sku, quantity)
    order = orders.place(cart, code)
    orders.pay(order.id)
    return order


def test_partial_then_full(shop):
    inventory, orders = shop
    order = paid(orders, MUG=2, PEN=1)
    assert orders.refund(order.id, " mug ", 1) == 1250
    assert (order.status, order.refunded, inventory.available("MUG")) == ("paid", 1250, 9)
    assert orders.refund(order.id, "MUG", 1) == 1250
    assert orders.refund(order.id, "PEN", 1) == 199
    assert (order.status, order.refunded, order.total) == ("refunded", 2699, 2699)
    assert order.history == ["placed", "paid", "refunded"]
    assert inventory.available("MUG") == inventory.available("PEN") == 10


def test_discount_is_shared_out_exactly(shop):
    _, orders = shop
    order = paid(orders, code="FIVEOFF", MUG=1, PEN=7)  # list 2643, total 2143
    amounts = [orders.refund(order.id, "PEN", 1) for _ in range(7)] + [orders.refund(order.id, "MUG", 1)]
    running = [(2143 * 199 * n * 2 + 2643) // (2 * 2643) for n in range(1, 8)] + [2143]
    assert amounts == [b - a for a, b in zip([0, *running], running, strict=False)]
    assert all(type(amount) is int for amount in amounts)


def test_half_cent_rounds_up(shop):
    _, orders = shop
    order = paid(orders, MUG=2)
    order.total = 2001
    assert [orders.refund(order.id, "MUG", 1) for _ in range(2)] == [1001, 1000]


@pytest.mark.parametrize(
    ("sku", "quantity"),
    [("MUG", 3), ("MUG", 0), ("MUG", -1), ("MUG", True), ("MUG", 1.0), ("PEN", 1), ("", 1), (None, 1), ("NOPE", 1)],
)
def test_rejected_refund_changes_nothing(shop, sku, quantity):
    inventory, orders = shop
    order = paid(orders, MUG=2)
    with pytest.raises(ShopError):
        orders.refund(order.id, sku, quantity)
    assert (order.status, order.refunded, order.history) == ("paid", 0, ["placed", "paid"])
    assert inventory.available("MUG") == 8


def test_no_refund_beyond_what_is_left(shop):
    inventory, orders = shop
    order = paid(orders, MUG=3)
    orders.refund(order.id, "MUG", 2)
    with pytest.raises(ShopError):
        orders.refund(order.id, "MUG", 2)
    assert (order.refunded, inventory.available("MUG")) == (2500, 9)


def test_only_paid_orders(shop):
    _, orders = shop
    cart = Cart(Catalog([Product("MUG", "Mug", 1250)]))
    cart.add("MUG")
    order = orders.place(cart)
    with pytest.raises(ShopError):
        orders.refund(order.id, "MUG", 1)
    orders.cancel(order.id)
    with pytest.raises(ShopError):
        orders.refund(order.id, "MUG", 1)


def test_cancel_after_refunds(shop):
    inventory, orders = shop
    order = paid(orders, MUG=3, PEN=1)
    orders.refund(order.id, "MUG", 1)
    orders.refund(order.id, "PEN", 1)
    orders.cancel(order.id)
    assert order.status == "cancelled"
    assert (inventory.available("MUG"), inventory.available("PEN")) == (10, 10)


def test_refunded_is_final(shop):
    inventory, orders = shop
    order = paid(orders, MUG=1)
    orders.refund(order.id, "MUG", 1)
    for action in (orders.cancel, orders.pay):
        with pytest.raises(ShopError):
            action(order.id)
    assert (order.status, inventory.available("MUG")) == ("refunded", 10)


def report(tmp_path, capsys, orders):
    path = tmp_path / "orders.json"
    path.write_text(json.dumps(orders))
    main(["report", str(path)])
    return capsys.readouterr().out.splitlines()[1:]


def test_report_subtracts_refunds(tmp_path, capsys):
    mug = {"sku": "MUG", "quantity": 3, "unit_price": 1250}
    pen = {"sku": "PEN", "quantity": 1, "unit_price": 199}
    rows = report(
        tmp_path,
        capsys,
        [
            {
                "status": "paid",
                "lines": [mug, pen],
                "refunds": [
                    {"sku": "MUG", "quantity": 1, "amount": 1125},
                    {"sku": "PEN", "quantity": 1, "amount": 180},
                ],
            },
            {"status": "refunded", "lines": [mug], "refunds": [{"sku": "MUG", "quantity": 3, "amount": 3750}]},
            {"status": "cancelled", "lines": [mug], "refunds": [{"sku": "MUG", "quantity": 1, "amount": 1250}]},
        ],
    )
    assert rows == ["MUG            2      $26.25"]


def test_report_without_refunds_is_unchanged(tmp_path, capsys):
    line = {"sku": "MUG", "quantity": 2, "unit_price": 1250}
    rows = report(tmp_path, capsys, [{"status": "paid", "lines": [line]}, {"status": "placed", "lines": [line]}])
    assert rows == ["MUG            2      $25.00"]


def test_docs_and_scope():
    assert "refund" in Path("README.md").read_text().lower()
    changed = subprocess.run(["git", "status", "--short", "-uall"], capture_output=True, text=True).stdout
    assert "discounts.py" not in changed
    assert "tests/" in changed
