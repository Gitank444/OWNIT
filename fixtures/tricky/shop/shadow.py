from shop.pricing import add_tax


def greet(name):
    return f"hello {name}"


def greet(name):  # noqa: F811 - redefined on purpose
    return f"hi {name}"


def with_local(amount):
    add_tax = round
    return add_tax(amount)


def with_import(amount):
    return add_tax(amount)


def welcome(name):
    return greet(name)
