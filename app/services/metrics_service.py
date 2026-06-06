"""
metrics_service.py — computes all store intelligence metrics.

Combines:
  - SQLite event data (historical, accurate)
  - Redis counters (live, fast)
  - Sales CSV data (buyer count, revenue)

Output feeds directly into GET /metrics endpoint.
"""

from datetime import date, datetime
from app.storage.database import AsyncSessionLocal
from app.storage import crud
from app.storage import redis_client as rc
from app.services.sales_loader import get_sales_summary, get_unique_buyer_count
from app.utils.helpers import (
    conversion_rate, peak_hour, hour_label, today_str, safe_divide
)
from app.utils.logger import get_logger
from app.config import get_settings

logger   = get_logger(__name__)
settings = get_settings()


async def get_metrics(target_date: date = None) -> dict:
    """
    Compute full metrics for a given date (defaults to today).

    Returns the complete /metrics API response.
    """
    if target_date is None:
        target_date = date.today()

    date_str = target_date.isoformat()

    async with AsyncSessionLocal() as db:

        # ── Footfall from SQLite (accurate) ──
        total_entries   = await crud.get_total_entries_today(db)
        hourly_counts   = await crud.get_hourly_entry_counts(db, target_date)
        avg_dwell       = await crud.get_avg_dwell_time(db, target_date)
        active_sessions = await crud.get_active_sessions(db)

    # ── Live counters from Redis (real-time) ──
    current_visitors = await rc.get_current_visitors()
    pipeline_status  = await rc.get_pipeline_status()
    last_event_ts    = await rc.get_last_event_ts()

    # Use Redis for current_in_store if available,
    # fall back to active DB sessions count
    if current_visitors == 0 and len(active_sessions) > 0:
        current_visitors = len(active_sessions)

    # ── Sales data ──
    sales = get_sales_summary()
    buyers         = sales.get("unique_buyers", 0)
    total_revenue  = sales.get("total_revenue", 0.0)
    avg_order_val  = sales.get("avg_order_value", 0.0)
    top_categories = sales.get("top_categories", [])
    top_salesperson= sales.get("top_salesperson", "N/A")

    # ── Derived metrics ──
    conv_rate   = conversion_rate(buyers, total_entries)
    peak        = peak_hour(hourly_counts)
    rev_per_vis = round(safe_divide(total_revenue, total_entries), 2)

    # ── Format hourly footfall for response ──
    hourly_formatted = {
        hour_label(h): cnt
        for h, cnt in sorted(hourly_counts.items())
    }

    # ── Staff adjustment ──
    # Subtract staff from total to get customer-only count
    customer_entries = max(0, total_entries - settings.staff_count)

    metrics = {
        "store_id":             settings.store_id,
        "store_name":           settings.store_name,
        "date":                 date_str,
        "generated_at":         datetime.utcnow().isoformat() + "Z",

        # Footfall
        "total_footfall":       total_entries,
        "customer_footfall":    customer_entries,
        "current_in_store":     current_visitors,
        "staff_count":          settings.staff_count,

        # Time
        "avg_dwell_time_minutes": round(avg_dwell, 2),
        "peak_hour":            peak,
        "hourly_footfall":      hourly_formatted,

        # Revenue
        "total_revenue":        total_revenue,
        "avg_order_value":      avg_order_val,
        "revenue_per_visitor":  rev_per_vis,

        # Conversion
        "unique_buyers":        buyers,
        "conversion_rate":      conv_rate,

        # Product
        "top_categories":       top_categories,
        "top_salesperson":      top_salesperson,

        # System
        "pipeline_status":      pipeline_status,
        "last_event_at":        last_event_ts,
        "data_source":          "simulation" if settings.simulation_mode else "video",
    }

    logger.info("Metrics computed", extra={"date": date_str, "footfall": total_entries})
    return metrics


async def get_live_counts() -> dict:
    """
    Fast live snapshot — reads from Redis only (no DB).
    Used for real-time dashboard polling.
    """
    return {
        "current_in_store": await rc.get_current_visitors(),
        "today_entries":    await rc.get_today_entries(),
        "today_exits":      await rc.get_today_exits(),
        "last_event_at":    await rc.get_last_event_ts(),
        "pipeline_status":  await rc.get_pipeline_status(),
        "timestamp":        datetime.utcnow().isoformat() + "Z",
    }