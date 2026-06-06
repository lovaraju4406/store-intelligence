"""
test_pipeline.py — unit tests for pipeline components.
Tests zone crossing logic, tracker fallback, and helpers.
"""

import pytest
from datetime import datetime
from app.utils.helpers import (
    crossed_line, conversion_rate, drop_off_rate,
    peak_hour, safe_divide, bbox_bottom_center,
)
from app.pipeline.zone_manager import ZoneManager


# ── crossed_line ──────────────────────────────────────────────────────────────

def test_crossed_line_entry():
    """Moving from above line (y=390) to below (y=410) = entry."""
    assert crossed_line(390, 410, 400) == "entry"


def test_crossed_line_exit():
    """Moving from below line (y=410) to above (y=390) = exit."""
    assert crossed_line(410, 390, 400) == "exit"


def test_crossed_line_no_crossing():
    """Both positions on same side = no crossing."""
    assert crossed_line(350, 380, 400) is None


def test_crossed_line_exact_line():
    """Exactly on the line going down = entry."""
    assert crossed_line(399, 400, 400) == "entry"


def test_crossed_line_no_movement():
    """No movement = no crossing."""
    assert crossed_line(300, 300, 400) is None


# ── bbox helpers ──────────────────────────────────────────────────────────────

def test_bbox_bottom_center():
    bbox = [100, 50, 200, 300]
    cx, cy = bbox_bottom_center(bbox)
    assert cx == 150.0
    assert cy == 300


def test_bbox_bottom_center_small():
    bbox = [0, 0, 10, 20]
    cx, cy = bbox_bottom_center(bbox)
    assert cx == 5.0
    assert cy == 20


# ── conversion_rate ───────────────────────────────────────────────────────────

def test_conversion_rate_normal():
    assert conversion_rate(20, 87) == pytest.approx(22.99, abs=0.1)


def test_conversion_rate_zero_visitors():
    assert conversion_rate(0, 0) == 0.0


def test_conversion_rate_100_percent():
    assert conversion_rate(10, 10) == 100.0


def test_conversion_rate_range():
    rate = conversion_rate(15, 100)
    assert 0.0 <= rate <= 100.0


# ── safe_divide ───────────────────────────────────────────────────────────────

def test_safe_divide_normal():
    assert safe_divide(10, 4) == 2.5


def test_safe_divide_zero_denominator():
    assert safe_divide(10, 0) == 0.0


def test_safe_divide_custom_default():
    assert safe_divide(10, 0, default=-1.0) == -1.0


# ── drop_off_rate ─────────────────────────────────────────────────────────────

def test_drop_off_rate_normal():
    rate = drop_off_rate(100, 60)
    assert rate == pytest.approx(40.0, abs=0.1)


def test_drop_off_rate_no_drop():
    assert drop_off_rate(50, 50) == 0.0


def test_drop_off_rate_zero_from():
    assert drop_off_rate(0, 10) == 0.0


# ── peak_hour ─────────────────────────────────────────────────────────────────

def test_peak_hour_finds_max():
    counts = {10: 5, 14: 12, 18: 20, 19: 15}
    assert peak_hour(counts) == "18:00-19:00"


def test_peak_hour_empty():
    assert peak_hour({}) == "N/A"


def test_peak_hour_single_entry():
    assert peak_hour({15: 7}) == "15:00-16:00"


# ── ZoneManager ───────────────────────────────────────────────────────────────

def test_zone_manager_init():
    zm = ZoneManager(line_y=400, line_x1=0, line_x2=1280)
    assert zm.line_y  == 400
    assert zm.line_x1 == 0
    assert zm.line_x2 == 1280


def test_zone_manager_detects_entry():
    zm = ZoneManager(line_y=400, line_x1=0, line_x2=1280)
    tracks = [
        {"track_id": 1, "foot_center": (640, 390), "confidence": 0.9, "bbox": [0,0,100,390]},
    ]
    # First frame — just records position
    zm.process_tracks(tracks, datetime.utcnow())
    # Second frame — crosses line
    tracks2 = [
        {"track_id": 1, "foot_center": (640, 410), "confidence": 0.9, "bbox": [0,0,100,410]},
    ]
    events = zm.process_tracks(tracks2, datetime.utcnow())
    assert len(events) == 1
    assert events[0]["event_type"] == "entry"


def test_zone_manager_detects_exit():
    zm = ZoneManager(line_y=400, line_x1=0, line_x2=1280)
    # Set up: person is inside (below line)
    tracks_in = [
        {"track_id": 2, "foot_center": (640, 420), "confidence": 0.9, "bbox": [0,0,100,420]},
    ]
    zm.process_tracks(tracks_in, datetime.utcnow())
    # Now exits (moves above line)
    tracks_out = [
        {"track_id": 2, "foot_center": (640, 380), "confidence": 0.9, "bbox": [0,0,100,380]},
    ]
    events = zm.process_tracks(tracks_out, datetime.utcnow())
    assert len(events) == 1
    assert events[0]["event_type"] == "exit"


def test_zone_manager_no_crossing():
    zm = ZoneManager(line_y=400, line_x1=0, line_x2=1280)
    tracks = [{"track_id": 3, "foot_center": (640, 300), "confidence": 0.9, "bbox": [0,0,100,300]}]
    zm.process_tracks(tracks, datetime.utcnow())
    tracks2 = [{"track_id": 3, "foot_center": (640, 320), "confidence": 0.9, "bbox": [0,0,100,320]}]
    events = zm.process_tracks(tracks2, datetime.utcnow())
    assert len(events) == 0


def test_zone_manager_outside_x_range():
    """Person outside horizontal range of line should not trigger event."""
    zm = ZoneManager(line_y=400, line_x1=100, line_x2=900)
    tracks = [{"track_id": 4, "foot_center": (50, 390), "confidence": 0.9, "bbox": [0,0,50,390]}]
    zm.process_tracks(tracks, datetime.utcnow())
    tracks2 = [{"track_id": 4, "foot_center": (50, 410), "confidence": 0.9, "bbox": [0,0,50,410]}]
    events = zm.process_tracks(tracks2, datetime.utcnow())
    assert len(events) == 0


def test_zone_manager_reset():
    zm = ZoneManager(line_y=400)
    zm._prev_positions[1] = 390
    zm._track_events[1]   = ["entry"]
    zm.reset()
    assert len(zm._prev_positions) == 0
    assert len(zm._track_events)   == 0