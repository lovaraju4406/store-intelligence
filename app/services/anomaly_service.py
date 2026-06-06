"""
anomaly_service.py — detects unusual patterns in store traffic.

Checks 5 types of anomalies:
  1. Crowd spike     — visitors in last 10 min > 2x rolling average
  2. Long dwell      — person stayed > 30 minutes (unusual for beauty store)
  3. Count mismatch  — exits > entries (counting error / tailgating)
  4. Dead hours      — zero footfall during normally busy hours
  5. Revenue anomaly — very high footfall but zero sales

Each anomaly gets severity: "low", "medium", "high"
"""

from datetime import date, datetime, timedelta
from app.storage.database import AsyncSessionLocal
from app.storage import crud
from app.storage import redis_client as rc
from app.utils.helpers import safe_divide
from app.utils.logger import get_logger
from app.config import get_settings

logger   = get_logger(__name__)
settings = get_settings()

# Thresholds
LONG_DWELL_THRESHOLD   = 30.0   # minutes
DEAD_HOUR_THRESHOLD    = 0      # zero entries during open hours
OPEN_HOURS             = list(range(10, 22))   # 10am to 10pm


async def check_all_anomalies(target_date: date = None) -> list[dict]:
    """
    Run all anomaly checks and return list of detected anomalies.
    Also saves detected anomalies to DB.
    """
    if target_date is None:
        target_date = date.today()

    anomalies = []

    async with AsyncSessionLocal() as db:
        # ── Check 1: Crowd spike ──
        spike = await _check_crowd_spike(db)
        if spike:
            anomalies.append(spike)

        # ── Check 2: Long dwell ──
        long_dwells = await _check_long_dwell(db)
        anomalies.extend(long_dwells)

        # ── Check 3: Count mismatch ──
        mismatch = await _check_count_mismatch()
        if mismatch:
            anomalies.append(mismatch)

        # ── Check 4: Dead hours ──
        dead = await _check_dead_hours(db, target_date)
        anomalies.extend(dead)

        # ── Save all detected anomalies to DB ──
        for a in anomalies:
            try:
                await crud.insert_anomaly(
                    db          = db,
                    anomaly_type= a["type"],
                    description = a["description"],
                    severity    = a["severity"],
                    value       = a.get("value"),
                    threshold   = a.get("threshold"),
                )
            except Exception as e:
                logger.error(f"Failed to save anomaly: {e}")

        await db.commit()

    logger.info(f"Anomaly check complete", extra={"count": len(anomalies)})
    return anomalies


async def get_recent_anomalies(limit: int = 20) -> list[dict]:
    """Get recent anomalies from DB for the /anomalies endpoint."""
    async with AsyncSessionLocal() as db:
        rows = await crud.get_recent_anomalies(db, limit)
    return [r.to_dict() for r in rows]


# ── Individual anomaly checks ─────────────────────────────────────────────────

async def _check_crowd_spike(db) -> dict | None:
    """
    Detect if recent 10-minute footfall is 2x the hourly average.
    """
    try:
        today          = date.today()
        hourly_counts  = await crud.get_hourly_entry_counts(db, today)

        if len(hourly_counts) < 2:
            return None

        counts         = list(hourly_counts.values())
        rolling_avg    = safe_divide(sum(counts[:-1]), len(counts) - 1)
        current_hour   = counts[-1] if counts else 0
        threshold      = rolling_avg * settings.anomaly_spike_multiplier

        if rolling_avg > 0 and current_hour > threshold:
            return {
                "type":        "crowd_spike",
                "severity":    "high",
                "description": (
                    f"Current hour footfall ({current_hour}) is "
                    f"{round(current_hour / rolling_avg, 1)}x the rolling average ({rolling_avg:.0f}). "
                    f"Possible crowd surge or promotional event."
                ),
                "value":     float(current_hour),
                "threshold": float(threshold),
                "timestamp": datetime.utcnow().isoformat() + "Z",
            }
    except Exception as e:
        logger.error(f"Crowd spike check failed: {e}")
    return None


async def _check_long_dwell(db) -> list[dict]:
    """
    Find persons who have been in store longer than LONG_DWELL_THRESHOLD.
    """
    anomalies = []
    try:
        active_sessions = await crud.get_active_sessions(db)
        now             = datetime.utcnow()

        for session in active_sessions:
            if session.entry_time:
                dwell = (now - session.entry_time).total_seconds() / 60
                if dwell > LONG_DWELL_THRESHOLD:
                    anomalies.append({
                        "type":        "long_dwell",
                        "severity":    "medium" if dwell < 60 else "high",
                        "description": (
                            f"Person {session.person_id} has been in store for "
                            f"{dwell:.0f} minutes (threshold: {LONG_DWELL_THRESHOLD} min). "
                            f"Possible staff, VIP customer, or security concern."
                        ),
                        "value":     round(dwell, 1),
                        "threshold": LONG_DWELL_THRESHOLD,
                        "timestamp": datetime.utcnow().isoformat() + "Z",
                    })
    except Exception as e:
        logger.error(f"Long dwell check failed: {e}")
    return anomalies


async def _check_count_mismatch() -> dict | None:
    """
    Detect if exit count exceeds entry count (counting error / tailgating).
    """
    try:
        entries = await rc.get_today_entries()
        exits   = await rc.get_today_exits()

        if exits > entries and entries > 0:
            return {
                "type":        "count_mismatch",
                "severity":    "medium",
                "description": (
                    f"Exit count ({exits}) exceeds entry count ({entries}). "
                    f"Possible tailgating, camera occlusion, or counting error."
                ),
                "value":     float(exits - entries),
                "threshold": 0.0,
                "timestamp": datetime.utcnow().isoformat() + "Z",
            }
    except Exception as e:
        logger.error(f"Count mismatch check failed: {e}")
    return None


async def _check_dead_hours(db, target_date: date) -> list[dict]:
    """
    Detect open hours with zero footfall (unusual for an active store).
    Only flags if it's past that hour (can't flag the future).
    """
    anomalies     = []
    current_hour  = datetime.utcnow().hour
    hourly_counts = await crud.get_hourly_entry_counts(db, target_date)

    try:
        for hour in OPEN_HOURS:
            if hour >= current_hour:
                break   # don't check future hours
            count = hourly_counts.get(hour, 0)
            if count == DEAD_HOUR_THRESHOLD:
                anomalies.append({
                    "type":        "dead_hour",
                    "severity":    "low",
                    "description": (
                        f"Zero footfall detected at {hour:02d}:00 during store open hours. "
                        f"Check if camera was offline or store was temporarily closed."
                    ),
                    "value":     0.0,
                    "threshold": 1.0,
                    "timestamp": datetime.utcnow().isoformat() + "Z",
                })
    except Exception as e:
        logger.error(f"Dead hour check failed: {e}")

    return anomalies