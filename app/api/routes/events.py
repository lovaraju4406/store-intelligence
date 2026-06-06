"""
events.py — GET /events and POST /events endpoints.

GET  /events        — list recent entry/exit events
GET  /events/zones  — list recent zone events
POST /events        — ingest a new event (used by pipeline)
"""

from fastapi import APIRouter, Query, HTTPException
from pydantic import BaseModel
from datetime import datetime, date
from typing import Optional
from app.storage.database import AsyncSessionLocal, get_db
from app.storage.models import Event, ZoneEvent, QueueEvent
from app.storage import crud
from app.storage import redis_client as rc
from sqlalchemy import select, and_, desc

router = APIRouter()


# ── Pydantic schemas for POST /events ─────────────────────────────────────

class EntryExitEvent(BaseModel):
    event_type:     str                      # "entry" or "exit"
    id_token:       Optional[str] = None
    store_code:     Optional[str] = "ST1008"
    camera_id:      Optional[str] = None
    event_timestamp:Optional[str] = None
    is_staff:       Optional[bool] = False
    gender_pred:    Optional[str] = None
    age_pred:       Optional[int] = None
    age_bucket:     Optional[str] = None
    is_face_hidden: Optional[bool] = False
    group_id:       Optional[str] = None
    group_size:     Optional[int] = None
    source:         Optional[str] = "api"


class ZoneEventSchema(BaseModel):
    event_type:      str                     # "zone_entered" or "zone_exited"
    track_id:        Optional[int] = None
    store_id:        Optional[str] = "ST1008"
    camera_id:       Optional[str] = None
    zone_id:         Optional[str] = None
    zone_name:       Optional[str] = None
    zone_type:       Optional[str] = None
    is_revenue_zone: Optional[str] = "No"
    event_time:      Optional[str] = None
    zone_hotspot_x:  Optional[float] = None
    zone_hotspot_y:  Optional[float] = None
    gender:          Optional[str] = None
    age:             Optional[int] = None
    age_bucket:      Optional[str] = None


class QueueEventSchema(BaseModel):
    queue_event_id:       Optional[str] = None
    event_type:           str
    track_id:             Optional[int] = None
    store_id:             Optional[str] = "ST1008"
    camera_id:            Optional[str] = None
    zone_id:              Optional[str] = None
    zone_name:            Optional[str] = None
    queue_join_ts:        Optional[str] = None
    queue_served_ts:      Optional[str] = None
    queue_exit_ts:        Optional[str] = None
    wait_seconds:         Optional[int] = 0
    queue_position_at_join: Optional[int] = None
    abandoned:            Optional[bool] = False
    gender:               Optional[str] = None
    age_bucket:           Optional[str] = None


# ── GET endpoints ─────────────────────────────────────────────────────────────

@router.get("/events")
async def get_events(
    limit: int  = Query(default=50,  ge=1, le=500),
    offset: int = Query(default=0,   ge=0),
    event_type: str = Query(default=None, description="Filter: entry or exit"),
    date:  str  = Query(default=None, description="Filter by date YYYY-MM-DD"),
):
    """
    List recent entry/exit events with optional filters.
    """
    async with AsyncSessionLocal() as db:
        q = select(Event).order_by(desc(Event.timestamp))

        if event_type:
            q = q.where(Event.event_type == event_type)

        if date:
            try:
                d     = datetime.fromisoformat(date).date()
                start = datetime.combine(d, datetime.min.time())
                end   = datetime.combine(d, datetime.max.time())
                q     = q.where(and_(Event.timestamp >= start, Event.timestamp <= end))
            except ValueError:
                pass

        q      = q.offset(offset).limit(limit)
        result = await db.execute(q)
        events = result.scalars().all()

    return {
        "total":  len(events),
        "offset": offset,
        "limit":  limit,
        "events": [e.to_dict() for e in events],
    }


@router.get("/events/zones")
async def get_zone_events(
    limit: int = Query(default=50, ge=1, le=500),
    zone_type: str = Query(default=None, description="SHELF, DISPLAY, BILLING"),
):
    """List recent zone entry/exit events."""
    async with AsyncSessionLocal() as db:
        q = select(ZoneEvent).order_by(desc(ZoneEvent.event_time))
        if zone_type:
            q = q.where(ZoneEvent.zone_type == zone_type.upper())
        q      = q.limit(limit)
        result = await db.execute(q)
        events = result.scalars().all()

    return {
        "total":  len(events),
        "events": [e.to_dict() for e in events],
    }


@router.get("/events/summary")
async def events_summary():
    """Quick counts of all event types from Redis + DB."""
    return {
        "today_entries":    await rc.get_today_entries(),
        "today_exits":      await rc.get_today_exits(),
        "current_in_store": await rc.get_current_visitors(),
        "last_event_at":    await rc.get_last_event_ts(),
        "pipeline_status":  await rc.get_pipeline_status(),
    }


# ── POST endpoint — ingest events ─────────────────────────────────────────────

@router.post("/events", status_code=201)
async def ingest_event(payload: dict):
    """
    Ingest a single event from the detection pipeline.
    Accepts entry/exit, zone_entered/zone_exited, queue_completed/queue_abandoned.
    """
    event_type = payload.get("event_type", "")

    async with AsyncSessionLocal() as db:
        try:
            if event_type in ("entry", "exit"):
                ts = _parse_ts(payload.get("event_timestamp"))
                event = Event(
                    id_token       = payload.get("id_token"),
                    event_type     = event_type,
                    store_code     = payload.get("store_code", "ST1008"),
                    camera_id      = payload.get("camera_id"),
                    timestamp      = ts,
                    is_staff       = payload.get("is_staff", False),
                    gender_pred    = payload.get("gender_pred"),
                    age_pred       = payload.get("age_pred"),
                    age_bucket     = payload.get("age_bucket"),
                    is_face_hidden = payload.get("is_face_hidden", False),
                    group_id       = payload.get("group_id"),
                    group_size     = payload.get("group_size"),
                    source         = payload.get("source", "api"),
                )
                db.add(event)

                # Update session and Redis
                id_token = payload.get("id_token", f"ID_{int(datetime.utcnow().timestamp())}")
                if event_type == "entry":
                    await crud.create_session(db, id_token, ts)
                    await rc.increment_visitors()
                    await rc.increment_today_entries()
                    await rc.increment_hourly(ts.hour)
                else:
                    await crud.close_session(db, id_token, ts)
                    await rc.decrement_visitors()
                    await rc.increment_today_exits()

                await rc.set_last_event_ts(ts)

            elif event_type in ("zone_entered", "zone_exited"):
                ts = _parse_ts(payload.get("event_time"))
                db.add(ZoneEvent(
                    event_type      = event_type,
                    track_id        = payload.get("track_id"),
                    store_id        = payload.get("store_id", "ST1008"),
                    camera_id       = payload.get("camera_id"),
                    zone_id         = payload.get("zone_id"),
                    zone_name       = payload.get("zone_name"),
                    zone_type       = payload.get("zone_type"),
                    is_revenue_zone = payload.get("is_revenue_zone", "No") == "Yes",
                    event_time      = ts,
                    hotspot_x       = payload.get("zone_hotspot_x"),
                    hotspot_y       = payload.get("zone_hotspot_y"),
                    gender          = payload.get("gender"),
                    age             = payload.get("age"),
                    age_bucket      = payload.get("age_bucket"),
                ))

            elif event_type in ("queue_completed", "queue_abandoned"):
                db.add(QueueEvent(
                    queue_event_id  = payload.get("queue_event_id"),
                    event_type      = event_type,
                    track_id        = payload.get("track_id"),
                    store_id        = payload.get("store_id", "ST1008"),
                    camera_id       = payload.get("camera_id"),
                    zone_id         = payload.get("zone_id"),
                    zone_name       = payload.get("zone_name"),
                    queue_join_ts   = _parse_ts(payload.get("queue_join_ts")),
                    queue_served_ts = _parse_ts(payload.get("queue_served_ts")),
                    queue_exit_ts   = _parse_ts(payload.get("queue_exit_ts")),
                    wait_seconds    = payload.get("wait_seconds", 0),
                    queue_position  = payload.get("queue_position_at_join"),
                    abandoned       = payload.get("abandoned", False),
                    gender          = payload.get("gender"),
                    age_bucket      = payload.get("age_bucket"),
                ))
            else:
                raise HTTPException(status_code=400, detail=f"Unknown event_type: {event_type}")

            await db.commit()
            return {"status": "ok", "event_type": event_type}

        except HTTPException:
            raise
        except Exception as e:
            await db.rollback()
            raise HTTPException(status_code=500, detail=str(e))


def _parse_ts(ts_str) -> datetime:
    if not ts_str:
        return datetime.utcnow()
    try:
        return datetime.fromisoformat(str(ts_str).replace("Z", ""))
    except Exception:
        return datetime.utcnow()