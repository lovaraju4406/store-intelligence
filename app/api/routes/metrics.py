"""
metrics.py — GET /metrics endpoint (35 marks — most critical).

Returns complete store intelligence metrics combining:
  - Footfall from detection pipeline
  - Dwell time from person sessions
  - Revenue from POS CSV
  - Live counts from Redis
  - Demographic breakdown (gender, age)
"""

from fastapi import APIRouter, Query
from datetime import date
from app.services.metrics_service import get_metrics, get_live_counts
from app.services.conversion_service import get_conversion_report

router = APIRouter()


@router.get("/metrics")
async def metrics(
    date: str = Query(
        default=None,
        description="Date in YYYY-MM-DD format. Defaults to today.",
        example="2026-04-10",
    )
):
    """
    Full store intelligence metrics for a given date.

    Combines footfall, dwell time, revenue, conversion rate,
    hourly breakdown, and demographic insights.
    """
    target = _parse_date(date)
    return await get_metrics(target)


@router.get("/metrics/live")
async def live_metrics():
    """
    Real-time live snapshot from Redis.
    Faster than /metrics — no DB query.
    Use for dashboard polling every 5-10 seconds.
    """
    return await get_live_counts()


@router.get("/metrics/conversion")
async def conversion(
    date: str = Query(default=None, description="Date YYYY-MM-DD")
):
    """
    Detailed conversion rate report with hourly breakdown
    and comparison against industry average (22%).
    """
    target = _parse_date(date)
    return await get_conversion_report(target)


@router.get("/metrics/demographics")
async def demographics(
    date: str = Query(default=None, description="Date YYYY-MM-DD")
):
    """
    Gender and age breakdown of store visitors.
    Based on demographic predictions from the detection pipeline.
    """
    from app.storage.database import AsyncSessionLocal
    from app.storage.models import Event
    from sqlalchemy import select, and_, func
    from datetime import datetime

    target   = _parse_date(date)
    date_str = target.isoformat()
    start    = datetime.combine(target, datetime.min.time())
    end      = datetime.combine(target, datetime.max.time())

    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(Event).where(
                and_(
                    Event.event_type == "entry",
                    Event.timestamp  >= start,
                    Event.timestamp  <= end,
                    Event.is_staff   == False,
                )
            )
        )
        events = result.scalars().all()

    total = len(events)
    gender_counts = {}
    age_counts    = {}

    for e in events:
        # Gender
        g = e.gender_pred or "Unknown"
        gender_counts[g] = gender_counts.get(g, 0) + 1
        # Age bucket
        a = e.age_bucket or "Unknown"
        age_counts[a] = age_counts.get(a, 0) + 1

    def to_pct(d: dict) -> list:
        return [
            {"label": k, "count": v, "percentage": round(v / total * 100, 1) if total else 0}
            for k, v in sorted(d.items(), key=lambda x: -x[1])
        ]

    return {
        "date":             date_str,
        "total_visitors":   total,
        "gender":           to_pct(gender_counts),
        "age_distribution": to_pct(age_counts),
    }


def _parse_date(date_str: str | None):
    if not date_str:
        return date.today()
    try:
        return date.fromisoformat(date_str)
    except ValueError:
        return date.today()