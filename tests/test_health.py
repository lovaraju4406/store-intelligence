"""
test_health.py — tests for GET /health endpoint.
"""

import pytest


@pytest.mark.asyncio
async def test_health_returns_200(client):
    resp = await client.get("/health")
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_health_has_required_fields(client):
    resp = await client.get("/health")
    data = resp.json()
    assert "status"     in data
    assert "timestamp"  in data
    assert "store_id"   in data
    assert "components" in data


@pytest.mark.asyncio
async def test_health_components_present(client):
    resp = await client.get("/health")
    data = resp.json()
    comps = data["components"]
    assert "api"      in comps
    assert "database" in comps
    assert "redis"    in comps


@pytest.mark.asyncio
async def test_health_api_component_ok(client):
    resp = await client.get("/health")
    data = resp.json()
    assert data["components"]["api"] == "ok"


@pytest.mark.asyncio
async def test_root_returns_200(client):
    resp = await client.get("/")
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_root_has_endpoints(client):
    resp = await client.get("/")
    data = resp.json()
    assert "endpoints" in data
    endpoints = data["endpoints"]
    assert "metrics"   in endpoints
    assert "funnel"    in endpoints
    assert "health"    in endpoints
    assert "events"    in endpoints
    assert "anomalies" in endpoints