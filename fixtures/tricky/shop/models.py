from shop.pricing import base_price


class Product:
    def __init__(self, name):
        self.name = name

    def price(self):
        return base_price(self.name)

    def label(self):
        return f"{self.name}: {self.price()}"


class Discounted(Product):
    def price(self):
        return super().price() * half()


class Digital(Product):
    def link(self):
        return f"/files/{self.name}"


def half():
    return 0.5


def make_product(kind, name):
    if kind == "sale":
        return Discounted(name)
    return Digital(name)
