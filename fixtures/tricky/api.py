from fastapi import FastAPI

import shop
from shop import models as m
from shop import registry
from shop.customers import customer_report
from shop.dynamic import Exporter, compute
from shop.lazy import fetch_all, lazy_export, sum_squares
from shop.orders import order_summary
from shop.safe import safe_divide, strict_divide, total
from shop.shadow import welcome, with_import, with_local
from shop.stars import star_price

app = FastAPI()
exporter = Exporter()


@app.get("/price/{name}")
def price(name: str):
    return {"price": shop.price_of(name), "star": star_price(name)}


@app.get("/product/{kind}")
def product(kind: str):
    item = m.make_product(kind, "pen")
    return {"label": item.label()}


@app.get("/link")
def link():
    return {"link": m.Digital("song").link()}


@app.get("/dispatch/{name}")
def run_handler(name: str):
    return {"text": registry.dispatch(name, "Hello")}


@app.get("/export/{kind}")
def export(kind: str):
    return {"out": exporter.run(kind, ["a", "b"])}


@app.get("/lazy")
def lazy():
    return {"out": lazy_export(["a", "b"]), "squares": sum_squares(4)}


@app.get("/fetch")
async def fetch_endpoint():
    return {"value": await fetch_all(3)}


@app.get("/compute")
def run_compute():
    return {"value": compute(5)}


@app.get("/divide")
def divide(value: int = 4):
    return {"safe": safe_divide(value), "total": total([1, 2])}


@app.get("/strict")
def strict(value: int = 4):
    return {"value": strict_divide(value)}


@app.get("/shadow")
def shadow():
    return {"hi": welcome("Ravi"), "local": with_local(2.4), "tax": with_import(100)}


@app.get("/order/{customer_id}")
def order(customer_id: int):
    return order_summary(customer_id)


@app.get("/customer/{customer_id}")
def customer(customer_id: int):
    return customer_report(customer_id)
