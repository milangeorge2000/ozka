# shopkit

    python -m shopkit.cli report orders.json

Prints units sold and revenue per product. `orders.json` is a list of orders:
`{"status": "paid", "lines": [{"sku": "MUG", "quantity": 2, "unit_price": 1250}]}`.
