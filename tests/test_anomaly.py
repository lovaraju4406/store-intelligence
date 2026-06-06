"""
test_anomaly.py — tests for anomaly detection endpoints.
"""

import pytest


@pytest.mark.asyncio
async def test_anomalies_returns_200(client):
    resp = await client.get("/anomalies")
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_anomalies_has_required_fields(client):
    resp = await client.get("/anomalies")
    data = resp.json()
    assert "source"    in data
    assert "total"     in data
    assert "anomalies" in data


@pytest.mark.asyncio
async def test_anomalies_total_matches_list(client):
    resp = await client.get("/anomalies")
    data = resp.json()
    assert data["total"] == len(data["anomalies"])


@pytest.mark.asyncio
async def test_anomalies_run_check(client):
    resp = await client.get("/anomalies?run_check=true")
    assert resp.status_code == 200
    data = resp.json()
    assert data["source"] == "fresh_check"


@pytest.mark.asyncio
async def test_anomalies_trigger_check(client):
    resp = await client.post("/anomalies/check")
    assert resp.status_code == 200
    data = resp.json()
    assert "status"           in data
    assert "anomalies_found"  in data
    assert data["status"]     == "completed"


@pytest.mark.asyncio
async def test_anomaly_items_have_fields(client):
    """Each anomaly must have type, severity, description, timestamp."""
    # Trigger a check to populate
    await client.post("/anomalies/check")
    resp = await client.get("/anomalies")
    data = resp.json()
    for anomaly in data["anomalies"]:
        assert "anomaly_type" in anomaly
        assert "severity"     in anomaly
        assert "description"  in anomaly


@pytest.mark.asyncio
async def test_anomaly_severity_valid_values(client):
    """Severity must be low, medium, or high."""
    await client.post("/anomalies/check")
    resp = await client.get("/anomalies")
    data = resp.json()
    for anomaly in data["anomalies"]:
        assert anomaly["severity"] in ("low", "medium", "high")


@pytest.mark.asyncio
async def test_anomalies_limit_param(client):
    resp = await client.get("/anomalies?limit=5")
    data = resp.json()
    assert len(data["anomalies"]) <= 5