"""
event_processor.py — converts raw zone crossing events into
structured database records and Redis counter updates.

This is the bridge between the detection pipeline and the storage layer.
Every entry/exit crossing goes through here before being stored.

Responsibilities:
  1. Assign a unique person_id (separate from tracker's track_id)
  2. Write Event row to SQLite
  3. Create/close PersonSession row
  4. Increment/decrement Redis live counters
  5. Log anomalies if detected
"""

from datetime import datetime
from app.storage.database import get_session
from app.storage import crud
from app.storage import redis_client as rc
from app.utils.logger import get_logger
from app.utils.helpers import minutes_between
from app.config import get_settings

logger   = get_logger(__name__)
settings = get_settings()


class EventProcessor:
    """
    Stateful processor — maintains mapping from track_id to person_id
    across the lifetime of one video/simulation session.
    """

    def __init__(self):
        # track_id (ByteTrack) → person_id (our sequential ID)
        self._track_to_person: dict[int, int] = {}
        self._next_person_id: int = 1

    def _get_or_create_person_id(self, track_id: int) -> int:
        """Map tracker ID to our person ID. Creates new if first seen."""
        if track_id not in self._track_to_person:
            self._track_to_person[track_id] = self._next_person_id
            self._next_person_id += 1
        return self._track_to_person[track_id]

    async def process(self, crossing_event: dict, source: str = "video") -> dict:
        """
        Process a single zone crossing event.

        Args:
            crossing_event: output from ZoneManager.process_tracks()
            source        : "video" or "simulation"

        Returns:
            Processed event dict with person_id assigned.
        """
        track_id   = crossing_event["track_id"]
        event_type = crossing_event["event_type"]   # "entry" or "exit"
        timestamp  = crossing_event["timestamp"]
        zone       = crossing_event.get("zone", "main_entrance")
        confidence = crossing_event.get("confidence", 1.0)

        person_id  = self._get_or_create_person_id(track_id)

        # ── Write to SQLite ──
        db = await get_session()
        try:
            await crud.insert_event(
                db         = db,
                person_id  = person_id,
                event_type = event_type,
                timestamp  = timestamp,
                zone       = zone,
                confidence = confidence,
                source     = source,
            )

            if event_type == "entry":
                await crud.create_session(db, person_id, timestamp)
            elif event_type == "exit":
                await crud.close_session(db, person_id, timestamp)

            await db.commit()
        except Exception as e:
            logger.error(f"DB write failed: {e}")
            await db.rollback()
        finally:
            await db.close()

        # ── Update Redis live counters ──
        try:
            if event_type == "entry":
                await rc.increment_visitors()
                await rc.increment_today_entries()
                await rc.increment_hourly(timestamp.hour)
            elif event_type == "exit":
                await rc.decrement_visitors()
                await rc.increment_today_exits()

            await rc.set_last_event_ts(timestamp)
        except Exception as e:
            logger.warning(f"Redis update failed: {e}")

        result = {
            "person_id":  person_id,
            "track_id":   track_id,
            "event_type": event_type,
            "timestamp":  timestamp.isoformat(),
            "zone":       zone,
            "confidence": confidence,
            "source":     source,
        }

        logger.info(
            "Event processed",
            extra={"person_id": person_id, "event_type": event_type}
        )
        return result

    async def process_batch(
        self,
        crossing_events: list[dict],
        source: str = "video",
    ) -> list[dict]:
        """Process multiple crossing events from one frame."""
        results = []
        for evt in crossing_events:
            processed = await self.process(evt, source)
            results.append(processed)
        return results

    def reset(self):
        """Reset person ID mapping (call between sessions)."""
        self._track_to_person.clear()
        self._next_person_id = 1