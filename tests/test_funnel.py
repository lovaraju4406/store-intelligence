"""
test_funnel.py — tests for GET /funnel endpoint.
Funnel must be monotonically decreasing and logically consistent.
"""

import pytest


# ── Basic response ────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_funnel_returns_200(client):
    resp = await client.get("/funnel")
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_funnel_required_fields(client):
    resp = await client.get("/funnel")
    data = resp.json()
    assert "stages"            in data
    assert "conversion_rate"   in data
    assert "drop_off_analysis" in data
    assert "summary"           in data


@pytest.mark.asyncio
async def test_funnel_has_five_stages(client):
    resp = await client.get("/funnel")
    data = resp.json()
    assert len(data["stages"]) == 5


@pytest.mark.asyncio
async def test_funnel_stages_have_required_fields(client):
    resp = await client.get("/funnel")
    data = resp.json()
    for stage in data["stages"]:
        assert "stage"      in stage
        assert "count"      in stage
        assert "percentage" in stage


@pytest.mark.asyncio
async def test_funnel_first_stage_is_100_percent(client):
    """First stage (Entered Store) must always be 100%."""
    resp = await client.get("/funnel")
    data = resp.json()
    first_stage = data["stages"][0]
    assert first_stage["percentage"] == 100.0


@pytest.mark.asyncio
async def test_funnel_is_monotonically_decreasing(client):
    """Each stage count must be <= previous stage count."""
    resp = await client.get("/funnel")
    data = resp.json()
    counts = [s["count"] for s in data["stages"]]
    for i in range(1, len(counts)):
        assert counts[i] <= counts[i - 1], (
            f"Stage {i} count ({counts[i]}) > stage {i-1} count ({counts[i-1]})"
        )


@pytest.mark.asyncio
async def test_funnel_no_negative_counts(client):
    resp = await client.get("/funnel")
    data = resp.json()
    for stage in data["stages"]:
        assert stage["count"] >= 0


@pytest.mark.asyncio
async def test_funnel_percentages_between_0_and_100(client):
    resp = await client.get("/funnel")
    data = resp.json()
    for stage in data["stages"]:
        assert 0.0 <= stage["percentage"] <= 100.0


@pytest.mark.asyncio
async def test_funnel_conversion_rate_matches_last_stage(client):
    """conversion_rate must equal last stage percentage."""
    resp = await client.get("/funnel")
    data = resp.json()
    last_pct  = data["stages"][-1]["percentage"]
    conv_rate = data["conversion_rate"]
    assert abs(last_pct - conv_rate) < 0.1   # allow tiny float rounding


@pytest.mark.asyncio
async def test_funnel_drop_off_analysis_present(client):
    resp = await client.get("/funnel")
    data = resp.json()
    doa = data["drop_off_analysis"]
    assert "biggest_drop"     in doa
    assert "biggest_drop_pct" in doa
    assert "stages"           in doa


@pytest.mark.asyncio
async def test_funnel_with_date_param(client):
    resp = await client.get("/funnel?date=2026-04-10")
    assert resp.status_code == 200
    data = resp.json()
    assert data["date"] == "2026-04-10"


@pytest.mark.asyncio
async def test_funnel_summary_fields(client):
    resp = await client.get("/funnel")
    data = resp.json()
    summary = data["summary"]
    assert "total_visitors"  in summary
    assert "total_buyers"    in summary
    assert "purchase_rate"   in summary
    assert "browse_rate"     in summary
    assert "engagement_rate" in summary


# ── Queue analytics ───────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_queue_analytics_returns_200(client):
    resp = await client.get("/funnel/queue")
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_queue_analytics_has_fields(client):
    resp = await client.get("/funnel/queue")
    data = resp.json()
    assert "total_queue_events" in data
    assert "completed"          in data
    assert "abandoned"          in data
    assert "abandonment_rate"   in data
    assert "avg_wait_seconds"   in data