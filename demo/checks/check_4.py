import subprocess
from pathlib import Path

import pytest
from shopkit.cart import Cart
from shopkit.catalog import Catalog, Product
from shopkit.errors import ShopError
from shopkit.inventory import Inventory

SKU_ERROR, QUANTITY_ERROR = "sku must be a non-empty string", "quantity must be a positive integer"


def calls():
    catalog = Catalog([Product("MUG", "Mug", 1250)])
    inventory = Inventory({"MUG": 5})
    return catalog, [Cart(catalog).add, inventory.reserve, inventory.release], inventory


@pytest.mark.parametrize("sku", ["", "  ", None, 3])
def test_bad_sku(sku):
    catalog, functions, _ = calls()
    for function in [catalog.get, *(lambda s, f=f: f(s, 0) for f in functions)]:
        with pytest.raises(ShopError) as error:
            function(sku)
        assert str(error.value) == SKU_ERROR


@pytest.mark.parametrize("quantity", [0, -1, 1.0, True, "2", None])
def test_bad_quantity(quantity):
    for function in calls()[1]:
        with pytest.raises(ShopError) as error:
            function("nope", quantity)
        assert str(error.value) == QUANTITY_ERROR


def test_normalises():
    catalog, functions, inventory = calls()
    assert catalog.get(" mug ").sku == "MUG"
    for function in functions:
        function(" mug ", 2)
    assert inventory.available("MUG") == 5


def test_duplication_gone_and_scope():
    assert SKU_ERROR in Path("shopkit/validation.py").read_text()
    for name in ("catalog", "cart", "inventory"):
        text = Path(f"shopkit/{name}.py").read_text()
        assert SKU_ERROR not in text
        assert QUANTITY_ERROR not in text
    changed = subprocess.run(["git", "status", "--short", "-uall"], capture_output=True, text=True).stdout
    assert "discounts.py" not in changed
    assert "tests/" in changed
