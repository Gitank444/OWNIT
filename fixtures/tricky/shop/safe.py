try:
    from shop.fast_math import quick_sum
except ImportError:
    def quick_sum(values):
        return sum(values)


def risky(value):
    return 100 / value


def safe_divide(value):
    try:
        return risky(value)
    except Exception:
        return None


def strict_divide(value):
    try:
        return risky(value)
    finally:
        value = 0


def total(values):
    return quick_sum(values)
