from fastapi import APIRouter, Depends, HTTPException

from app.db import get_db
from app.schemas import ItemIn
from app.security import get_current_user
from app.services import items as service

router = APIRouter(prefix="/items", tags=["items"])


@router.get("")
def read_items(user=Depends(get_current_user), db=Depends(get_db)):
    return service.list_items(db, user["id"])


@router.post("", status_code=201)
def add_item(data: ItemIn, user=Depends(get_current_user), db=Depends(get_db)):
    return service.create_item(db, user["id"], data)


@router.get("/{item_id}")
def read_item(item_id: int, db=Depends(get_db)):
    item = service.get_item(db, item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="No such item")
    return item


@router.delete("/{item_id}", status_code=204, dependencies=[Depends(get_current_user)])
def delete_item(item_id: int, db=Depends(get_db)):
    if service.get_item(db, item_id) is None:
        raise HTTPException(status_code=404, detail="No such item")
    service.remove_item(db, item_id)
