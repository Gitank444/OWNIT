from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.rag.store import build_index
from app.routers import ask, documents


@asynccontextmanager
async def lifespan(app: FastAPI):
    build_index()
    yield


app = FastAPI(title="Campus Q&A", lifespan=lifespan)
app.include_router(ask.router)
app.include_router(documents.router)


@app.get("/health")
def health():
    return {"status": "ok"}
