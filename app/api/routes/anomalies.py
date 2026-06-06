"""
anomalies.py — GET /anomalies endpoint.
Returns detected anomalies and triggers a fresh anomaly check.
"""

from fastapi import APIRouter, Query
from app.services.anomaly_service import check_all_anomalies, get_recent_anomalies

router = APIRouter()


@router.get("/anomalies")
async def anomalies(
    run_check: bool = Query(
        default=False,
        description="If true, runs a fresh anomaly check before returning results."
    ),
    limit: int = Query(default=20, ge=1, le=100),
):
    """
    Get detected anomalies.

    Types detected:
      - crowd_spike    : current hour footfall > 2x rolling average
      - long_dwell     : person in store > 30 minutes
      - count_mismatch : exits > entries (counting error)
      - dead_hour      : zero footfall during open hours
    """
    if run_check:
        fresh = await check_all_anomalies()
        return {
            "source":    "fresh_check",
            "total":     len(fresh),
            "anomalies": fresh,
        }

    recent = await get_recent_anomalies(limit)
    return {
        "source":    "database",
        "total":     len(recent),
        "anomalies": recent,
    }


@router.post("/anomalies/check")
async def trigger_anomaly_check():
    """
    Manually trigger a full anomaly check.
    Results are saved to DB and returned immediately.
    """
    results = await check_all_anomalies()
    return {
        "status":        "completed",
        "anomalies_found": len(results),
        "anomalies":     results,
    }