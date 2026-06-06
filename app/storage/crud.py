"""
crud.py — all database reads and writes.
Updated to use id_token (string) for PersonSession
matching the real event schema from sample_events.jsonl.
"""

from datetime import datetime, date
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update, func, and_

from app.storage.models import Event, PersonSession, HourlySummary, AnomalyLog
from app.config import get_settings

settings = get_settings()


# ════════════════════════════════════════════════════════
#  EVENTS
# ════════════════════════════════════════════════════════

async def insert_event(
    db: AsyncSession,
    event_type: str,
    timestamp: datetime,
    id_token: str = None,
    camera_id: str = None,
    is_staff: bool = False,
    gender_pred: str = None,
    age_pred: int = None,
    age_bucket: str = None,
    is_face_hidden: bool = False,
    group_id: str = None,
    group_size: int = None,
    source: str = "simulation",
) -> Event:
    event = Event(
        id_token       = id_token,
        event_type     = event_type,
        store_code     = settings.store_id,
        camera_id      = camera_id,
        timestamp      = timestamp,
        is_staff       = is_staff,
        gender_pred    = gender_pred,
        age_pred       = age_pred,
        age_bucket     = age_bucket,
        is_face_hidden = is_face_hidden,
        group_id       = group_id,
        group_size     = group_size,
        source         = source,
    )
    db.add(event)
    await db.flush()
    return event


async def get_events_by_date(db: AsyncSession, target_date: date) -> list:
    start  = datetime.combine(target_date, datetime.min.time())
    end    = datetime.combine(target_date, datetime.max.time())
    result = await db.execute(
        select(Event)
        .where(and_(Event.timestamp >= start, Event.timestamp <= end))
        .order_by(Event.timestamp.asc())
    )
    return result.scalars().all()


async def get_total_entries_today(db: AsyncSession) -> int:
    today = date.today()
    start = datetime.combine(today, datetime.min.time())
    end   = datetime.combine(today, datetime.max.time())
    result = await db.execute(
        select(func.count(Event.id)).where(and_(
            Event.event_type == "entry",
            Event.timestamp  >= start,
            Event.timestamp  <= end,
        ))
    )
    return result.scalar() or 0


async def get_hourly_entry_counts(db: AsyncSession, target_date: date) -> dict:
    start  = datetime.combine(target_date, datetime.min.time())
    end    = datetime.combine(target_date, datetime.max.time())
    result = await db.execute(
        select(Event.timestamp).where(and_(
            Event.event_type == "entry",
            Event.timestamp  >= start,
            Event.timestamp  <= end,
        ))
    )
    counts = {}
    for ts in result.scalars().all():
        counts[ts.hour] = counts.get(ts.hour, 0) + 1
    return counts


# ════════════════════════════════════════════════════════
#  PERSON SESSIONS  — uses id_token (string)
# ════════════════════════════════════════════════════════

async def create_session(
    db: AsyncSession,
    id_token: str,
    entry_time: datetime,
    gender: str = None,
    age_bucket: str = None,
    is_staff: bool = False,
) -> PersonSession:
    """Create a new session when a person enters."""
    # Check for existing session
    result = await db.execute(
        select(PersonSession).where(PersonSession.id_token == id_token)
    )
    existing = result.scalar()
    if existing:
        return existing

    session = PersonSession(
        id_token   = id_token,
        entry_time = entry_time,
        stage      = "entered",
        gender     = gender,
        age_bucket = age_bucket,
        is_staff   = is_staff,
        store_id   = settings.store_id,
    )
    db.add(session)
    await db.flush()
    return session


async def close_session(
    db: AsyncSession,
    id_token: str,
    exit_time: datetime,
) -> Optional[PersonSession]:
    """Update session with exit time and dwell minutes."""
    result = await db.execute(
        select(PersonSession).where(PersonSession.id_token == id_token)
    )
    session = result.scalar()
    if not session:
        return None

    session.exit_time     = exit_time
    dwell                 = (exit_time - session.entry_time).total_seconds() / 60
    session.dwell_minutes = round(dwell, 2)

    if dwell >= settings.avg_engaged_time_minutes:
        session.stage = "engaged"
    elif dwell >= settings.avg_browse_time_minutes:
        session.stage = "browsing"

    await db.flush()
    return session


async def get_active_sessions(db: AsyncSession) -> list:
    """Sessions with no exit time (still inside store)."""
    result = await db.execute(
        select(PersonSession).where(PersonSession.exit_time == None)
    )
    return result.scalars().all()


async def get_avg_dwell_time(db: AsyncSession, target_date: date) -> float:
    start  = datetime.combine(target_date, datetime.min.time())
    end    = datetime.combine(target_date, datetime.max.time())
    result = await db.execute(
        select(func.avg(PersonSession.dwell_minutes)).where(and_(
            PersonSession.entry_time >= start,
            PersonSession.entry_time <= end,
            PersonSession.exit_time  != None,
            PersonSession.is_staff   == False,
        ))
    )
    avg = result.scalar()
    return round(avg, 2) if avg else 0.0


async def get_funnel_counts(db: AsyncSession, target_date: date) -> dict:
    start  = datetime.combine(target_date, datetime.min.time())
    end    = datetime.combine(target_date, datetime.max.time())
    result = await db.execute(
        select(PersonSession).where(and_(
            PersonSession.entry_time >= start,
            PersonSession.entry_time <= end,
            PersonSession.is_staff   == False,
        ))
    )
    sessions  = result.scalars().all()
    total     = len(sessions)
    browsing  = sum(1 for s in sessions if s.stage in ("browsing", "engaged", "purchased"))
    engaged   = sum(1 for s in sessions if s.stage in ("engaged", "purchased"))
    purchased = sum(1 for s in sessions if s.purchased)
    return {
        "entered":   total,
        "browsing":  browsing,
        "engaged":   engaged,
        "purchased": purchased,
    }


# ════════════════════════════════════════════════════════
#  HOURLY SUMMARY
# ════════════════════════════════════════════════════════

async def upsert_hourly_summary(
    db: AsyncSession,
    target_date: str,
    hour: int,
    entry_count: int,
    exit_count: int,
    avg_dwell: float = 0.0,
) -> None:
    result = await db.execute(
        select(HourlySummary).where(and_(
            HourlySummary.date == target_date,
            HourlySummary.hour == hour,
        ))
    )
    existing = result.scalar()
    if existing:
        existing.entry_count = entry_count
        existing.exit_count  = exit_count
        existing.avg_dwell   = avg_dwell
    else:
        db.add(HourlySummary(
            date=target_date, hour=hour,
            entry_count=entry_count, exit_count=exit_count,
            avg_dwell=avg_dwell, store_id=settings.store_id,
        ))
    await db.flush()


async def get_hourly_summary(db: AsyncSession, target_date: str) -> list:
    result = await db.execute(
        select(HourlySummary)
        .where(HourlySummary.date == target_date)
        .order_by(HourlySummary.hour.asc())
    )
    return result.scalars().all()


# ════════════════════════════════════════════════════════
#  ANOMALY LOGS
# ════════════════════════════════════════════════════════

async def insert_anomaly(
    db: AsyncSession,
    anomaly_type: str,
    description: str,
    severity: str = "medium",
    value: float = None,
    threshold: float = None,
) -> AnomalyLog:
    anomaly = AnomalyLog(
        anomaly_type = anomaly_type,
        description  = description,
        severity     = severity,
        value        = value,
        threshold    = threshold,
        store_id     = settings.store_id,
    )
    db.add(anomaly)
    await db.flush()
    return anomaly


async def get_recent_anomalies(db: AsyncSession, limit: int = 20) -> list:
    result = await db.execute(
        select(AnomalyLog)
        .order_by(AnomalyLog.timestamp.desc())
        .limit(limit)
    )
    return result.scalars().all()