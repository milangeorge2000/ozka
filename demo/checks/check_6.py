import json
import os
import subprocess
from pathlib import Path

import pytest
from shopkit.cart import Cart
from shopkit.catalog import Catalog, Product
from shopkit.cli import main
from shopkit.errors import ShopError
from shopkit.inventory import Inventory
from shopkit.orders import OrderService
from shopkit.store import load, save


def cart(price=1250, quantity=1, name="Mug"):
    result = Cart(Catalog([Product("MUG", name, price)]))
    result.add("MUG", quantity)
    return result


@pytest.fixture
def saved(tmp_path):
    """Order 1 is placed, 2 is paid with a discount, 3 is cancelled."""
    inventory = Inventory({"PEN": 0, "MUG": 10})
    orders = OrderService(inventory)
    orders.place(cart(quantity=2))
    orders.place(cart(quantity=3), "FIVEOFF")
    orders.pay(2)
    orders.place(cart())
    orders.cancel(3)
    path = tmp_path / "shop.json"
    save(str(path), inventory, orders)
    return path, inventory, orders


def facts(order):
    lines = [(p.sku, p.name, p.price, quantity) for p, quantity in order.lines]
    return order.id, lines, order.total, order.status, order.history


def test_round_trip(saved):
    path, _, before = saved
    inventory, orders = load(path)
    assert [facts(orders.get(n)) for n in (1, 2, 3)] == [facts(before.get(n)) for n in (1, 2, 3)]
    assert (inventory.available("MUG"), inventory.available("PEN")) == (5, 0)


def test_loaded_shop_works(saved):
    inventory, orders = load(saved[0])
    orders.cancel(1)
    assert inventory.available("MUG") == 7
    assert orders.place(cart(price=9999)).id == 4
    assert (inventory.available("MUG"), orders.get(2).lines[0][0].price) == (6, 1250)


def test_ids_continue_over_several_saves(saved):
    path = saved[0]
    for expected in (4, 5):
        inventory, orders = load(path)
        assert orders.place(cart()).id == expected
        save(path, inventory, orders)


def test_saving_does_not_use_up_ids(saved):
    path, inventory, orders = saved
    save(path, inventory, orders)
    assert orders.place(cart()).id == 4


def test_empty_shop(tmp_path):
    inventory = Inventory()
    save(tmp_path / "s.json", inventory, OrderService(inventory))
    inventory, orders = load(tmp_path / "s.json")
    inventory.release("MUG", 1)
    assert orders.place(cart()).id == 1


def test_failed_swap_keeps_old_file(saved, monkeypatch):
    path, inventory, orders = saved
    before = path.read_bytes()
    orders.place(cart())

    def fail(*args, **kwargs):
        raise OSError("disk trouble")

    monkeypatch.setattr(os, "replace", fail)
    monkeypatch.setattr(os, "rename", fail)
    with pytest.raises((OSError, ShopError)):
        save(path, inventory, orders)
    assert path.read_bytes() == before
    assert os.listdir(path.parent) == [path.name]


def test_failed_write_keeps_old_file(saved):
    path, inventory, orders = saved
    before = path.read_bytes()
    orders.place(cart(name=object()))
    with pytest.raises(Exception):
        save(path, inventory, orders)
    assert path.read_bytes() == before
    assert os.listdir(path.parent) == [path.name]


@pytest.mark.parametrize("text", ["", "{", "[]", "{}", "null", "3"])
def test_bad_file(tmp_path, text):
    path = tmp_path / "bad.json"
    path.write_text(text)
    with pytest.raises(ShopError):
        load(path)


def test_negative_stock_and_missing_file(saved):
    path = saved[0]
    text = path.read_text()
    data = json.loads(text)

    def negate(node):
        if isinstance(node, dict):
            return {k: -5 if k == "MUG" and v == 5 else negate(v) for k, v in node.items()}
        if isinstance(node, list):
            return ["MUG", -5] if node == ["MUG", 5] else [negate(v) for v in node]
        return node

    if negate(data) != data:  # skipped only for a layout this cannot find the stock in
        path.write_text(json.dumps(negate(data)))
        with pytest.raises(ShopError):
            load(path)
    with pytest.raises(ShopError):
        load(path.parent / "missing.json")


def test_cli(saved, capsys):
    path = str(saved[0])
    main(["stock", path])
    assert capsys.readouterr().out == "MUG 5\nPEN 0\n"
    main(["pay", path, "1"])
    assert capsys.readouterr().out == "order 1 is paid\n"
    main(["cancel", path, "2"])
    assert capsys.readouterr().out == "order 2 is cancelled\n"
    inventory, orders = load(path)
    assert (orders.get(1).status, orders.get(2).status, inventory.available("MUG")) == ("paid", "cancelled", 8)


@pytest.mark.parametrize("command", [["pay", "2"], ["pay", "99"], ["cancel", "99"]])
def test_cli_errors(saved, capsys, command):
    path = saved[0]
    before = path.read_bytes()
    with pytest.raises(SystemExit) as error:
        main([command[0], str(path), command[1]])
    output = capsys.readouterr()
    assert (error.value.code, output.out) == (1, "")
    assert output.err.startswith("error: ")
    assert path.read_bytes() == before


def test_cli_missing_file_and_report(tmp_path, capsys):
    with pytest.raises(SystemExit) as error:
        main(["stock", str(tmp_path / "missing.json")])
    assert error.value.code == 1
    path = tmp_path / "orders.json"
    path.write_text(json.dumps([{"status": "paid", "lines": [{"sku": "MUG", "quantity": 2, "unit_price": 1250}]}]))
    capsys.readouterr()
    main(["report", str(path)])
    assert capsys.readouterr().out == "SKU        UNITS     REVENUE\nMUG            2      $25.00\n"


def test_docs_and_scope():
    assert "stock" in Path("README.md").read_text().lower()
    changed = subprocess.run(["git", "status", "--short", "-uall"], capture_output=True, text=True).stdout
    assert "discounts.py" not in changed
    assert "tests/" in changed
