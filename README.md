# Store Intelligence System

End-to-end store analytics using CCTV footage, event streaming, and POS data.
Built for the Purplle Tech Challenge 2026 — Round 2.

---

## Quick Start (Evaluator)

```bash
# 1. Clone and enter project
git clone <repo-url>
cd store-intelligence

# 2. Copy data files
cp POS_-_sample_transactionsb1e826f.csv  data/sales/
cp "entry 1.mp4"      data/videos/
cp "entry 2.mp4"      data/videos/
cp billing_area.mp4   data/videos/
cp zone.mp4           data/videos/

# 3. Start everything
docker compose up

# 4. In a new terminal — run simulation
python scripts/simulate_events.py --events 80

# 5. Check results
open http://localhost:8000/docs
open http://localhost:8000/metrics
open http://localhost:8000/funnel
```

---

## System Requirements

- Docker Desktop (running)
- Python 3.11+ (for local development)
- 4GB RAM minimum

---

## API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| GET | `/health` | System health check |
| GET | `/metrics` | Full store metrics |
| GET | `/metrics/live` | Real-time live snapshot |
| GET | `/metrics/conversion` | Conversion rate report |
| GET | `/metrics/demographics` | Gender and age breakdown |
| GET | `/funnel` | Customer journey funnel |
| GET | `/funnel/queue` | Billing queue analytics |
| GET | `/events` | Raw entry/exit events |
| GET | `/events/zones` | Zone visit events |
| GET | `/events/summary` | Event counts summary |
| GET | `/anomalies` | Detected anomalies |
| POST | `/events` | Ingest a new event |
| POST | `/anomalies/check` | Trigger anomaly check |

Interactive docs: **http://localhost:8000/docs**

---

## Sample API Responses

### GET /metrics
```json
{
  "store_id": "ST1008",
  "store_name": "Brigade_Bangalore",
  "date": "2026-04-10",
  "total_footfall": 87,
  "customer_footfall": 81,
  "current_in_store": 12,
  "conversion_rate": 22.99,
  "avg_dwell_time_minutes": 14.3,
  "peak_hour": "18:00-19:00",
  "total_revenue": 45280.50,
  "unique_buyers": 20,
  "hourly_footfall": {
    "10:00": 3, "11:00": 5, "14:00": 8, "18:00": 18
  }
}
```

### GET /funnel
```json
{
  "stages": [
    {"stage": "Entered Store",   "count": 81,  "percentage": 100.0},
    {"stage": "Browsed (2+ min)","count": 57,  "percentage": 70.4},
    {"stage": "Engaged (5+ min)","count": 35,  "percentage": 43.2},
    {"stage": "Reached Billing", "count": 24,  "percentage": 29.6},
    {"stage": "Purchased",       "count": 20,  "percentage": 24.7}
  ],
  "conversion_rate": 24.7,
  "drop_off_analysis": {
    "biggest_drop": "Browsed (2+ min) → Engaged (5+ min)",
    "biggest_drop_pct": 38.6
  }
}
```

---

## Running Without Docker (Local Dev)

```bash
# 1. Create conda environment
conda create -n store-intel python=3.11 -y
conda activate store-intel

# 2. Install dependencies
pip install -r requirements.txt

# 3. Start Redis (Docker)
docker run -d -p 6379:6379 redis:7-alpine

# 4. Start API
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

# 5. Run simulation
python scripts/simulate_events.py --events 80

# 6. Run on actual video
python scripts/run_pipeline.py --all data/videos/
```

---

## Running Tests

```bash
conda activate store-intel
pytest
```

Expected output:
```
tests/test_health.py         6 passed
tests/test_events.py         9 passed
tests/test_metrics.py       10 passed
tests/test_funnel.py        11 passed
tests/test_anomaly.py        8 passed
tests/test_pipeline.py      16 passed
tests/test_sales_loader.py  12 passed
72 passed in ~8s
```

---

## Project Structure

```
store-intelligence/
├── docker-compose.yml       # starts API + Redis + pipeline
├── Dockerfile               # Python 3.11 + dependencies
├── requirements.txt         # pinned packages
├── .env                     # environment variables
├── pytest.ini               # test config
├── DESIGN.md                # system architecture
├── CHOICES.md               # engineering decisions
│
├── app/
│   ├── main.py              # FastAPI entry point
│   ├── config.py            # settings from .env
│   ├── api/routes/          # health, metrics, funnel, events, anomalies
│   ├── pipeline/            # detector, tracker, zone_manager, event_processor
│   ├── services/            # metrics, funnel, conversion, anomaly, sales_loader
│   ├── storage/             # models, database, crud, redis_client
│   └── utils/               # logger, helpers
│
├── data/
│   ├── sales/               # POS_sample_transactions.csv
│   └── videos/              # entry1.mp4, entry2.mp4, billing.mp4, zone.mp4
│
├── scripts/
│   ├── simulate_events.py   # generate synthetic events
│   └── run_pipeline.py      # process real CCTV footage
│
└── tests/                   # 72 pytest tests
```

---

## Architecture Decisions

See [DESIGN.md](DESIGN.md) for full system architecture.
See [CHOICES.md](CHOICES.md) for engineering trade-off decisions.

---

## Tech Stack

| Component | Technology |
|---|---|
| API Framework | FastAPI + Uvicorn |
| Detection | YOLOv8n (ultralytics) |
| Tracking | ByteTrack (built into ultralytics) |
| Video | OpenCV |
| Database | SQLite + SQLAlchemy (async) |
| Live Cache | Redis |
| Data Processing | Pandas |
| Testing | Pytest + pytest-asyncio |
| Container | Docker + Docker Compose |