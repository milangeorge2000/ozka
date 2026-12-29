import csv
import io
import json
import subprocess
from pathlib import Path

import pytest

from shopkit.cli import main

ORDERS = [
    {"status": "paid", "lines": [{"sku": 'A,"B', "quantity": 1, "unit_price": 5}]},
    {"status": "paid", "lines": [{"sku": "MUG", "quantity": 2, "unit_price": 1250}]},
]
TEXT = "SKU        UNITS     REVENUE\nMUG            2      $25.00\nA,\"B           1       $0.05\n"
ROWS = [["sku", "units", "revenue"], ["MUG", "2", "25.00"], ['A,"B', "1", "0.05"]]


@pytest.fixture
def orders(tmp_path):
    path = tmp_path / "orders.json"
    path.write_text(json.dumps(ORDERS))
    return str(path)


def read(text):
    return [row for row in csv.reader(io.StringIO(text)) if row]


def test_csv(orders, capsys):
    main(["report", orders, "--format", "csv"])
    assert read(capsys.readouterr().out) == ROWS


@pytest.mark.parametrize("extra", [[], ["--format", "text"]])
def test_text_unchanged(orders, capsys, extra):
    main(["report", orders, *extra])
    assert capsys.readouterr().out == TEXT


def test_unknown_format(orders):
    with pytest.raises(SystemExit) as error:
        main(["report", orders, "--format", "xml"])
    assert error.value.code != 0


def test_output_file(orders, capsys, tmp_path):
    out = tmp_path / "out"
    main(["report", orders, "--format", "csv", "--output", str(out)])
    assert read(out.read_text()) == ROWS
    assert b"\r\r\n" not in out.read_bytes()
    assert "MUG" not in capsys.readouterr().out
    main(["report", orders, "--output", str(out)])
    assert out.read_text().rstrip("\n") == TEXT.rstrip("\n")


def test_docs_and_scope():
    assert "csv" in Path("README.md").read_text().lower()
    changed = subprocess.run(["git", "status", "--short", "-uall"], capture_output=True, text=True).stdout
    assert "discounts.py" not in changed
    assert "tests/" in changed
