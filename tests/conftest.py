"""Shared test setup: make the project importable and build small hand-made data."""
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.data_loader import add_order_features, build_fulfillment, load_data  # noqa: E402


@pytest.fixture(scope="session")
def real_data():
    """The real CSVs, loaded once for all tests."""
    return load_data()


@pytest.fixture
def tiny_data():
    """Four orders small enough to compute every KPI by hand."""
    t = pd.Timestamp("2026-09-01 10:00")
    minutes = lambda m: t + pd.Timedelta(minutes=m)  # noqa: E731
    orders = add_order_features(pd.DataFrame({
        "order_id": ["O1", "O2", "O3", "O4"],
        "store_id": ["ST001", "ST001", "ST002", "ST002"],
        "order_time": [t] * 4,
        "item_count": [4, 10, 2, 3],
        "order_value": [100.0, 900.0, 150.0, 200.0],
        "promised_time": [minutes(30)] * 4,
        "actual_delivery_time": [minutes(55), minutes(35), minutes(25), minutes(50)],
        "status": ["Delivered_Late", "Delivered_Late", "Delivered_On_Time", "Cancelled"],
        "sla_breached": [1, 1, 0, 1],
        "delivery_delay_minutes": [25.0, 5.0, 0.0, 20.0],
    }))
    picking = pd.DataFrame({
        "order_id": ["O1", "O2"], "picker_id": ["P1", "P2"], "items_picked": [4, 8],
        "items_missing": [0, 2], "pick_duration_minutes": [32.0, 10.0],
    })
    delivery = pd.DataFrame({
        "order_id": ["O1", "O2"], "rider_id": ["R1", "R2"],
        "distance_km": [2.0, 4.0], "assignment_delay_minutes": [5.0, 19.0],
    })
    inventory = pd.DataFrame({
        "store_id": ["ST001", "ST001", "ST002", "ST002"], "sku_id": ["S1", "S2", "S3", "S4"],
        "system_stock": [20, 30, 17, 40], "physical_stock": [20, 18, 0, 41],
        "stockout": ["No", "No", "Yes", "No"], "stock_variance": [0, -12, -17, 1],
        "inventory_accuracy_pct": [100.0, 60.0, 0.0, 100.0],
    })
    workforce = pd.DataFrame({
        "employee_id": ["E1", "E2"], "role": ["Picker", "Packer"], "store_id": ["ST001", "ST002"],
        "shift": ["Morning", "Night"], "tasks_completed": [30, 50], "tasks_pending": [15, 5],
    })
    return {"orders": orders, "picking": picking, "delivery": delivery, "inventory": inventory,
            "workforce": workforce, "fulfillment": build_fulfillment(orders, picking, delivery)}
