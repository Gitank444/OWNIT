from fastapi import APIRouter, Depends

from ..db import get_db
from ..schemas import UserIn
from ..services.users import create_user

router = APIRouter(prefix="/users")


@router.post("", status_code=201)
def register(data: UserIn, db=Depends(get_db)):
    return create_user(db, data.name)
