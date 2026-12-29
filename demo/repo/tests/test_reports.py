import json

from shopkit.cli import main
from shopkit.reports import sales_by_product

ORDERS = [
    {"status": "paid", "lines": [{"sku": "PEN", "quantity": 3, "unit_price": 199}]},
    {"status": "paid", "lines": [{"sku": "MUG", "quantity": 2, "unit_price": 1250}]},
    {"status": "cancelled", "lines": [{"sku": "MUG", "quantity": 9, "unit_price": 1250}]},
]


def test_only_paid_orders_count():
    assert sales_by_product(ORDERS) == [
        {"sku": "MUG", "units": 2, "revenue": 2500},
        {"sku": "PEN", "units": 3, "revenue": 597},
    ]


def test_cli_prints_table(tmp_path, capsys):
    path = tmp_path / "orders.json"
    path.write_text(json.dumps(ORDERS))
    main(["report", str(path)])
    assert "$25.00" in capsys.readouterr().out
