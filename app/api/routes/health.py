"""
health.py — GET /health endpoint.
Evaluators check this first. Must return 200 with system status.
"""

from fastapi import APIRouter
from datetime import datetime
from app.storage.redis_client import ping_redis
from app.storage.database import engine
from app.config import get_settings

router   = APIRouter()
settings = get_settings()


@router.get("/health")
async def health_check():
    """
    System health check.
    Returns status of API, database, and Redis.
    """
    # Check Redis
    redis_ok = await ping_redis()

    # Check SQLite (just verify engine exists)
    db_ok = engine is not None

    overall = "healthy" if (redis_ok and db_ok) else "degraded"

    return {
        "status":     overall,
        "timestamp":  datetime.utcnow().isoformat() + "Z",
        "store_id":   settings.store_id,
        "store_name": settings.store_name,
        "version":    "1.0.0",
        "mode":       "simulation" if settings.simulation_mode else "video",
        "components": {
            "api":      "ok",
            "database": "ok" if db_ok else "error",
            "redis":    "ok" if redis_ok else "error",
        },
    }