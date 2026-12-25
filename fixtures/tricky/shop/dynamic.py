class Exporter:
    def export_csv(self, rows):
        return ",".join(rows)

    def export_text(self, rows):
        return " ".join(rows)

    def run(self, kind, rows):
        method = getattr(self, f"export_{kind}")
        return method(rows)


def call_later(func, value):
    return func(value)


def double(value):
    return value * 2


def triple(value):
    return value * 3


def compute(value):
    return call_later(double, value) + triple(value)
