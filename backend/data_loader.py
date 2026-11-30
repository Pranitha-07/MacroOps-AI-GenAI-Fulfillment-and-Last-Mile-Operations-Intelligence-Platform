"""Load, clean and join the five CSV files.

Why it exists: every other module needs the same clean data, so cleaning rules live in ONE place.
"""
from functools import lru_cache
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"

# Primary key of each table: used to drop duplicate records.
KEYS = {
    "orders": ["order_id"],
    "picking": ["order_id"],
    "delivery": ["order_id"],
    "inventory": ["store_id", "sku_id"],
    "workforce": ["employee_id", "store_id", "shift", "role", "tasks_completed", "tasks_pending"],
}
DATE_COLUMNS = {
    "orders": ["order_time", "promised_time", "actual_delivery_time"],
    "picking": ["pick_start", "pick_end"],
    "delivery": ["assignment_time", "pickup_time", "delivery_time"],
}
# Orders with these statuses were never delivered, so "late or on time" has no meaning for them.
NOT_DELIVERED = ["Cancelled", "Failed"]


def load_table(name):
    """Read one CSV, parse its dates and remove duplicate keys."""
    df = pd.read_csv(DATA_DIR / f"{name}.csv")
    for col in DATE_COLUMNS.get(name, []):
        # format="mixed" because some timestamps have nanoseconds and some do not.
        df[col] = pd.to_datetime(df[col], format="mixed", errors="coerce")
    return clean_table(df, name)


def clean_table(df, name):
    """Apply the cleaning rules (kept separate from reading so tests can pass small frames)."""
    df = df.drop_duplicates(subset=KEYS[name])
    # A row without its key columns cannot be linked to anything, so drop it.
    df = df.dropna(subset=KEYS[name])
    # Negative counts, minutes or distances are physically impossible: clip them to zero.
    non_negative = [c for c in df.select_dtypes("number").columns if c != "stock_variance"]
    df[non_negative] = df[non_negative].clip(lower=0)
    return df.reset_index(drop=True)


def add_order_features(orders):
    """Add the time columns that KPIs, charts and the model all reuse."""
    orders = orders.copy()
    orders["date"] = orders["order_time"].dt.normalize()
    orders["hour"] = orders["order_time"].dt.hour
    orders["weekday"] = orders["order_time"].dt.dayofweek  # Monday = 0
    orders["promised_minutes"] = (orders["promised_time"] - orders["order_time"]).dt.total_seconds() / 60
    orders["is_delivered"] = ~orders["status"].isin(NOT_DELIVERED)
    return orders


@lru_cache(maxsize=1)
def load_data():
    """Return a dict of clean tables plus the joined 'fulfillment' table. Cached: reads disk once."""
    data = {name: load_table(name) for name in KEYS}
    data["orders"] = add_order_features(data["orders"])
    data["fulfillment"] = build_fulfillment(data["orders"], data["picking"], data["delivery"])
    return data


def build_fulfillment(orders, picking, delivery):
    """One row per order that has BOTH a picking and a delivery record."""
    return orders.merge(picking, on="order_id").merge(delivery, on="order_id")


def filter_data(data, start=None, end=None, stores=None):
    """Apply date and store filters to every table.

    Inventory and workforce have no date column (they are snapshots), so only the store filter applies.
    """
    orders = data["orders"]
    if start is not None:
        orders = orders[orders["date"] >= pd.Timestamp(start)]
    if end is not None:
        orders = orders[orders["date"] <= pd.Timestamp(end)]
    inventory, workforce = data["inventory"], data["workforce"]
    if stores:
        orders = orders[orders["store_id"].isin(stores)]
        inventory = inventory[inventory["store_id"].isin(stores)]
        workforce = workforce[workforce["store_id"].isin(stores)]
    # Picking and delivery follow the filtered orders through order_id.
    picking = data["picking"][data["picking"]["order_id"].isin(orders["order_id"])]
    delivery = data["delivery"][data["delivery"]["order_id"].isin(orders["order_id"])]
    return {
        "orders": orders,
        "picking": picking,
        "delivery": delivery,
        "inventory": inventory,
        "workforce": workforce,
        "fulfillment": build_fulfillment(orders, picking, delivery),
    }
