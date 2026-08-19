from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.app_ui.routes import router as app_ui_router
from app.db.client import close_pool, get_pool
from app.webhooks.receiver import router as webhooks_router
from app.webhooks.telegram import router as telegram_webhook_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    await get_pool()
    yield
    await close_pool()


app = FastAPI(title="Notico", lifespan=lifespan)
app.include_router(webhooks_router)
app.include_router(telegram_webhook_router)
app.include_router(app_ui_router)


@app.get("/health")
async def health():
    return {"status": "ok"}
