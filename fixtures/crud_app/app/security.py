from fastapi import Depends, Header, HTTPException

from app.db import get_db
from app.services.users import find_by_token


def get_current_user(authorization: str = Header(...), db=Depends(get_db)):
    user = find_by_token(db, authorization)
    if user is None:
        raise HTTPException(status_code=401, detail="Unknown token")
    return user
