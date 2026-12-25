from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.db import init_db
from app.routers import items, stats
from app.routers.users import router as users_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title="Notes shop", lifespan=lifespan)
app.include_router(items.router, prefix="/api")
app.include_router(users_router, prefix="/api")
app.include_router(stats.router)


@app.get("/health")
def health():
    return {"ok": True}
