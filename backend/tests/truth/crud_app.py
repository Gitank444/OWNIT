"""Expected facts for fixtures/crud_app, written by reading the code (not by copying analyser output)."""

_I, _U, _S = "app/services/items.py::", "app/services/users.py::", "app/services/stats.py::"
_RI, _RU, _RS = "app/routers/items.py::", "app/routers/users.py::", "app/routers/stats.py::"

ENDPOINTS = {
    "GET /health": "app/main.py::health",
    "GET /api/items": _RI + "read_items",
    "POST /api/items": _RI + "add_item",
    "GET /api/items/{item_id}": _RI + "read_item",
    "DELETE /api/items/{item_id}": _RI + "delete_item",
    "POST /api/users": _RU + "register",
    "GET /stats": _RS + "stats",
}
ALL = set(ENDPOINTS)

CERTAIN_CALLS = {
    "app/main.py::lifespan": {"app/db.py::init_db"},
    "app/db.py::init_db": {"app/db.py::connect", "app/db.py::seed"},
    "app/db.py::get_db": {"app/db.py::connect"},
    "app/security.py::get_current_user": {_U + "find_by_token"},
    _U + "create_user": {_U + "make_token"},
    _I + "row_to_item": {"app/schemas.py::ItemOut"},
    _I + "list_items": {_I + "row_to_item"},
    _I + "get_item": {_I + "row_to_item"},
    _I + "create_item": {_I + "get_item"},
    _S + "average_price": {_S + "count_items"},
    _RI + "read_items": {_I + "list_items"},
    _RI + "add_item": {_I + "create_item"},
    _RI + "read_item": {_I + "get_item"},
    _RI + "delete_item": {_I + "get_item", _I + "remove_item"},
    _RU + "register": {_U + "create_user"},
    _RS + "stats": {_S + "count_items", _S + "average_price", _S + "most_expensive", _RS + "describe"},
}
POSSIBLE_CALLS: dict[str, set[str]] = {}

DEPENDS = {
    ("app/security.py::get_current_user", "app/db.py::get_db"),
    (_RI + "read_items", "app/security.py::get_current_user"),
    (_RI + "read_items", "app/db.py::get_db"),
    (_RI + "add_item", "app/security.py::get_current_user"),
    (_RI + "add_item", "app/db.py::get_db"),
    (_RI + "read_item", "app/db.py::get_db"),
    (_RI + "delete_item", "app/db.py::get_db"),
    ("DELETE /api/items/{item_id}", "app/security.py::get_current_user"),
    (_RU + "register", "app/db.py::get_db"),
    (_RS + "stats", "app/db.py::get_db"),
}

INHERITS = {("app/schemas.py::ItemOut", "app/schemas.py::ItemIn")}

FILE_IMPORTS = {
    "app/main.py": {
        "app/__init__.py", "app/db.py", "app/routers/__init__.py", "app/routers/items.py",
        "app/routers/stats.py", "app/routers/users.py",
    },
    "app/security.py": {"app/__init__.py", "app/db.py", "app/services/__init__.py", "app/services/users.py"},
    "app/services/items.py": {"app/__init__.py", "app/schemas.py"},
    "app/db.py": set(),
}

FLOWS = {
    "GET /api/items": [
        "app/db.py::get_db", "app/db.py::connect", "app/security.py::get_current_user", _U + "find_by_token",
        _RI + "read_items", _I + "list_items", _I + "row_to_item",
    ],
    "DELETE /api/items/{item_id}": [
        "app/db.py::get_db", "app/db.py::connect", "app/security.py::get_current_user", _U + "find_by_token",
        _RI + "delete_item", _I + "get_item", _I + "row_to_item", _I + "remove_item",
    ],
}

# (scenario, target): (endpoints will, endpoints may, files will, files may)
_ITEM_ALL = {"GET /api/items", "POST /api/items", "GET /api/items/{item_id}", "DELETE /api/items/{item_id}"}
_AUTHED = {"GET /api/items", "POST /api/items", "DELETE /api/items/{item_id}"}
_BY_ID = {"POST /api/items", "GET /api/items/{item_id}", "DELETE /api/items/{item_id}"}
_N: set[str] = set()
IMPACT = {
    # The lifespan function runs init_db -> connect, so the app cannot start.
    ("crash", "app/db.py::connect"): (ALL, _N, _N, _N),
    ("crash", _S + "most_expensive"): (_N, {"GET /stats"}, _N, _N),  # inside try/except
    ("crash", _RS + "describe"): (_N, {"GET /stats"}, _N, _N),  # only if detailed
    ("crash", _U + "find_by_token"): (_AUTHED, _N, _N, _N),
    # Behind "for row in rows" or after an early "return None".
    ("crash", _I + "row_to_item"): (_N, _ITEM_ALL, _N, _N),
    ("crash", _I + "get_item"): (_BY_ID, _N, _N, _N),
    ("delete", _U + "find_by_token"): (
        ALL, _N, {"app/security.py", "app/routers/items.py", "app/main.py"}, _N,
    ),
    ("delete", "app/db.py::get_db"): (
        ALL, _N,
        {"app/security.py", "app/routers/items.py", "app/routers/users.py", "app/routers/stats.py", "app/main.py"},
        _N,
    ),
    ("delete", _I + "list_items"): ({"GET /api/items"}, _N, _N, _N),  # used as service.list_items
    ("delete", _I + "row_to_item"): (_N, _ITEM_ALL, _N, _N),
    ("delete", _I + "remove_item"): ({"DELETE /api/items/{item_id}"}, _N, _N, _N),
    ("delete", _I + "create_item"): ({"POST /api/items"}, _N, {"tests/test_items.py"}, _N),
    ("delete", "app/schemas.py::ItemIn"): (
        ALL, _N,
        {"app/schemas.py", "app/services/items.py", "app/routers/items.py", "app/routers/users.py",
         "app/main.py", "tests/test_items.py"},
        _N,
    ),
    ("delete", "app/schemas.py::UserIn"): (ALL, _N, {"app/routers/users.py", "app/main.py"}, _N),
    ("signature", "app/db.py::connect"): (ALL, _N, _N, _N),
    ("signature", _S + "average_price"): ({"GET /stats"}, _N, _N, _N),
    ("signature", _RS + "describe"): (_N, {"GET /stats"}, _N, _N),
    ("signature", _I + "get_item"): (_BY_ID, _N, _N, _N),
    ("signature", _RI + "read_item"): ({"GET /api/items/{item_id}"}, _N, _N, _N),
}
