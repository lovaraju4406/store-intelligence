"""
conversion_service.py — conversion rate calculations.

Conversion rate = (unique buyers / total visitors) × 100

Also provides:
  - Hourly conversion breakdown
  - Comparison against industry average
  - Revenue efficiency metrics
"""

from datetime import date, datetime
from app.storage.database import AsyncSessionLocal
from app.storage import crud
from app.services.sales_loader import get_sales_summary
from app.utils.helpers import safe_divide, conversion_rate
from app.utils.logger import get_logger
from app.config import get_settings

logger   = get_logger(__name__)
settings = get_settings()

# Industry average conversion rate for beauty retail (India)
INDUSTRY_AVG_CONVERSION = 22.0   # ~22% for physical beauty stores


async def get_conversion_report(target_date: date = None) -> dict:
    """
    Full conversion rate report for a given date.
    """
    if target_date is None:
        target_date = date.today()

    date_str = target_date.isoformat()

    # ── Get footfall from DB ──
    async with AsyncSessionLocal() as db:
        total_visitors = await crud.get_total_entries_today(db)
        hourly_entries = await crud.get_hourly_entry_counts(db, target_date)

    # ── Get sales data ──
    sales          = get_sales_summary()
    unique_buyers  = sales.get("unique_buyers", 0)
    total_revenue  = sales.get("total_revenue", 0.0)
    hourly_sales   = sales.get("hourly_sales", {})

    # ── Overall conversion ──
    conv_rate = conversion_rate(unique_buyers, total_visitors)

    # ── Hourly conversion breakdown ──
    hourly_conversion = {}
    for hour_key, visitor_count in hourly_entries.items():
        hour_label  = f"{hour_key:02d}:00"
        buyer_count = hourly_sales.get(hour_label, 0)
        rate        = round(safe_divide(buyer_count, visitor_count) * 100, 1)
        hourly_conversion[hour_label] = {
            "visitors":        visitor_count,
            "buyers":          buyer_count,
            "conversion_rate": rate,
        }

    # ── Performance vs industry average ──
    vs_industry = round(conv_rate - INDUSTRY_AVG_CONVERSION, 2)
    performance = (
        "above_average" if conv_rate > INDUSTRY_AVG_CONVERSION
        else "below_average" if conv_rate < INDUSTRY_AVG_CONVERSION
        else "at_average"
    )

    # ── Revenue metrics ──
    revenue_per_visitor = round(safe_divide(total_revenue, total_visitors), 2)
    revenue_per_buyer   = round(safe_divide(total_revenue, unique_buyers), 2)

    report = {
        "store_id":              settings.store_id,
        "date":                  date_str,
        "generated_at":          datetime.utcnow().isoformat() + "Z",

        "overall": {
            "total_visitors":       total_visitors,
            "unique_buyers":        unique_buyers,
            "non_buyers":           total_visitors - unique_buyers,
            "conversion_rate":      conv_rate,
            "industry_average":     INDUSTRY_AVG_CONVERSION,
            "vs_industry":          vs_industry,
            "performance":          performance,
        },

        "revenue": {
            "total_revenue":        total_revenue,
            "revenue_per_visitor":  revenue_per_visitor,
            "revenue_per_buyer":    revenue_per_buyer,
        },

        "hourly_breakdown":     hourly_conversion,

        "insights": _generate_insights(conv_rate, total_visitors, unique_buyers, hourly_conversion),
    }

    logger.info("Conversion report generated", extra={"rate": conv_rate, "date": date_str})
    return report


def _generate_insights(
    conv_rate: float,
    visitors: int,
    buyers: int,
    hourly: dict,
) -> list[str]:
    """Generate human-readable insights from the conversion data."""
    insights = []

    if conv_rate > INDUSTRY_AVG_CONVERSION:
        insights.append(
            f"Conversion rate {conv_rate}% is {conv_rate - INDUSTRY_AVG_CONVERSION:.1f}% above industry average."
        )
    else:
        insights.append(
            f"Conversion rate {conv_rate}% is {INDUSTRY_AVG_CONVERSION - conv_rate:.1f}% below industry average. "
            f"Consider improving in-store engagement."
        )

    if visitors > 0 and buyers == 0:
        insights.append("No purchases recorded. Verify sales CSV is loaded correctly.")

    # Find best performing hour
    if hourly:
        best_hour = max(hourly, key=lambda h: hourly[h].get("conversion_rate", 0))
        best_rate = hourly[best_hour].get("conversion_rate", 0)
        if best_rate > 0:
            insights.append(f"Best performing hour: {best_hour} with {best_rate}% conversion.")

    if visitors > 50 and conv_rate < 15:
        insights.append(
            "High footfall but low conversion — consider staff engagement training or product placement review."
        )

    return insights