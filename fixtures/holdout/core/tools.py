import functools
from contextlib import contextmanager

calls = []


def logged(func):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        note(func.__name__)
        return func(*args, **kwargs)

    return wrapper


def quiet(default):
    def outer(func):
        @functools.wraps(func)
        def inner(*args, **kwargs):
            try:
                return func(*args, **kwargs)
            except Exception:
                return default

        return inner

    return outer


def note(name):
    calls.append(name)


@contextmanager
def timer(label):
    note(label)
    yield label
    note(label + " done")


@contextmanager
def forgiving():
    try:
        yield
    except ZeroDivisionError:
        note("ignored")


@functools.lru_cache
def weight(level):
    return {"easy": 1, "hard": 3}[level]
