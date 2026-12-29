def sales_by_product(orders):
    """Units and revenue per sku for paid orders, highest revenue first."""
    totals = {}
    for order in orders:
        if order["status"] != "paid":
            continue
        for line in order["lines"]:
            units, revenue = totals.get(line["sku"], (0, 0))
            totals[line["sku"]] = (
                units + line["quantity"],
                revenue + line["quantity"] * line["unit_price"],
            )
    rows = [{"sku": s, "units": u, "revenue": r} for s, (u, r) in totals.items()]
    return sorted(rows, key=lambda row: (-row["revenue"], row["sku"]))


def format_money(cents):
    return f"${cents // 100}.{cents % 100:02}"


def as_text(rows):
    lines = [f"{'SKU':<10}{'UNITS':>6}{'REVENUE':>12}"]
    lines += [f"{r['sku']:<10}{r['units']:>6}{format_money(r['revenue']):>12}" for r in rows]
    return "\n".join(lines)
