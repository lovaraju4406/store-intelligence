"""
redis_client.py — Redis client with full graceful fallback.
If Redis is unavailable, all operations return safe defaults silently.
The app continues working — just without live counters.
"""

import redis.asyncio as aioredis
from datetime import datetime
from app.config import get_settings

settings = get_settings()
_redis   = None


async def get_redis():
    global _redis
    if _redis is None:
        _redis = aioredis.Redis(
            host=settings.redis_host,
            port=settings.redis_port,
            db=settings.redis_db,
            decode_responses=True,
            socket_connect_timeout=2,
            socket_timeout=2,
        )
    return _redis


async def close_redis():
    global _redis
    if _redis:
        try:
            await _redis.aclose()
        except Exception:
            pass
        _redis = None


def _key(name: str) -> str:
    return f"store:{settings.store_id}:{name}"


async def ping_redis() -> bool:
    try:
        r = await get_redis()
        return await r.ping()
    except Exception:
        return False


# ── All Redis ops wrapped in try/except — return safe defaults on failure ──

async def increment_visitors() -> int:
    try:
        r   = await get_redis()
        val = await r.incr(_key("current_visitors"))
        if int(val) < 0:
            await r.set(_key("current_visitors"), 0)
            return 0
        return int(val)
    except Exception:
        return 0


async def decrement_visitors() -> int:
    try:
        r   = await get_redis()
        val = await r.decr(_key("current_visitors"))
        if int(val) < 0:
            await r.set(_key("current_visitors"), 0)
            return 0
        return int(val)
    except Exception:
        return 0


async def get_current_visitors() -> int:
    try:
        r   = await get_redis()
        val = await r.get(_key("current_visitors"))
        return int(val) if val else 0
    except Exception:
        return 0


async def increment_today_entries() -> int:
    try:
        r = await get_redis()
        return int(await r.incr(_key("today_entries")))
    except Exception:
        return 0


async def increment_today_exits() -> int:
    try:
        r = await get_redis()
        return int(await r.incr(_key("today_exits")))
    except Exception:
        return 0


async def get_today_entries() -> int:
    try:
        r   = await get_redis()
        val = await r.get(_key("today_entries"))
        return int(val) if val else 0
    except Exception:
        return 0


async def get_today_exits() -> int:
    try:
        r   = await get_redis()
        val = await r.get(_key("today_exits"))
        return int(val) if val else 0
    except Exception:
        return 0


async def increment_hourly(hour: int) -> int:
    try:
        r = await get_redis()
        return int(await r.incr(_key(f"hourly:{hour}")))
    except Exception:
        return 0


async def get_hourly_counts() -> dict:
    try:
        r      = await get_redis()
        counts = {}
        for h in range(24):
            val = await r.get(_key(f"hourly:{h}"))
            if val and int(val) > 0:
                counts[f"{h:02d}:00"] = int(val)
        return counts
    except Exception:
        return {}


async def set_last_event_ts(ts: datetime) -> None:
    try:
        r = await get_redis()
        await r.set(_key("last_event_ts"), ts.isoformat())
    except Exception:
        pass


async def get_last_event_ts():
    try:
        r = await get_redis()
        return await r.get(_key("last_event_ts"))
    except Exception:
        return None


async def set_pipeline_status(status: str) -> None:
    try:
        r = await get_redis()
        await r.set(_key("pipeline_status"), status)
    except Exception:
        pass


async def get_pipeline_status() -> str:
    try:
        r   = await get_redis()
        val = await r.get(_key("pipeline_status"))
        return val or "stopped"
    except Exception:
        return "redis_unavailable"


async def reset_daily_counters() -> None:
    try:
        r    = await get_redis()
        keys = (
            [_key("current_visitors"), _key("today_entries"), _key("today_exits")]
            + [_key(f"hourly:{h}") for h in range(24)]
        )
        for k in keys:
            await r.delete(k)
    except Exception:
        pass