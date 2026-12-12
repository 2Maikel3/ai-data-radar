from contextlib import asynccontextmanager

from fastapi import FastAPI

from backend.app.api.routes.health import router as health_router
from backend.app.api.routes.radar import router as radar_router
from backend.app.api.routes.radar import shared_ollama
from backend.app.core.config import settings


@asynccontextmanager
async def lifespan(_: FastAPI):
    yield
    shared_ollama.shutdown()  # stop Ollama if this app started it


app = FastAPI(
    lifespan=lifespan,
    title=settings.app_name,
    version="0.1.0",
    debug=settings.app_debug,
)

app.include_router(health_router)
app.include_router(radar_router)
