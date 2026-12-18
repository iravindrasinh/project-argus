from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

from . import cases, ledger, storage

frontend = Path(__file__).resolve().parents[1] / "frontend" / "dist"


@asynccontextmanager
async def lifespan(app):
    storage.init_db()
    with storage.SessionLocal() as session:
        ledger.seed_demo(session)
    yield
    storage.engine.dispose()


app = FastAPI(title="Argus AI", lifespan=lifespan, openapi_url=None)
app.include_router(ledger.router)
app.include_router(cases.router)


@app.get("/api/health")
def health():
    return {"database": storage.engine.dialect.name, "status": "ready"}


@app.get("/")
def home():
    index = frontend / "index.html"
    if index.is_file():
        return FileResponse(index, headers={"Cache-Control": "no-cache"})
    return PlainTextResponse("Run npm ci and npm run build in the frontend folder.", 503)


app.mount("/assets", StaticFiles(directory=frontend / "assets", check_dir=False), name="assets")
