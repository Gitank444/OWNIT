def lazy_export(rows):
    from shop.dynamic import Exporter

    exporter = Exporter()
    return exporter.export_csv(rows)


def numbers(limit):
    for n in range(limit):
        yield square(n)


def square(n):
    return n * n


def sum_squares(limit):
    return sum(numbers(limit))


async def fetch(value):
    return square(value)


async def fetch_all(value):
    first = await fetch(value)
    return first
