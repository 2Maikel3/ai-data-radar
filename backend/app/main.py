from fastapi import FastAPI

from backend.app.api.routes.health import router as health_router
from backend.app.api.routes.radar import router as radar_router
from backend.app.core.config import settings

app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    debug=settings.app_debug,
)

app.include_router(health_router)
app.include_router(radar_router)
