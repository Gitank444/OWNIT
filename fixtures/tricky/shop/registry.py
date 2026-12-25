HANDLERS = {}


def register(name):
    def wrap(func):
        HANDLERS[name] = func
        return func

    return wrap


@register("upper")
def to_upper(text):
    return text.upper()


@register("lower")
def to_lower(text):
    return text.lower()


def dispatch(name, text):
    return HANDLERS[name](text)
