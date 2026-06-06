"""
funnel.py — GET /funnel endpoint (35 marks — equally critical).

Returns customer journey funnel:
  Entered → Browsed → Engaged → Billing Queue → Purchased

Billing stage now uses real queue_events data from CCTV.
"""

from fastapi import APIRouter, Query
from datetime import date, datetime
from app.services.funnel_service import get_funnel
from app.storage.database import AsyncSessionLocal
from app.storage.models import QueueEvent
from sqlalchemy import select, and_, func

router = APIRouter()


@router.get("/funnel")
async def funnel(
    date: str = Query(
        default=None,
        description="Date YYYY-MM-DD. Defaults to today.",
        example="2026-04-10",
    )
):
    """
    Customer journey funnel with drop-off analysis.

    Stages:
      1. Entered Store  — walked through entrance
      2. Browsed        — dwell >= 2 minutes
      3. Engaged        — dwell >= 5 minutes
      4. Reached Billing— joined billing queue (from queue events)
      5. Purchased      — completed transaction (from POS data)
    """
    target = _parse_date(date)
    return await get_funnel(target)


@router.get("/funnel/queue")
async def queue_analytics(
    date: str = Query(default=None, description="Date YYYY-MM-DD")
):
    """
    Billing queue analytics from CCTV billing camera.
    Shows wait times, abandonment rate, peak queue times.
    """
    target   = _parse_date(date)
    start    = datetime.combine(target, datetime.min.time())
    end      = datetime.combine(target, datetime.max.time())

    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(QueueEvent).where(
                and_(
                    QueueEvent.queue_join_ts >= start,
                    QueueEvent.queue_join_ts <= end,
                )
            )
        )
        queue_events = result.scalars().all()

    total        = len(queue_events)
    completed    = [q for q in queue_events if not q.abandoned]
    abandoned    = [q for q in queue_events if q.abandoned]

    avg_wait = 0.0
    if completed:
        avg_wait = round(sum(q.wait_seconds for q in completed) / len(completed), 1)

    max_wait = max((q.wait_seconds for q in queue_events), default=0)

    abandon_rate = round(len(abandoned) / total * 100, 1) if total else 0.0

    return {
        "date":              target.isoformat(),
        "total_queue_events":total,
        "completed":         len(completed),
        "abandoned":         len(abandoned),
        "abandonment_rate":  abandon_rate,
        "avg_wait_seconds":  avg_wait,
        "max_wait_seconds":  max_wait,
        "insight": (
            "High queue abandonment detected — consider opening another billing counter."
            if abandon_rate > 20 else
            "Queue performance is within acceptable range."
        ),
    }


def _parse_date(date_str: str | None):
    if not date_str:
        return date.today()
    try:
        return date.fromisoformat(date_str)
    except ValueError:
        return date.today()