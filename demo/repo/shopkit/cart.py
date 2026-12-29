from shopkit.errors import ShopError


class Cart:
    def __init__(self, catalog):
        self._catalog = catalog
        self._lines = {}

    def add(self, sku, quantity=1):
        if not isinstance(sku, str) or not sku.strip():
            raise ShopError("sku must be a non-empty string")
        sku = sku.strip().upper()
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity < 1:
            raise ShopError("quantity must be a positive integer")
        self._catalog.get(sku)
        self._lines[sku] = self._lines.get(sku, 0) + quantity

    def lines(self):
        """Return (product, quantity) pairs in the order they were added."""
        return [(self._catalog.get(sku), quantity) for sku, quantity in self._lines.items()]

    def subtotal(self):
        return sum(product.price * quantity for product, quantity in self.lines())
