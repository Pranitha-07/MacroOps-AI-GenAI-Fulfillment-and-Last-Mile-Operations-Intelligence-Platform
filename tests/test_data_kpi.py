"""Data loading, cleaning, filtering and KPI values."""
import pandas as pd
import pytest

from backend import kpi
from backend.data_loader import clean_table, filter_data


def test_real_data_loads(real_data):
    assert len(real_data["orders"]) == 100_000
    assert real_data["orders"]["order_id"].is_unique
    assert pd.api.types.is_datetime64_any_dtype(real_data["orders"]["actual_delivery_time"])
    assert real_data["orders"]["actual_delivery_time"].notna().all()
    assert len(real_data["fulfillment"]) == 25_000


def test_cleaning_removes_duplicates_and_negatives():
    dirty = pd.DataFrame({"order_id": ["O1", "O1", None, "O2"], "distance_km": [-1.0, 2.0, 3.0, 4.0]})
    clean = clean_table(dirty, "delivery")
    assert clean["order_id"].tolist() == ["O1", "O2"]
    assert clean["distance_km"].tolist() == [0.0, 4.0]


def test_kpis_match_hand_calculation(tiny_data):
    k = kpi.compute_kpis(tiny_data)
    assert k["order_volume"] == 4
    assert k["sla_breach_rate"] == pytest.approx(200 / 3)  # 2 late of 3 delivered
    assert k["avg_delay_minutes"] == pytest.approx(15.0)   # (25 + 5) / 2
    assert k["avg_pick_duration"] == pytest.approx(21.0)
    assert k["picker_items_per_hour"] == pytest.approx(12 / (42 / 60))
    assert k["missing_item_rate"] == pytest.approx(100 * 2 / 14)
    assert k["avg_assignment_delay"] == pytest.approx(12.0)
    assert k["avg_distance_km"] == pytest.approx(3.0)
    assert k["stockout_rate"] == pytest.approx(25.0)
    assert k["inventory_accuracy"] == pytest.approx(65.0)
    assert k["task_completion_rate"] == pytest.approx(80.0)  # 80 done of 100


def test_store_filter(tiny_data):
    one = filter_data(tiny_data, stores=["ST002"])
    assert len(one["orders"]) == 2
    assert one["picking"].empty
    assert kpi.compute_kpis(one)["avg_pick_duration"] == 0.0  # no crash on empty tables


def test_date_filter_outside_range(tiny_data):
    assert filter_data(tiny_data, start="2026-10-01")["orders"].empty


def test_store_ranking_worst_first(tiny_data):
    assert kpi.store_ranking(tiny_data)["store_id"].tolist() == ["ST001", "ST002"]
