"""FastAPI application entry point."""
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .config import DEFAULT_SECRET, settings
from .database import Base, engine
from .routers import auth, rooms, ws

log = logging.getLogger("chat")
STATIC_DIR = Path(__file__).parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    if settings.secret_key == DEFAULT_SECRET:
        log.warning("SECRET_KEY is the default value. Set your own in .env before real use.")
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(title="Realtime Chat", version="1.0.0", lifespan=lifespan)
app.include_router(auth.router)
app.include_router(rooms.router)
app.include_router(ws.router)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/api/health", tags=["meta"])
def health():
    return {"status": "ok"}


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(STATIC_DIR / "index.html")
