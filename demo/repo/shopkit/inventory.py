from shopkit.errors import ShopError


class Inventory:
    def __init__(self, stock=None):
        self._stock = dict(stock or {})

    def available(self, sku):
        return self._stock.get(sku, 0)

    def reserve(self, sku, quantity):
        if not isinstance(sku, str) or not sku.strip():
            raise ShopError("sku must be a non-empty string")
        sku = sku.strip().upper()
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity < 1:
            raise ShopError("quantity must be a positive integer")
        if self.available(sku) < quantity:
            raise ShopError(f"not enough stock for {sku}")
        self._stock[sku] -= quantity

    def release(self, sku, quantity):
        if not isinstance(sku, str) or not sku.strip():
            raise ShopError("sku must be a non-empty string")
        sku = sku.strip().upper()
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity < 1:
            raise ShopError("quantity must be a positive integer")
        self._stock[sku] = self.available(sku) + quantity
