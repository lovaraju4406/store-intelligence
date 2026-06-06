"""
test_events.py — tests for POST /events and GET /events.
"""

import pytest
from datetime import datetime


ENTRY_EVENT = {
    "event_type":      "entry",
    "id_token":        "ID_70001",
    "store_code":      "ST1008",
    "camera_id":       "cam1",
    "event_timestamp": "2026-04-10T14:30:00",
    "is_staff":        False,
    "gender_pred":     "F",
    "age_pred":        28,
    "age_bucket":      "25-34",
    "is_face_hidden":  False,
    "group_id":        None,
    "group_size":      None,
    "source":          "test",
}

EXIT_EVENT = {
    "event_type":      "exit",
    "id_token":        "ID_70001",
    "store_code":      "ST1008",
    "camera_id":       "cam1",
    "event_timestamp": "2026-04-10T14:45:00",
    "is_staff":        False,
    "gender_pred":     "F",
    "age_pred":        28,
    "age_bucket":      "25-34",
    "source":          "test",
}

ZONE_EVENT = {
    "event_type":      "zone_entered",
    "track_id":        101,
    "store_id":        "ST1008",
    "camera_id":       "cam2",
    "zone_id":         "ST1008_Z01",
    "zone_name":       "Left Shelf",
    "zone_type":       "SHELF",
    "is_revenue_zone": "Yes",
    "event_time":      "2026-04-10T14:32:00",
    "zone_hotspot_x":  320.5,
    "zone_hotspot_y":  240.1,
    "gender":          "F",
    "age":             28,
    "age_bucket":      "25-34",
}

QUEUE_EVENT = {
    "event_type":             "queue_completed",
    "queue_event_id":         "QE_TEST_001",
    "track_id":               101,
    "store_id":               "ST1008",
    "camera_id":              "ST1008_CAM6",
    "zone_id":                "ST1008_Z_BILLING_01",
    "zone_name":              "Billing Counter Queue",
    "zone_type":              "BILLING",
    "queue_join_ts":          "2026-04-10T14:40:00",
    "queue_served_ts":        "2026-04-10T14:41:00",
    "queue_exit_ts":          "2026-04-10T14:43:00",
    "wait_seconds":           60,
    "queue_position_at_join": 2,
    "abandoned":              False,
    "gender":                 "F",
    "age_bucket":             "25-34",
}


# ── POST /events ──────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_post_entry_event(client):
    resp = await client.post("/events", json=ENTRY_EVENT)
    assert resp.status_code == 201
    data = resp.json()
    assert data["status"]     == "ok"
    assert data["event_type"] == "entry"


@pytest.mark.asyncio
async def test_post_exit_event(client):
    resp = await client.post("/events", json=EXIT_EVENT)
    assert resp.status_code == 201


@pytest.mark.asyncio
async def test_post_zone_event(client):
    resp = await client.post("/events", json=ZONE_EVENT)
    assert resp.status_code == 201


@pytest.mark.asyncio
async def test_post_queue_event(client):
    resp = await client.post("/events", json=QUEUE_EVENT)
    assert resp.status_code == 201


@pytest.mark.asyncio
async def test_post_invalid_event_type(client):
    resp = await client.post("/events", json={"event_type": "unknown"})
    assert resp.status_code == 400


# ── GET /events ───────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_get_events_returns_200(client):
    resp = await client.get("/events")
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_get_events_has_required_fields(client):
    resp = await client.get("/events")
    data = resp.json()
    assert "total"  in data
    assert "events" in data
    assert "limit"  in data
    assert "offset" in data


@pytest.mark.asyncio
async def test_get_events_limit(client):
    resp = await client.get("/events?limit=5")
    data = resp.json()
    assert len(data["events"]) <= 5


@pytest.mark.asyncio
async def test_get_events_filter_entry(client):
    # Post a known entry first
    await client.post("/events", json=ENTRY_EVENT)
    resp = await client.get("/events?event_type=entry")
    data = resp.json()
    for evt in data["events"]:
        assert evt["event_type"] == "entry"


@pytest.mark.asyncio
async def test_get_events_summary(client):
    resp = await client.get("/events/summary")
    assert resp.status_code == 200
    data = resp.json()
    assert "today_entries"    in data
    assert "today_exits"      in data
    assert "current_in_store" in data


@pytest.mark.asyncio
async def test_get_zone_events(client):
    resp = await client.get("/events/zones")
    assert resp.status_code == 200
    data = resp.json()
    assert "events" in data
    assert "total"  in data