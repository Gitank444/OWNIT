from fastapi import APIRouter, Depends

from app.db import get_db
from app.services.stats import average_price, count_items, most_expensive

router = APIRouter()


@router.get("/stats")
def stats(detailed: bool = False, db=Depends(get_db)):
    result = {"items": count_items(db), "average": average_price(db)}
    try:
        result["top"] = most_expensive(db)
    except Exception:
        result["top"] = None
    if detailed:
        result["note"] = describe(result)
    return result


def describe(result):
    return f"{result['items']} items, average {result['average']:.2f}"
