from dataclasses import dataclass, field
from itertools import count

from shopkit.discounts import apply_discount
from shopkit.errors import ShopError


@dataclass
class Order:
    id: int
    lines: list
    total: int
    status: str = "placed"
    history: list = field(default_factory=lambda: ["placed"])


class OrderService:
    def __init__(self, inventory):
        self._inventory = inventory
        self._orders = {}
        self._ids = count(1)

    def place(self, cart, code=None):
        lines = cart.lines()
        if not lines:
            raise ShopError("cart is empty")
        for product, quantity in lines:
            self._inventory.reserve(product.sku, quantity)
        total = cart.subtotal()
        if code:
            total = apply_discount(total, code)
        order = Order(next(self._ids), lines, total)
        self._orders[order.id] = order
        return order

    def get(self, order_id):
        if order_id not in self._orders:
            raise ShopError(f"unknown order: {order_id}")
        return self._orders[order_id]

    def pay(self, order_id):
        order = self.get(order_id)
        if order.status != "placed":
            raise ShopError(f"cannot pay an order that is {order.status}")
        self._move(order, "paid")

    def cancel(self, order_id):
        order = self.get(order_id)
        for product, quantity in order.lines:
            self._inventory.release(product.sku, quantity)
        self._move(order, "cancelled")

    @staticmethod
    def _move(order, status):
        order.status = status
        order.history.append(status)
