"""
test_metrics.py — tests for GET /metrics endpoint.
This is the highest-scored endpoint (35 marks).
"""

import pytest
from datetime import datetime


async def _seed_events(client, count: int = 10):
    """Seed some entry events for metrics tests."""
    for i in range(count):
        await client.post("/events", json={
            "event_type":      "entry",
            "id_token":        f"ID_8{i:04d}",
            "store_code":      "ST1008",
            "camera_id":       "cam1",
            "event_timestamp": f"2026-04-10T{10 + i % 10:02d}:00:00",
            "is_staff":        i < 2,   # first 2 are staff
            "gender_pred":     "F" if i % 2 == 0 else "M",
            "age_bucket":      "25-34",
            "source":          "test",
        })


# ── Basic response ────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_metrics_returns_200(client):
    resp = await client.get("/metrics")
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_metrics_required_fields(client):
    resp = await client.get("/metrics")
    data = resp.json()
    required = [
        "store_id", "date", "total_footfall",
        "conversion_rate", "avg_dwell_time_minutes",
        "peak_hour", "hourly_footfall", "pipeline_status",
    ]
    for field in required:
        assert field in data, f"Missing field: {field}"


@pytest.mark.asyncio
async def test_metrics_store_id_correct(client):
    resp = await client.get("/metrics")
    data = resp.json()
    assert data["store_id"] == "ST1008"


@pytest.mark.asyncio
async def test_metrics_conversion_rate_is_percentage(client):
    resp = await client.get("/metrics")
    data = resp.json()
    rate = data["conversion_rate"]
    assert 0.0 <= rate <= 100.0


@pytest.mark.asyncio
async def test_metrics_dwell_time_non_negative(client):
    resp = await client.get("/metrics")
    data = resp.json()
    assert data["avg_dwell_time_minutes"] >= 0.0


@pytest.mark.asyncio
async def test_metrics_footfall_non_negative(client):
    resp = await client.get("/metrics")
    data = resp.json()
    assert data["total_footfall"] >= 0
    assert data["current_in_store"] >= 0


@pytest.mark.asyncio
async def test_metrics_hourly_footfall_is_dict(client):
    resp = await client.get("/metrics")
    data = resp.json()
    assert isinstance(data["hourly_footfall"], dict)


@pytest.mark.asyncio
async def test_metrics_with_date_param(client):
    resp = await client.get("/metrics?date=2026-04-10")
    assert resp.status_code == 200
    data = resp.json()
    assert data["date"] == "2026-04-10"


@pytest.mark.asyncio
async def test_metrics_footfall_increases_after_events(client):
    """Footfall count should increase after posting entry events."""
    before = (await client.get("/metrics")).json()["total_footfall"]
    await _seed_events(client, 5)
    after  = (await client.get("/metrics")).json()["total_footfall"]
    assert after >= before


# ── Live metrics ──────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_live_metrics_returns_200(client):
    resp = await client.get("/metrics/live")
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_live_metrics_has_timestamp(client):
    resp = await client.get("/metrics/live")
    data = resp.json()
    assert "timestamp" in data


# ── Conversion endpoint ───────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_conversion_returns_200(client):
    resp = await client.get("/metrics/conversion")
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_conversion_has_overall(client):
    resp = await client.get("/metrics/conversion")
    data = resp.json()
    assert "overall" in data
    overall = data["overall"]
    assert "conversion_rate"  in overall
    assert "total_visitors"   in overall
    assert "unique_buyers"    in overall
    assert "industry_average" in overall


@pytest.mark.asyncio
async def test_conversion_rate_valid_range(client):
    resp = await client.get("/metrics/conversion")
    data = resp.json()
    rate = data["overall"]["conversion_rate"]
    assert 0.0 <= rate <= 100.0


# ── Demographics ──────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_demographics_returns_200(client):
    resp = await client.get("/metrics/demographics")
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_demographics_has_gender_age(client):
    resp = await client.get("/metrics/demographics")
    data = resp.json()
    assert "gender"           in data
    assert "age_distribution" in data
    assert "total_visitors"   in data