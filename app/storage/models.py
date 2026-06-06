"""
SQLAlchemy ORM models — updated to match actual event schema
from sample_events.jsonl provided by Purplle.

Tables:
  - events         : entry/exit events (with demographic fields)
  - zone_events    : zone_entered/zone_exited events
  - queue_events   : queue_completed/queue_abandoned at billing
  - person_sessions: one row per person visit
  - hourly_summary : aggregated hourly counts
  - anomaly_logs   : detected anomalies
"""

from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, DateTime, Boolean, Text, Index
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


# ── Table 1: Entry / Exit events ────────────────────────────────────────────
class Event(Base):
    __tablename__ = "events"

    id            = Column(Integer, primary_key=True, autoincrement=True)
    id_token      = Column(String(50), nullable=True)       # e.g. "ID_60001"
    event_type    = Column(String(20), nullable=False)      # "entry" or "exit"
    store_code    = Column(String(30), default="ST1008")
    camera_id     = Column(String(30), nullable=True)       # "cam1", "cam2"
    timestamp     = Column(DateTime, default=datetime.utcnow, nullable=False)
    is_staff      = Column(Boolean, default=False)
    gender_pred   = Column(String(5), nullable=True)        # "M" or "F"
    age_pred      = Column(Integer, nullable=True)
    age_bucket    = Column(String(20), nullable=True)       # "25-34"
    is_face_hidden= Column(Boolean, default=False)
    group_id      = Column(String(30), nullable=True)       # "G_10"
    group_size    = Column(Integer, nullable=True)
    source        = Column(String(20), default="simulation") # "video" / "simulation"

    __table_args__ = (
        Index("ix_events_timestamp", "timestamp"),
        Index("ix_events_id_token",  "id_token"),
        Index("ix_events_event_type","event_type"),
        Index("ix_events_is_staff",  "is_staff"),
    )

    def to_dict(self):
        return {
            "id":            self.id,
            "id_token":      self.id_token,
            "event_type":    self.event_type,
            "store_code":    self.store_code,
            "camera_id":     self.camera_id,
            "timestamp":     self.timestamp.isoformat() if self.timestamp else None,
            "is_staff":      self.is_staff,
            "gender_pred":   self.gender_pred,
            "age_pred":      self.age_pred,
            "age_bucket":    self.age_bucket,
            "is_face_hidden":self.is_face_hidden,
            "group_id":      self.group_id,
            "group_size":    self.group_size,
            "source":        self.source,
        }


# ── Table 2: Zone events (shelf / display visits) ───────────────────────────
class ZoneEvent(Base):
    __tablename__ = "zone_events"

    id             = Column(Integer, primary_key=True, autoincrement=True)
    event_type     = Column(String(20), nullable=False)   # "zone_entered"/"zone_exited"
    track_id       = Column(Integer, nullable=True)
    store_id       = Column(String(30), default="ST1008")
    camera_id      = Column(String(30), nullable=True)
    zone_id        = Column(String(60), nullable=True)    # "PURPLLE_MUM_1076_Z01"
    zone_name      = Column(String(60), nullable=True)    # "Left Shelf"
    zone_type      = Column(String(30), nullable=True)    # "SHELF", "DISPLAY", "BILLING"
    is_revenue_zone= Column(Boolean, default=False)
    event_time     = Column(DateTime, nullable=False)
    hotspot_x      = Column(Float, nullable=True)
    hotspot_y      = Column(Float, nullable=True)
    gender         = Column(String(5), nullable=True)
    age            = Column(Integer, nullable=True)
    age_bucket     = Column(String(20), nullable=True)

    __table_args__ = (
        Index("ix_zone_event_time", "event_time"),
        Index("ix_zone_track_id",   "track_id"),
        Index("ix_zone_zone_id",    "zone_id"),
    )

    def to_dict(self):
        return {
            "event_type":      self.event_type,
            "track_id":        self.track_id,
            "zone_id":         self.zone_id,
            "zone_name":       self.zone_name,
            "zone_type":       self.zone_type,
            "is_revenue_zone": self.is_revenue_zone,
            "event_time":      self.event_time.isoformat() if self.event_time else None,
            "gender":          self.gender,
            "age_bucket":      self.age_bucket,
        }


# ── Table 3: Queue events (billing counter) ─────────────────────────────────
class QueueEvent(Base):
    __tablename__ = "queue_events"

    id                   = Column(Integer, primary_key=True, autoincrement=True)
    queue_event_id       = Column(String(60), nullable=True, unique=True)
    event_type           = Column(String(30), nullable=False)  # "queue_completed"/"queue_abandoned"
    track_id             = Column(Integer, nullable=True)
    store_id             = Column(String(30), default="ST1008")
    camera_id            = Column(String(50), nullable=True)
    zone_id              = Column(String(60), nullable=True)
    zone_name            = Column(String(60), nullable=True)
    queue_join_ts        = Column(DateTime, nullable=True)
    queue_served_ts      = Column(DateTime, nullable=True)
    queue_exit_ts        = Column(DateTime, nullable=True)
    wait_seconds         = Column(Integer, default=0)
    queue_position       = Column(Integer, nullable=True)
    abandoned            = Column(Boolean, default=False)
    gender               = Column(String(5), nullable=True)
    age_bucket           = Column(String(20), nullable=True)

    __table_args__ = (
        Index("ix_queue_join_ts",  "queue_join_ts"),
        Index("ix_queue_abandoned","abandoned"),
    )

    def to_dict(self):
        return {
            "queue_event_id":  self.queue_event_id,
            "event_type":      self.event_type,
            "track_id":        self.track_id,
            "wait_seconds":    self.wait_seconds,
            "abandoned":       self.abandoned,
            "queue_join_ts":   self.queue_join_ts.isoformat() if self.queue_join_ts else None,
            "queue_exit_ts":   self.queue_exit_ts.isoformat() if self.queue_exit_ts else None,
        }


# ── Table 4: Per-person visit sessions ──────────────────────────────────────
class PersonSession(Base):
    __tablename__ = "person_sessions"

    id            = Column(Integer, primary_key=True, autoincrement=True)
    id_token      = Column(String(50), nullable=True, unique=True)
    entry_time    = Column(DateTime, nullable=False)
    exit_time     = Column(DateTime, nullable=True)
    dwell_minutes = Column(Float, default=0.0)
    stage         = Column(String(30), default="entered")
    purchased     = Column(Boolean, default=False)
    gender        = Column(String(5), nullable=True)
    age_bucket    = Column(String(20), nullable=True)
    is_staff      = Column(Boolean, default=False)
    store_id      = Column(String(30), default="ST1008")

    __table_args__ = (
        Index("ix_sessions_entry_time", "entry_time"),
        Index("ix_sessions_purchased",  "purchased"),
        Index("ix_sessions_is_staff",   "is_staff"),
    )

    def to_dict(self):
        return {
            "id_token":      self.id_token,
            "entry_time":    self.entry_time.isoformat() if self.entry_time else None,
            "exit_time":     self.exit_time.isoformat() if self.exit_time else None,
            "dwell_minutes": round(self.dwell_minutes, 2),
            "stage":         self.stage,
            "purchased":     self.purchased,
            "gender":        self.gender,
            "age_bucket":    self.age_bucket,
            "is_staff":      self.is_staff,
        }


# ── Table 5: Hourly summary ──────────────────────────────────────────────────
class HourlySummary(Base):
    __tablename__ = "hourly_summary"

    id          = Column(Integer, primary_key=True, autoincrement=True)
    date        = Column(String(10), nullable=False)
    hour        = Column(Integer, nullable=False)
    entry_count = Column(Integer, default=0)
    exit_count  = Column(Integer, default=0)
    avg_dwell   = Column(Float, default=0.0)
    store_id    = Column(String(30), default="ST1008")

    __table_args__ = (Index("ix_hourly_date_hour", "date", "hour"),)

    def to_dict(self):
        return {
            "date":        self.date,
            "hour":        self.hour,
            "entry_count": self.entry_count,
            "exit_count":  self.exit_count,
            "avg_dwell":   round(self.avg_dwell, 2),
        }


# ── Table 6: Anomaly logs ────────────────────────────────────────────────────
class AnomalyLog(Base):
    __tablename__ = "anomaly_logs"

    id           = Column(Integer, primary_key=True, autoincrement=True)
    anomaly_type = Column(String(50), nullable=False)
    description  = Column(Text, nullable=False)
    severity     = Column(String(10), default="medium")
    timestamp    = Column(DateTime, default=datetime.utcnow)
    value        = Column(Float, nullable=True)
    threshold    = Column(Float, nullable=True)
    store_id     = Column(String(30), default="ST1008")

    def to_dict(self):
        return {
            "id":           self.id,
            "anomaly_type": self.anomaly_type,
            "description":  self.description,
            "severity":     self.severity,
            "timestamp":    self.timestamp.isoformat() if self.timestamp else None,
            "value":        self.value,
            "threshold":    self.threshold,
        }