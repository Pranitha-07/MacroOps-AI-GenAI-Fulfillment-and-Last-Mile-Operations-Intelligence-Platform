"""KPI calculations.

Why it exists: the dashboard, copilot and tests must all use the same definition of each metric.
Every function takes the `data` dict (already filtered if needed) and returns plain numbers or tables.
"""
import pandas as pd


def safe_div(a, b):
    """Divide, but return 0 instead of crashing when there is nothing to divide by."""
    return float(a) / float(b) if b else 0.0


def safe_mean(series):
    """Mean of a column, 0 if the filter left no rows."""
    return float(series.mean()) if len(series) else 0.0


def delivered(orders):
    """Only delivered orders can be judged against the SLA."""
    return orders[orders["is_delivered"]]


def compute_kpis(data):
    """All headline KPIs in one dict. Rates are percentages (0-100)."""
    orders, picking, delivery = data["orders"], data["picking"], data["delivery"]
    inventory, workforce = data["inventory"], data["workforce"]
    done = delivered(orders)
    late = done[done["sla_breached"] == 1]
    tasks_done = workforce["tasks_completed"].sum()
    tasks_all = tasks_done + workforce["tasks_pending"].sum()
    return {
        "order_volume": int(len(orders)),
        "sla_breach_rate": 100 * safe_mean(done["sla_breached"]),
        # Average over LATE orders only, so on-time zeros do not hide how late the late ones are.
        "avg_delay_minutes": safe_mean(late["delivery_delay_minutes"]),
        "avg_pick_duration": safe_mean(picking["pick_duration_minutes"]),
        # Items per picking hour = total items / total hours spent picking.
        "picker_items_per_hour": safe_div(picking["items_picked"].sum(),
                                          picking["pick_duration_minutes"].sum() / 60),
        "missing_item_rate": 100 * safe_div(picking["items_missing"].sum(),
                                            picking["items_picked"].sum() + picking["items_missing"].sum()),
        "avg_assignment_delay": safe_mean(delivery["assignment_delay_minutes"]),
        "avg_distance_km": safe_mean(delivery["distance_km"]),
        "stockout_rate": 100 * safe_mean(inventory["stockout"] == "Yes"),
        "inventory_accuracy": safe_mean(inventory["inventory_accuracy_pct"]),
        "task_completion_rate": 100 * safe_div(tasks_done, tasks_all),
    }


def breach_rate_by(data, column):
    """SLA breach rate and order count grouped by a column such as store_id, hour or weekday."""
    out = (delivered(data["orders"]).groupby(column)
           .agg(orders=("order_id", "count"), breaches=("sla_breached", "sum")).reset_index())
    out["breach_rate"] = 100 * out["breaches"] / out["orders"]
    return out


def daily_trend(data):
    """Orders and breach rate per day."""
    return breach_rate_by(data, "date")


def store_ranking(data):
    """Stores ordered from worst to best breach rate."""
    return breach_rate_by(data, "store_id").sort_values(["breach_rate", "orders"], ascending=False)


def picker_productivity(data, min_picks=10):
    """Items per hour for each picker. Pickers with very few picks are ignored (too noisy to rank)."""
    out = (data["picking"].groupby("picker_id")
           .agg(picks=("order_id", "count"), items=("items_picked", "sum"),
                minutes=("pick_duration_minutes", "sum")).reset_index())
    out = out[(out["picks"] >= min_picks) & (out["minutes"] > 0)]
    out["items_per_hour"] = out["items"] / (out["minutes"] / 60)
    return out.sort_values("items_per_hour", ascending=False)


def inventory_by_store(data):
    """Stockouts, big variances and accuracy per store."""
    inv = data["inventory"].assign(
        is_stockout=data["inventory"]["stockout"] == "Yes",
        big_variance=data["inventory"]["stock_variance"].abs() > 10,
    )
    return (inv.groupby("store_id")
            .agg(skus=("sku_id", "count"), stockouts=("is_stockout", "sum"),
                 big_variances=("big_variance", "sum"), accuracy=("inventory_accuracy_pct", "mean"))
            .reset_index())


def workforce_by_store(data):
    """Pending and completed tasks per store."""
    out = (data["workforce"].groupby("store_id")
           .agg(completed=("tasks_completed", "sum"), pending=("tasks_pending", "sum")).reset_index())
    out["completion_rate"] = 100 * out["completed"] / (out["completed"] + out["pending"])
    return out.sort_values("pending", ascending=False)


def root_cause_summary(data):
    """For breached orders with a full trace, how often was each operational problem present?

    This is co-occurrence, not proof of cause. Each share is also given for on-time orders to compare.
    """
    f = delivered(data["fulfillment"])
    flags = {
        "Slow picking (> 18 min)": f["pick_duration_minutes"] > 18,
        "Rider allocation delay (> 12 min)": f["assignment_delay_minutes"] > 12,
        "Missing items": f["items_missing"] > 0,
        "Long distance (> 6 km)": f["distance_km"] > 6,
        "Large order (8+ items)": f["item_count"] >= 8,
    }
    breached = f["sla_breached"] == 1
    rows = [{"cause": name,
             "pct_of_late_orders": 100 * safe_mean(flag[breached]),
             "pct_of_on_time_orders": 100 * safe_mean(flag[~breached])}
            for name, flag in flags.items()]
    out = pd.DataFrame(rows)
    out["difference"] = out["pct_of_late_orders"] - out["pct_of_on_time_orders"]
    # Sort by the gap: a factor common in BOTH groups does not explain lateness.
    return out.sort_values("difference", ascending=False).reset_index(drop=True)
