__all__ = ["final_price", "add_tax"]

TAX = 0.18


def base_price(name):
    return {"pen": 10.0, "bag": 500.0}.get(name, 1.0)


def add_tax(amount):
    return amount * (1 + TAX)


def final_price(name):
    return add_tax(base_price(name))
