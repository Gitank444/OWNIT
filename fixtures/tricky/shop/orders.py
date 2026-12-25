"""orders and customers import each other: a circular import that works."""

import shop.customers


def order_total(names):
    total = 0
    for name in names:
        total += shop.price_of(name)
    return total


def order_summary(customer_id):
    return {"customer": shop.customers.customer_name(customer_id), "total": order_total(["pen", "bag"])}
