import argparse
import json

from shopkit.reports import as_text, sales_by_product


def main(argv=None):
    parser = argparse.ArgumentParser(prog="shopkit")
    commands = parser.add_subparsers(dest="command", required=True)
    report = commands.add_parser("report", help="sales per product")
    report.add_argument("orders", help="path to a JSON file of orders")
    args = parser.parse_args(argv)

    with open(args.orders, encoding="utf-8") as file:
        orders = json.load(file)
    print(as_text(sales_by_product(orders)))


if __name__ == "__main__":
    main()
