"""Expected facts for fixtures/tricky, written by reading the code (not by copying analyser output)."""

_N: set[str] = set()
_P, _R, _M = "shop/pricing.py::", "shop/registry.py::", "shop/models.py::"
_D, _S, _L, _H = "shop/dynamic.py::", "shop/safe.py::", "shop/lazy.py::", "shop/shadow.py::"

ENDPOINTS = {
    "GET /price/{name}": "api.py::price",
    "GET /product/{kind}": "api.py::product",
    "GET /link": "api.py::link",
    "GET /dispatch/{name}": "api.py::run_handler",
    "GET /export/{kind}": "api.py::export",
    "GET /lazy": "api.py::lazy",
    "GET /fetch": "api.py::fetch_endpoint",
    "GET /compute": "api.py::run_compute",
    "GET /divide": "api.py::divide",
    "GET /strict": "api.py::strict",
    "GET /shadow": "api.py::shadow",
    "GET /order/{customer_id}": "api.py::order",
    "GET /customer/{customer_id}": "api.py::customer",
}
ALL = set(ENDPOINTS)

CERTAIN_CALLS = {
    _P + "final_price": {_P + "add_tax", _P + "base_price"},
    "shop/registry.py": {_R + "register", _R + "register.wrap"},
    _M + "Product.price": {_P + "base_price"},
    _M + "Discounted.price": {_M + "Product.price", _M + "half"},
    _M + "make_product": {_M + "Discounted", _M + "Digital", _M + "Product.__init__"},
    "shop/orders.py::order_total": {_P + "final_price"},
    "shop/orders.py::order_summary": {"shop/customers.py::customer_name", "shop/orders.py::order_total"},
    "shop/customers.py::customer_report": {"shop/customers.py::customer_name", "shop/orders.py::order_total"},
    _D + "compute": {_D + "call_later", _D + "triple"},
    _S + "safe_divide": {_S + "risky"},
    _S + "strict_divide": {_S + "risky"},
    _H + "with_import": {_P + "add_tax"},
    "shop/stars.py::star_price": {_P + "final_price"},
    _L + "lazy_export": {_D + "Exporter", _D + "Exporter.export_csv"},
    _L + "numbers": {_L + "square"},
    _L + "sum_squares": {_L + "numbers"},
    _L + "fetch": {_L + "square"},
    _L + "fetch_all": {_L + "fetch"},
    "api.py": {_D + "Exporter"},
    "api.py::price": {_P + "final_price", "shop/stars.py::star_price"},
    "api.py::product": {_M + "make_product"},
    "api.py::link": {_M + "Digital", _M + "Product.__init__", _M + "Digital.link"},
    "api.py::run_handler": {_R + "dispatch"},
    "api.py::export": {_D + "Exporter.run"},
    "api.py::lazy": {_L + "lazy_export", _L + "sum_squares"},
    "api.py::fetch_endpoint": {_L + "fetch_all"},
    "api.py::run_compute": {_D + "compute"},
    "api.py::divide": {_S + "safe_divide", _S + "total"},
    "api.py::strict": {_S + "strict_divide"},
    "api.py::shadow": {_H + "welcome", _H + "with_local", _H + "with_import"},
    "api.py::order": {"shop/orders.py::order_summary"},
    "api.py::customer": {"shop/customers.py::customer_report"},
    "report.py::main": {"shop/orders.py::order_total"},
    "main:report.py": {"report.py::main"},
}
POSSIBLE_CALLS = {
    _R + "dispatch": {_R + "to_upper", _R + "to_lower"},
    _M + "Product.label": {_M + "Product.price", _M + "Discounted.price"},
    "api.py::product": {_M + "Product.label"},
    _D + "Exporter.run": {_D + "Exporter.export_csv", _D + "Exporter.export_text"},
    _D + "call_later": {_D + "double"},
    _S + "total": {_S + "quick_sum"},
    _H + "welcome": {_H + "greet", _H + "greet#2"},
}
DEPENDS: set[tuple[str, str]] = set()
INHERITS = {(_M + "Discounted", _M + "Product"), (_M + "Digital", _M + "Product")}

FILE_IMPORTS = {
    "shop/__init__.py": {"shop/registry.py", "shop/pricing.py"},
    "shop/orders.py": {"shop/__init__.py", "shop/customers.py"},
    "shop/customers.py": {"shop/__init__.py", "shop/orders.py"},
    "shop/stars.py": {"shop/__init__.py", "shop/pricing.py"},
}

FLOWS = {
    "GET /compute": ["api.py::run_compute", _D + "compute", _D + "call_later", _D + "double", _D + "triple"],
    "GET /strict": ["api.py::strict", _S + "strict_divide", _S + "risky"],
}

_LOOPED = {"GET /order/{customer_id}", "GET /customer/{customer_id}"}
_PACKAGE = {
    "shop/__init__.py", "shop/customers.py", "shop/dynamic.py", "shop/lazy.py", "shop/models.py",
    "shop/orders.py", "shop/pricing.py", "shop/registry.py", "shop/safe.py", "shop/shadow.py",
    "shop/stars.py", "api.py", "report.py",
}
IMPACT = {
    ("crash", _S + "risky"): ({"GET /strict"}, {"GET /divide"}, _N, _N),
    ("crash", _D + "double"): (_N, {"GET /compute"}, _N, _N),
    ("crash", _D + "triple"): ({"GET /compute"}, _N, _N, _N),
    ("crash", _R + "to_upper"): (_N, {"GET /dispatch/{name}"}, _N, _N),
    ("crash", _D + "Exporter.export_csv"): ({"GET /lazy"}, {"GET /export/{kind}"}, _N, _N),
    # order_total prices items inside a for loop, so an empty order would still work.
    ("crash", _P + "base_price"): ({"GET /price/{name}"}, _LOOPED | {"GET /product/{kind}"}, _N, _N),
    ("crash", _H + "greet#2"): (_N, {"GET /shadow"}, _N, _N),
    ("crash", _L + "square"): ({"GET /fetch"}, {"GET /lazy"}, _N, _N),
    ("crash", _L + "numbers"): ({"GET /lazy"}, _N, _N, _N),
    ("crash", _M + "half"): (_N, {"GET /product/{kind}"}, _N, _N),
    ("crash", "shop/customers.py::customer_name"): (_LOOPED, _N, _N, _N),
    # shop/__init__.py re-exports final_price, and importing anything in shop runs shop/__init__.py.
    ("delete", _P + "final_price"): (ALL, _N, _PACKAGE, _N),
    ("delete", _P + "add_tax"): (ALL, _N, {"shop/stars.py", "shop/shadow.py", "api.py"}, _N),
    ("delete", _P + "base_price"): (ALL, _N, {"shop/models.py", "api.py"}, _N),
    ("delete", _D + "Exporter"): (ALL, _N, {"api.py"}, _N),
    ("delete", _R + "register"): (ALL, _N, _PACKAGE, _N),
    ("delete", _S + "quick_sum"): (_N, {"GET /divide"}, _N, _N),
    ("delete", "shop/customers.py::customer_name"): (_LOOPED, _N, _N, _N),
    ("delete", "shop/orders.py::order_total"): (_LOOPED, _N, {"report.py"}, _N),
    ("delete", _D + "Exporter.export_text"): (_N, {"GET /export/{kind}"}, _N, _N),
    ("delete", _L + "square"): ({"GET /fetch"}, {"GET /lazy"}, _N, _N),
    ("signature", _H + "with_import"): ({"GET /shadow"}, _N, _N, _N),
    ("signature", _R + "to_upper"): (_N, {"GET /dispatch/{name}"}, _N, _N),
    # /product always builds a product, but through branches, so the engine may only say "may".
    ("signature", _M + "Product.__init__"): ({"GET /link"}, {"GET /product/{kind}"}, _N, _N),
}
