import shop.orders


def customer_name(customer_id):
    return f"customer-{customer_id}"


def customer_report(customer_id):
    return {"name": customer_name(customer_id), "total": shop.orders.order_total(["pen"])}
