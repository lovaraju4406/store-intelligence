"""
sales_loader.py — reads the actual POS transactions CSV provided by Purplle.

CSV columns: order_id, order_date, order_time, store_id,
             product_id, brand_name, total_amount

Unique buyers  = unique (order_date + order_time) combinations
                 (same timestamp = same order/customer)
Total revenue  = sum of total_amount
Top brands     = most frequent brand_name values
"""

import os
import pandas as pd
from datetime import date
from app.utils.logger import get_logger
from app.utils.helpers import safe_divide

logger = get_logger(__name__)

# Try both file names (original + POS sample)
POS_CSV_PATHS = [
    os.path.join("data", "sales", "POS_-_sample_transactionsb1e826f.csv"),
    os.path.join("data", "sales", "Brigade_Bangalore_10_April_26__1_bc6219c.csv"),
]


def _find_csv() -> str | None:
    for path in POS_CSV_PATHS:
        if os.path.exists(path):
            return path
    return None


def load_sales_data() -> pd.DataFrame | None:
    path = _find_csv()
    if not path:
        logger.warning("POS CSV not found in data/sales/")
        return None
    try:
        df = pd.read_csv(path)
        df.columns = df.columns.str.strip().str.lower()
        logger.info(f"POS CSV loaded", extra={"rows": len(df), "file": path})
        return df
    except Exception as e:
        logger.error(f"Failed to load POS CSV: {e}")
        return None


def get_sales_summary() -> dict:
    """
    Extract business metrics from POS CSV.
    """
    df = load_sales_data()
    if df is None:
        return _empty_summary()

    try:
        # ── Unique buyers = unique order_time groups ──
        # Multiple rows with same order_time = same transaction/customer
        if "order_time" in df.columns and "order_date" in df.columns:
            df["order_key"] = df["order_date"].astype(str) + "_" + df["order_time"].astype(str)
            unique_buyers   = df["order_key"].nunique()
        elif "order_id" in df.columns:
            # If order_id is already unique per transaction
            unique_buyers = df["order_id"].nunique()
        else:
            unique_buyers = len(df)

        # ── Total revenue ──
        amount_col = next((c for c in ["total_amount", "amount", "gmv"] if c in df.columns), None)
        total_revenue = 0.0
        if amount_col:
            df[amount_col] = pd.to_numeric(df[amount_col], errors="coerce").fillna(0)
            total_revenue  = round(float(df[amount_col].sum()), 2)

        avg_order_value = round(safe_divide(total_revenue, unique_buyers), 2)

        # ── Top brands ──
        top_brands = []
        if "brand_name" in df.columns:
            top_brands = (
                df["brand_name"]
                .value_counts()
                .head(5)
                .index.tolist()
            )

        # ── Hourly sales distribution ──
        hourly_sales = {}
        if "order_time" in df.columns:
            df["_hour"] = pd.to_datetime(df["order_time"], format="%H:%M:%S", errors="coerce").dt.hour
            hourly_raw  = (
                df.dropna(subset=["_hour"])
                .drop_duplicates(subset=["order_key"] if "order_key" in df.columns else ["order_id"])
                .groupby("_hour")
                .size()
                .to_dict()
            )
            hourly_sales = {f"{int(h):02d}:00": int(c) for h, c in hourly_raw.items()}

        # ── Top product ──
        top_product_id = None
        if "product_id" in df.columns and amount_col:
            top_product_id = str(
                df.groupby("product_id")[amount_col].sum().idxmax()
            )

        return {
            "date":               date.today().isoformat(),
            "unique_buyers":      int(unique_buyers),
            "total_transactions": len(df),
            "total_revenue":      total_revenue,
            "avg_order_value":    avg_order_value,
            "top_brands":         [str(b) for b in top_brands],
            "top_product_id":     top_product_id,
            "hourly_sales":       hourly_sales,
            "data_available":     True,
        }

    except Exception as e:
        logger.error(f"Error parsing POS CSV: {e}")
        return _empty_summary()


def get_unique_buyer_count() -> int:
    return get_sales_summary().get("unique_buyers", 0)


def get_total_revenue() -> float:
    return get_sales_summary().get("total_revenue", 0.0)


def _empty_summary() -> dict:
    return {
        "date":               date.today().isoformat(),
        "unique_buyers":      0,
        "total_transactions": 0,
        "total_revenue":      0.0,
        "avg_order_value":    0.0,
        "top_brands":         [],
        "top_product_id":     None,
        "hourly_sales":       {},
        "data_available":     False,
    }