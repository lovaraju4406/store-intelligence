# DESIGN.md — Store Intelligence System Architecture

## 1. System Overview

The Store Intelligence System is an end-to-end pipeline that ingests raw CCTV footage from multiple cameras, detects and tracks persons, generates structured events, and exposes real-time business intelligence via REST APIs.

The system answers one core business question:

> **Out of every 100 people who walked into the store today, how many bought something — and where did the rest drop off?**

---

## 2. High-Level Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                        INPUT SOURCES                        │
│  entry 1.mp4  entry 2.mp4  billing_area.mp4  zone.mp4       │
│         (CCTV footage from Store 2 cameras)                 │
└──────────────────────┬──────────────────────────────────────┘
                       │
                       ▼
┌─────────────────────────────────────────────────────────────┐
│                   DETECTION PIPELINE                        │
│                                                             │
│  Frame Reader (OpenCV)                                      │
│       │                                                     │
│       ▼                                                     │
│  Person Detector (YOLOv8n)  ──→  bounding boxes            │
│       │                                                     │
│       ▼                                                     │
│  Person Tracker (ByteTrack) ──→  persistent track_ids       │
│       │                                                     │
│       ▼                                                     │
│  Zone Manager  ──→  entry / exit / zone / queue events      │
│       │                                                     │
│       ▼                                                     │
│  Event Processor  ──→  DB write + Redis update              │
└──────────────────────┬──────────────────────────────────────┘
                       │
           ┌───────────┴───────────┐
           ▼                       ▼
┌──────────────────┐    ┌─────────────────────┐
│   SQLite (DB)    │    │   Redis (live cache) │
│                  │    │                     │
│ events           │    │ current_visitors     │
│ zone_events      │    │ today_entries        │
│ queue_events     │    │ today_exits          │
│ person_sessions  │    │ hourly:{h}           │
│ hourly_summary   │    │ pipeline_status      │
│ anomaly_logs     │    │ last_event_ts        │
└────────┬─────────┘    └──────────┬──────────┘
         │                         │
         └───────────┬─────────────┘
                     ▼
┌─────────────────────────────────────────────┐
│              FASTAPI REST API               │
│                                             │
│  GET /health      system health check       │
│  GET /metrics     store intelligence        │
│  GET /funnel      conversion funnel         │
│  GET /events      raw event stream          │
│  GET /anomalies   anomaly alerts            │
│  POST /events     ingest events             │
└─────────────────────────────────────────────┘
                     │
                     ▼
┌─────────────────────────────────────────────┐
│             POS DATA INTEGRATION            │
│  POS_sample_transactions.csv                │
│  → unique buyers (order_time grouping)      │
│  → total revenue, top brands                │
│  → conversion rate calculation              │
└─────────────────────────────────────────────┘
```

---

## 3. Component Design

### 3.1 Detection Pipeline (`app/pipeline/`)

**Frame ingestion** — OpenCV reads frames from video files. Every Nth frame is processed (configurable via `FRAME_SKIP`) to balance accuracy and speed. At 25fps with frame_skip=3, we process ~8 frames/second which is sufficient for store tracking.

**Person detection** — YOLOv8n (nano variant) runs inference on each processed frame. Only class 0 (person) detections above the confidence threshold (default 0.5) are kept. YOLOv8n was chosen over larger variants because it runs at ~45fps on CPU, making it viable without a GPU.

**Person tracking** — ByteTrack assigns a stable integer `track_id` to each person across frames. ByteTrack handles occlusion (person temporarily hidden) by keeping the track alive for up to 30 frames (configurable). This prevents double-counting when someone pauses in a doorway or is temporarily blocked by a display unit.

**Zone crossing detection** — A virtual horizontal line is drawn at the store entrance. The foot position (bottom-center of bounding box) is used instead of the body center because feet touch the ground and give more accurate crossing detection. When foot Y crosses the line:
- Above → Below = **entry** (walking into store)
- Below → Above = **exit** (walking out)

**Multiple cameras** — The system handles 4 camera feeds:
- `entry 1.mp4` and `entry 2.mp4` — primary entry/exit counting
- `billing_area.mp4` — queue detection at billing counter
- `zone.mp4` — zone engagement (shelf/display visits)

### 3.2 Event Schema

Three event types matching the provided `sample_events.jsonl` schema:

```json
// Entry/Exit
{
  "event_type": "entry",
  "id_token": "ID_60001",
  "store_code": "ST1008",
  "camera_id": "cam1",
  "event_timestamp": "2026-04-10T14:30:00",
  "is_staff": false,
  "gender_pred": "F",
  "age_pred": 28,
  "age_bucket": "25-34",
  "group_id": null,
  "group_size": null
}

// Zone Visit
{
  "event_type": "zone_entered",
  "track_id": 101,
  "zone_id": "ST1008_Z01",
  "zone_name": "Left Shelf",
  "zone_type": "SHELF",
  "is_revenue_zone": "Yes",
  "event_time": "2026-04-10T14:32:00",
  "zone_hotspot_x": 320.5,
  "zone_hotspot_y": 240.1
}

// Billing Queue
{
  "event_type": "queue_completed",
  "queue_event_id": "QE_001",
  "queue_join_ts": "2026-04-10T14:40:00",
  "wait_seconds": 60,
  "abandoned": false
}
```

### 3.3 Storage Design

**SQLite** was chosen for persistence because:
- Zero infrastructure overhead (no separate DB server)
- Sufficient for single-store analytics (~10K events/day)
- Works inside Docker without external volume complexity
- SQLAlchemy async support via aiosqlite

**Redis** was chosen for live counters because:
- O(1) increment operations for real-time footfall counts
- Survives API restarts (counters persist)
- Decoupled from DB — API can serve live data without querying SQLite
- Graceful fallback: if Redis is unavailable, API falls back to DB queries

**6 database tables:**

| Table | Purpose |
|---|---|
| `events` | Every entry/exit event with demographics |
| `zone_events` | Shelf and display zone visits |
| `queue_events` | Billing queue completions and abandonments |
| `person_sessions` | One row per visit (entry→exit + dwell time) |
| `hourly_summary` | Pre-aggregated hourly counts for fast API reads |
| `anomaly_logs` | Detected anomalies with severity and description |

### 3.4 API Design

All endpoints follow REST conventions. No authentication required (evaluator access). CORS enabled for all origins.

**`GET /metrics`** — The primary endpoint. Combines 3 data sources:
1. SQLite event counts (accurate historical data)
2. Redis live counters (real-time current_in_store)
3. POS CSV (buyer count for conversion rate)

**`GET /funnel`** — 5-stage funnel derived from `person_sessions.stage`:
- `entered` → walked through entrance
- `browsing` → dwell ≥ 2 minutes
- `engaged` → dwell ≥ 5 minutes
- `reached_billing` → joined queue (from queue_events)
- `purchased` → matched from POS data

**`POST /events`** — Accepts all 3 event types in a single endpoint. Event type is determined by `event_type` field in the payload. This allows the pipeline to use one endpoint for all event ingestion.

### 3.5 Simulation Mode

When no CCTV video is available, `simulate_events.py` generates synthetic events that:
- Match the exact schema from `sample_events.jsonl`
- Follow realistic hourly traffic patterns (low morning, peak evening)
- Include all 3 event types (entry/exit, zone, queue)
- Produce ~20 purchases matching POS data buyer count
- Are posted to the API via HTTP so they go through the full pipeline

This ensures the system demonstrates all capabilities even without a camera feed.

---

## 4. Data Flow

```
CCTV Video
    │
    ├─→ YOLOv8n detects persons per frame
    │       └─→ ByteTrack assigns stable track_ids
    │               └─→ ZoneManager detects line crossings
    │                       └─→ EventProcessor writes to:
    │                               ├─→ SQLite (events table)
    │                               ├─→ SQLite (person_sessions)
    │                               └─→ Redis (live counters)
    │
POS CSV
    │
    └─→ SalesLoader reads unique order_times
            └─→ Buyer count for conversion rate
                    └─→ /metrics and /funnel APIs
```

---

## 5. Store Layout Mapping

Based on the provided `store 2 - layout.png`:

```
┌──────────────────────────────────────────┐
│  B.O.H (Back of House — stock room)      │
├──────────────────────────────────────────┤
│  Wall Units (7-10)    Cash Counter       │
│                                          │
│  MK Gondola 2    F.O.H    Makeup Points  │
│                                          │
│  MK Gondola 1         Wall Units (1-6)   │
├──────────────────────────────────────────┤
│           ENTRANCE (bottom center)       │
└──────────────────────────────────────────┘
```

**Camera assignments:**
- `entry 1.mp4` + `entry 2.mp4` → positioned above entrance, covering entry zone
- `zone.mp4` → covering F.O.H area (gondolas and wall units)
- `billing_area.mp4` → covering cash counter area

**Virtual entry line** is drawn horizontally just inside the entrance glazing. Staff exits via same entrance so `is_staff` flag filters them from customer counts.

---

## 6. Anomaly Detection

Four anomaly types detected continuously:

| Type | Trigger | Severity |
|---|---|---|
| `crowd_spike` | Current hour footfall > 2× rolling average | High |
| `long_dwell` | Person in store > 30 minutes | Medium/High |
| `count_mismatch` | Exit count > entry count | Medium |
| `dead_hour` | Zero footfall during open hours (10am–10pm) | Low |

Anomalies are saved to `anomaly_logs` table and returned via `GET /anomalies`.

---

## 7. Production Readiness

- **Docker Compose** — single `docker compose up` starts all 3 services (API, pipeline, Redis)
- **Health check** — `GET /health` returns component status, used by Docker healthcheck
- **Structured logging** — JSON format logs with timestamp, level, name, message
- **Graceful degradation** — Redis failure does not crash the API
- **Tests** — 70+ pytest test cases covering all endpoints and pipeline logic
- **Environment variables** — all config via `.env`, no hardcoded values