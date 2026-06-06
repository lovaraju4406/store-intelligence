"""
Shared helper utilities used across pipeline and services.
"""

from datetime import datetime, date
from typing import Optional


# ── Time helpers ──────────────────────────────────────────────────────────────

def now() -> datetime:
    """Current UTC datetime."""
    return datetime.utcnow()


def today_str() -> str:
    """Today's date as string: '2026-04-10'"""
    return date.today().isoformat()


def format_duration(minutes: float) -> str:
    """
    Convert minutes to human readable string.
    Example: 75.5 → "1h 15m"
    """
    if minutes < 1:
        return "< 1 min"
    hours = int(minutes // 60)
    mins  = int(minutes % 60)
    if hours > 0:
        return f"{hours}h {mins}m"
    return f"{mins}m"


def minutes_between(start: datetime, end: datetime) -> float:
    """Calculate minutes between two datetimes."""
    delta = (end - start).total_seconds()
    return round(delta / 60, 2)


def hour_label(hour: int) -> str:
    """Convert hour int to label: 14 → '14:00'"""
    return f"{hour:02d}:00"


# ── Bounding box helpers ───────────────────────────────────────────────────────

def bbox_center(bbox: list) -> tuple[float, float]:
    """
    Get center point of a bounding box.
    bbox format: [x1, y1, x2, y2]
    """
    x1, y1, x2, y2 = bbox
    return ((x1 + x2) / 2, (y1 + y2) / 2)


def bbox_bottom_center(bbox: list) -> tuple[float, float]:
    """
    Get bottom-center of a bounding box.
    Used for foot-level tracking (more accurate for entry/exit zone crossing).
    bbox format: [x1, y1, x2, y2]
    """
    x1, y1, x2, y2 = bbox
    return ((x1 + x2) / 2, y2)


def crossed_line(
    prev_y: float,
    curr_y: float,
    line_y: float,
) -> Optional[str]:
    """
    Check if a person crossed a horizontal line between two frames.

    Returns:
        "entry" if moved from above line to below (into store)
        "exit"  if moved from below line to above (out of store)
        None    if no crossing
    """
    if prev_y < line_y <= curr_y:
        return "entry"
    if prev_y >= line_y > curr_y:
        return "exit"
    return None


# ── Stats helpers ─────────────────────────────────────────────────────────────

def safe_divide(numerator: float, denominator: float, default: float = 0.0) -> float:
    """Division that returns default instead of ZeroDivisionError."""
    if denominator == 0:
        return default
    return round(numerator / denominator, 4)


def conversion_rate(buyers: int, visitors: int) -> float:
    """
    Store conversion rate as percentage.
    Example: 20 buyers, 87 visitors → 22.99%
    """
    return round(safe_divide(buyers, visitors) * 100, 2)


def peak_hour(hourly_counts: dict) -> str:
    """
    Find the hour with highest footfall.
    hourly_counts: {hour_int: count}
    Returns: "18:00-19:00"
    """
    if not hourly_counts:
        return "N/A"
    peak = max(hourly_counts, key=hourly_counts.get)
    return f"{hour_label(peak)}-{hour_label(peak + 1)}"


def drop_off_rate(from_count: int, to_count: int) -> float:
    """
    Percentage of people who dropped off between two funnel stages.
    Example: 61 browsing → 38 engaged = 37.7% drop
    """
    if from_count == 0:
        return 0.0
    return round((1 - to_count / from_count) * 100, 2)