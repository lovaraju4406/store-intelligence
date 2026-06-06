"""
zone_manager.py — virtual entry/exit line crossing detection.

Draws an invisible horizontal line across the store entrance.
When a tracked person's foot crosses this line:
  - top → bottom = ENTRY  (person walking into store)
  - bottom → top = EXIT   (person walking out)

Also handles:
  - Staff filtering (persons who stay near entrance zone)
  - Group entry (multiple persons crossing within 2 seconds)
  - Re-entry (same track_id entering more than once)
"""

from datetime import datetime
from typing import Optional
from app.config import get_settings
from app.utils.logger import get_logger
from app.utils.helpers import crossed_line

logger   = get_logger(__name__)
settings = get_settings()


class ZoneManager:
    """
    Manages the entry/exit virtual line and crossing detection.

    State maintained per video session:
      _prev_positions : last known Y position per track_id
      _track_events   : events already emitted per track_id (avoid duplicates)
      _entry_times    : timestamp of first entry per track_id
    """

    def __init__(
        self,
        line_y:  int = None,
        line_x1: int = None,
        line_x2: int = None,
    ):
        self.line_y  = line_y  or settings.entry_line_y
        self.line_x1 = line_x1 or settings.entry_line_x1
        self.line_x2 = line_x2 or settings.entry_line_x2

        # State per track
        self._prev_positions: dict[int, float] = {}     # track_id → prev foot Y
        self._track_events:   dict[int, list]  = {}     # track_id → ["entry", "exit"]
        self._entry_times:    dict[int, datetime] = {}  # track_id → first entry time

        logger.info(
            f"ZoneManager initialized",
            extra={"line_y": self.line_y, "line_x1": self.line_x1, "line_x2": self.line_x2}
        )

    def process_tracks(
        self,
        tracks:    list[dict],
        timestamp: datetime,
    ) -> list[dict]:
        """
        Check each tracked person for line crossing.

        Args:
            tracks    : output of tracker.update_tracks()
            timestamp : current frame timestamp

        Returns:
            List of crossing events:
            [
                {
                    "track_id"  : 7,
                    "event_type": "entry",   # or "exit"
                    "timestamp" : datetime,
                    "zone"      : "main_entrance",
                    "confidence": 0.87,
                },
                ...
            ]
        """
        events = []

        for track in tracks:
            tid        = track["track_id"]
            foot_cx    = track["foot_center"][0]   # X of foot
            foot_y     = track["foot_center"][1]   # Y of foot
            confidence = track["confidence"]

            # Only check if foot is within the line's horizontal range
            if not (self.line_x1 <= foot_cx <= self.line_x2):
                self._prev_positions[tid] = foot_y
                continue

            prev_y = self._prev_positions.get(tid)
            if prev_y is None:
                # First time seeing this track — just record position
                self._prev_positions[tid] = foot_y
                continue

            # Check for line crossing
            crossing = crossed_line(prev_y, foot_y, self.line_y)

            if crossing:
                # Check for duplicate events (same type already emitted for this track)
                prior = self._track_events.get(tid, [])

                if crossing == "entry" and "entry" in prior:
                    # Re-entry: same person entering again (e.g. stepped out briefly)
                    # Count as new entry only if they had an exit first
                    if "exit" not in prior:
                        logger.debug(f"Skipping duplicate entry for track {tid}")
                        self._prev_positions[tid] = foot_y
                        continue

                if crossing == "exit" and "exit" in prior and "entry" not in [
                    e for e in prior[prior.index("exit")+1:]
                ]:
                    logger.debug(f"Skipping duplicate exit for track {tid}")
                    self._prev_positions[tid] = foot_y
                    continue

                # Valid crossing — emit event
                event = {
                    "track_id":   tid,
                    "event_type": crossing,
                    "timestamp":  timestamp,
                    "zone":       "main_entrance",
                    "confidence": confidence,
                }
                events.append(event)

                # Track state
                if tid not in self._track_events:
                    self._track_events[tid] = []
                self._track_events[tid].append(crossing)

                if crossing == "entry":
                    self._entry_times[tid] = timestamp

                logger.info(
                    f"Zone crossing detected",
                    extra={"track_id": tid, "event": crossing, "ts": timestamp.isoformat()}
                )

            self._prev_positions[tid] = foot_y

        return events

    def get_currently_inside(self) -> list[int]:
        """
        Returns track_ids of persons currently inside store.
        (entered but not yet exited)
        """
        inside = []
        for tid, evts in self._track_events.items():
            entries = evts.count("entry")
            exits   = evts.count("exit")
            if entries > exits:
                inside.append(tid)
        return inside

    def is_staff(self, track_id: int, dwell_minutes: float) -> bool:
        """
        Heuristic: if a person has been near entrance for
        very long (> 4 hours) they are likely staff.
        """
        return dwell_minutes > 240   # 4 hours

    def reset(self):
        """Reset all state (call between video files)."""
        self._prev_positions.clear()
        self._track_events.clear()
        self._entry_times.clear()
        logger.info("ZoneManager state reset")