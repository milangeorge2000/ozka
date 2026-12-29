from dataclasses import dataclass

from shopkit.errors import ShopError


@dataclass(frozen=True)
class Product:
    sku: str
    name: str
    price: int  # cents


class Catalog:
    def __init__(self, products=()):
        self._products = {p.sku: p for p in products}

    def get(self, sku):
        if not isinstance(sku, str) or not sku.strip():
            raise ShopError("sku must be a non-empty string")
        sku = sku.strip().upper()
        if sku not in self._products:
            raise ShopError(f"unknown sku: {sku}")
        return self._products[sku]
