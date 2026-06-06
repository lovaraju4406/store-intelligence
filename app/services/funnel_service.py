"""
funnel_service.py — builds the customer journey funnel.

Funnel stages (in order):
  1. Entered Store    — walked through entrance (from events table)
  2. Browsed (2+ min) — stayed long enough to look around
  3. Engaged (5+ min) — spent significant time, likely considered buying
  4. Reached Billing  — estimated from engaged count (heuristic)
  5. Purchased        — matched from sales CSV

Each stage count is <= the previous stage count.
No double counting — each person appears in exactly one highest stage.
"""

from datetime import date, datetime
from app.storage.database import AsyncSessionLocal
from app.storage import crud
from app.services.sales_loader import get_unique_buyer_count
from app.utils.helpers import safe_divide, drop_off_rate
from app.utils.logger import get_logger
from app.config import get_settings

logger   = get_logger(__name__)
settings = get_settings()


async def get_funnel(target_date: date = None) -> dict:
    """
    Build the complete conversion funnel for a given date.

    Returns the complete /funnel API response.
    """
    if target_date is None:
        target_date = date.today()

    date_str = target_date.isoformat()

    # ── Get stage counts from DB ──
    async with AsyncSessionLocal() as db:
        counts = await crud.get_funnel_counts(db, target_date)

    entered   = counts.get("entered", 0)
    browsing  = counts.get("browsing", 0)
    engaged   = counts.get("engaged", 0)
    purchased = get_unique_buyer_count()   # from sales CSV

    # ── Billing estimate ──
    # We don't have billing zone camera, so estimate:
    # ~70% of engaged visitors reach billing counter
    billing = round(engaged * 0.70)

    # ── Ensure funnel is monotonically decreasing ──
    # (each stage can't have more people than the previous)
    browsing  = min(browsing,  entered)
    engaged   = min(engaged,   browsing)
    billing   = min(billing,   engaged)
    purchased = min(purchased, billing if billing > 0 else engaged)

    # ── Build stages list ──
    stages = [
        {
            "stage":      "Entered Store",
            "count":      entered,
            "percentage": 100.0,
        },
        {
            "stage":      f"Browsed ({settings.avg_browse_time_minutes}+ min)",
            "count":      browsing,
            "percentage": round(safe_divide(browsing, entered) * 100, 1),
        },
        {
            "stage":      f"Engaged ({settings.avg_engaged_time_minutes}+ min)",
            "count":      engaged,
            "percentage": round(safe_divide(engaged, entered) * 100, 1),
        },
        {
            "stage":      "Reached Billing",
            "count":      billing,
            "percentage": round(safe_divide(billing, entered) * 100, 1),
        },
        {
            "stage":      "Purchased",
            "count":      purchased,
            "percentage": round(safe_divide(purchased, entered) * 100, 1),
        },
    ]

    # ── Drop-off analysis ──
    drop_offs = []
    for i in range(len(stages) - 1):
        from_stage = stages[i]
        to_stage   = stages[i + 1]
        drop_pct   = drop_off_rate(from_stage["count"], to_stage["count"])
        drop_offs.append({
            "from":           from_stage["stage"],
            "to":             to_stage["stage"],
            "drop_count":     from_stage["count"] - to_stage["count"],
            "drop_percentage": drop_pct,
        })

    # ── Find biggest drop-off ──
    biggest_drop = max(drop_offs, key=lambda x: x["drop_percentage"]) if drop_offs else {}

    # ── Overall conversion ──
    overall_conversion = round(safe_divide(purchased, entered) * 100, 2)

    funnel = {
        "store_id":          settings.store_id,
        "date":              date_str,
        "generated_at":      datetime.utcnow().isoformat() + "Z",
        "stages":            stages,
        "conversion_rate":   overall_conversion,
        "drop_off_analysis": {
            "stages":      drop_offs,
            "biggest_drop": biggest_drop.get("from", "N/A")
                            + " → "
                            + biggest_drop.get("to", "N/A")
                            if biggest_drop else "N/A",
            "biggest_drop_pct": biggest_drop.get("drop_percentage", 0.0),
        },
        "summary": {
            "total_visitors":    entered,
            "total_buyers":      purchased,
            "did_not_buy":       entered - purchased,
            "browse_rate":       round(safe_divide(browsing, entered) * 100, 1),
            "engagement_rate":   round(safe_divide(engaged, entered) * 100, 1),
            "purchase_rate":     overall_conversion,
        },
    }

    logger.info("Funnel computed", extra={"date": date_str, "entered": entered, "purchased": purchased})
    return funnel