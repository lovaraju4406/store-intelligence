"""
test_sales_loader.py — tests for POS CSV loading and parsing.
"""

import pytest
import os
import pandas as pd
from app.services.sales_loader import (
    get_sales_summary, get_unique_buyer_count, get_total_revenue, _empty_summary
)


def test_empty_summary_structure():
    """Empty summary must have all required keys."""
    s = _empty_summary()
    required = [
        "date", "unique_buyers", "total_transactions",
        "total_revenue", "avg_order_value", "top_brands",
        "hourly_sales", "data_available",
    ]
    for key in required:
        assert key in s


def test_empty_summary_data_available_false():
    s = _empty_summary()
    assert s["data_available"] == False


def test_empty_summary_numeric_defaults():
    s = _empty_summary()
    assert s["unique_buyers"]      == 0
    assert s["total_transactions"] == 0
    assert s["total_revenue"]      == 0.0
    assert s["avg_order_value"]    == 0.0


def test_get_sales_summary_returns_dict():
    result = get_sales_summary()
    assert isinstance(result, dict)


def test_get_sales_summary_has_all_keys():
    result = get_sales_summary()
    required = [
        "date", "unique_buyers", "total_transactions",
        "total_revenue", "avg_order_value",
        "hourly_sales", "data_available",
    ]
    for key in required:
        assert key in result, f"Missing key: {key}"


def test_get_sales_summary_unique_buyers_non_negative():
    result = get_sales_summary()
    assert result["unique_buyers"] >= 0


def test_get_sales_summary_revenue_non_negative():
    result = get_sales_summary()
    assert result["total_revenue"] >= 0.0


def test_get_sales_summary_avg_order_value_non_negative():
    result = get_sales_summary()
    assert result["avg_order_value"] >= 0.0


def test_get_unique_buyer_count_returns_int():
    count = get_unique_buyer_count()
    assert isinstance(count, int)
    assert count >= 0


def test_get_total_revenue_returns_float():
    revenue = get_total_revenue()
    assert isinstance(revenue, float)
    assert revenue >= 0.0


def test_hourly_sales_is_dict():
    result = get_sales_summary()
    assert isinstance(result["hourly_sales"], dict)


def test_hourly_sales_keys_format():
    """Hourly keys should be in HH:00 format."""
    result = get_sales_summary()
    for key in result["hourly_sales"]:
        assert ":" in key, f"Invalid hour key format: {key}"


def test_top_brands_is_list():
    result = get_sales_summary()
    assert isinstance(result["top_brands"], list)


def test_avg_order_value_consistent():
    """avg_order_value = total_revenue / unique_buyers."""
    result = get_sales_summary()
    if result["unique_buyers"] > 0:
        expected = round(result["total_revenue"] / result["unique_buyers"], 2)
        assert abs(result["avg_order_value"] - expected) < 0.1