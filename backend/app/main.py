import asyncio
import logging
from datetime import datetime
from typing import Optional

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.history import _db_executor, cleanup_old_readings, init_db
from app.routers import alerts, auth, device, history, mqtt_router, rules, telemetry
from app.routers.telemetry import broadcast_telemetry
from app.services.mqtt_service import mqtt_service

logger = logging.getLogger("aquacare.main")

app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    description="AquaCare — Smart Aquaculture Telemetry & Rule Engine for Freshwater Prawn Ponds"
)

_retention_task: Optional[asyncio.Task] = None


async def _retention_cleanup_loop():
    """
    Runs once every 24 hours to delete readings older than 90 days.
    Alert events are never deleted.
    """
    while True:
        try:
            loop = asyncio.get_running_loop()
            await loop.run_in_executor(_db_executor, cleanup_old_readings, 90)
        except asyncio.CancelledError:
            break
        except Exception as exc:
            logger.error(f"Retention cleanup loop error: {exc}")
        await asyncio.sleep(86400)


# Enable CORS for Vite frontend development and production
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register API Routers
app.include_router(auth.router)
app.include_router(telemetry.router)
app.include_router(rules.router)
app.include_router(alerts.router)
app.include_router(device.router)
app.include_router(mqtt_router.router)
app.include_router(history.router)


@app.on_event("startup")
async def startup_event():
    global _retention_task

    # Initialize PostgreSQL / SQLite history tables
    init_db()

    # Start daily 90-day readings retention background task
    if _retention_task is None or _retention_task.done():
        _retention_task = asyncio.create_task(_retention_cleanup_loop())

    # Connect MQTT background client to HiveMQ broker
    try:
        loop = asyncio.get_running_loop()
        mqtt_service.set_broadcast_fn(broadcast_telemetry)
        mqtt_service.start(loop=loop)
    except Exception as e:
        print(f"Startup MQTT notice: {e}")


@app.on_event("shutdown")
async def shutdown_event():
    global _retention_task
    if _retention_task is not None and not _retention_task.done():
        _retention_task.cancel()
        try:
            await _retention_task
        except asyncio.CancelledError:
            pass
    mqtt_service.stop()


@app.get("/")
def root():
    return {
        "service": settings.PROJECT_NAME,
        "version": settings.VERSION,
        "status": "healthy",
        "docs_url": "/docs",
        "system_time": datetime.utcnow().isoformat()
    }


@app.get("/api/health")
def health():
    return {
        "status": "up",
        "timestamp": datetime.utcnow().isoformat()
    }
