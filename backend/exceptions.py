"""Rule-based exception engine and human-approval workflow.

Why it exists: managers need a short, prioritised to-do list, not raw tables.
Rules are plain thresholds so anyone can read, question and change them.
Workflow: Open -> Recommended -> Approved -> Resolved (every step is logged to a CSV).
"""
from datetime import datetime

import numpy as np
import pandas as pd

from backend.data_loader import DATA_DIR

LOG_PATH = DATA_DIR / "exception_log.csv"
LOG_COLUMNS = ["exception_id", "status", "user", "note", "timestamp"]
STATUS_FLOW = ["Open", "Recommended", "Approved", "Resolved"]
SEVERITY_ORDER = {"High": 0, "Medium": 1, "Low": 2}
COLUMNS = ["exception_id", "type", "severity", "store_id", "entity", "metric", "root_cause", "action"]

# Thresholds: (flag above, Medium above, High above). Picked near the 90th/95th/99th percentiles.
LONG_PICK = (20, 25, 30)          # minutes
ASSIGN_DELAY = (12, 15, 18)       # minutes
SLA_DELAY = (0, 10, 20)           # minutes late
STOCK_VARIANCE = (10, 13, 15)     # units, absolute
PENDING_TASKS = (9, 11, 13)       # tasks per employee record


def severity(values, limits):
    """Turn numbers into High / Medium / Low using the rule's thresholds."""
    return np.select([values > limits[2], values > limits[1]], ["High", "Medium"], default="Low")


def make_frame(rows, kind, entity, metric, root_cause, action, limits):
    """Build exception rows in one standard shape for every rule."""
    out = pd.DataFrame({
        "type": kind,
        "severity": severity(metric, limits),
        "store_id": rows["store_id"].to_numpy(),
        "entity": entity.to_numpy(),
        "metric": metric.to_numpy().round(1),
        "root_cause": root_cause,
        "action": action,
    })
    # The id is built from rule + entity, so the same problem gets the same id on every run.
    out["exception_id"] = out["type"].str.replace(" ", "_") + "|" + out["entity"].astype(str)
    return out[COLUMNS]


def sla_breaches(data):
    """Late delivered orders, with the most likely cause taken from picking/delivery data."""
    o = data["orders"]
    rows = o[o["is_delivered"] & (o["sla_breached"] == 1)]
    rows = rows.merge(data["picking"][["order_id", "pick_duration_minutes", "items_missing"]],
                      on="order_id", how="left")
    rows = rows.merge(data["delivery"][["order_id", "assignment_delay_minutes", "distance_km"]],
                      on="order_id", how="left")
    # np.select takes the FIRST true condition, so the order here is the priority order.
    conditions = [
        rows["pick_duration_minutes"] > 18,
        rows["assignment_delay_minutes"] > 12,
        rows["items_missing"] > 0,
        rows["distance_km"] > 6,
        rows["pick_duration_minutes"].isna(),
    ]
    causes = ["Slow picking", "Rider allocation delay", "Missing items during picking",
              "Long delivery distance", "No picking/delivery trace for this order"]
    actions = [
        "Reassign pickers to this store's peak hour; follow the delayed picking SOP.",
        "Request extra riders for the zone; follow the rider allocation SOP.",
        "Run a cycle count for the missing SKUs and offer the customer a substitute.",
        "Review the delivery radius and batching for long-distance orders.",
        "Pull the order trace manually and follow the SLA breach escalation SOP.",
    ]
    cause = np.select(conditions, causes, default="No single threshold breached (combined delays)")
    action = np.select(conditions, actions, default="Follow the SLA breach escalation SOP.")
    return make_frame(rows, "SLA Breach", rows["order_id"], rows["delivery_delay_minutes"],
                      cause, action, SLA_DELAY)


def long_picks(data):
    """Orders whose picking took too long."""
    rows = data["picking"][data["picking"]["pick_duration_minutes"] > LONG_PICK[0]]
    rows = rows.merge(data["orders"][["order_id", "store_id"]], on="order_id")
    cause = np.where(rows["items_missing"] > 0, "Items not found on shelf",
                     np.where(rows["items_picked"] >= 8, "Large basket", "Slow picking for a normal basket"))
    return make_frame(rows, "Long Pick Duration", rows["order_id"], rows["pick_duration_minutes"], cause,
                      "Supervisor to check picker support and shelf layout (delayed picking SOP).", LONG_PICK)


def assignment_delays(data):
    """Orders that waited too long for a rider."""
    rows = data["delivery"][data["delivery"]["assignment_delay_minutes"] > ASSIGN_DELAY[0]]
    rows = rows.merge(data["orders"][["order_id", "store_id"]], on="order_id")
    return make_frame(rows, "Assignment Delay", rows["order_id"], rows["assignment_delay_minutes"],
                      "Rider supply lower than order demand",
                      "Call standby riders and review the zone's rider roster (rider allocation SOP).",
                      ASSIGN_DELAY)


def stockouts(data):
    """SKUs flagged as out of stock. Always High: the item cannot be sold at all."""
    rows = data["inventory"][data["inventory"]["stockout"] == "Yes"]
    out = make_frame(rows, "Stockout", rows["store_id"] + "/" + rows["sku_id"], rows["system_stock"],
                     "System shows stock but shelf is empty",
                     "Mark SKU unavailable, raise urgent replenishment (stockout SOP).", (0, 0, 0))
    out["severity"] = "High"
    return out


def stock_variances(data):
    """SKUs where physical and system stock differ by more than 10 units."""
    inv = data["inventory"]
    rows = inv[(inv["stock_variance"].abs() > STOCK_VARIANCE[0]) & (inv["stockout"] != "Yes")]
    cause = np.where(rows["stock_variance"] < 0, "Shortage: shrinkage, mis-picks or unrecorded damage",
                     "Surplus: inward stock not recorded in the system")
    return make_frame(rows, "Stock Variance", rows["store_id"] + "/" + rows["sku_id"],
                      rows["stock_variance"].abs(), cause,
                      "Recount, then escalate as per the inventory discrepancy SOP.", STOCK_VARIANCE)


def pending_tasks(data):
    """Employees with a large backlog of pending tasks."""
    rows = data["workforce"][data["workforce"]["tasks_pending"] > PENDING_TASKS[0]]
    entity = rows["store_id"] + "/" + rows["employee_id"] + "/" + rows["shift"]
    return make_frame(rows, "High Pending Tasks", entity, rows["tasks_pending"],
                      "Workload higher than staffed capacity",
                      "Redistribute tasks within the shift (workforce shortage SOP).", PENDING_TASKS)


def detect_exceptions(data):
    """Run every rule and return one list, most severe first."""
    rules = [sla_breaches, long_picks, assignment_delays, stockouts, stock_variances, pending_tasks]
    out = pd.concat([rule(data) for rule in rules], ignore_index=True)
    # One employee can have several identical workforce rows; keep one exception per id.
    out = out.drop_duplicates("exception_id")
    out["rank"] = out["severity"].map(SEVERITY_ORDER)
    return out.sort_values(["rank", "metric"], ascending=[True, False]).drop(columns="rank")


def read_log(path=LOG_PATH):
    """Full history of workflow actions (empty if nothing has been actioned yet)."""
    if not path.exists():
        return pd.DataFrame(columns=LOG_COLUMNS)
    return pd.read_csv(path, dtype=str).fillna("")


def current_status(exception_id, path=LOG_PATH):
    """Latest logged status; anything never touched is Open."""
    history = read_log(path)
    history = history[history["exception_id"] == exception_id]
    return history["status"].iloc[-1] if len(history) else "Open"


def with_status(exceptions, path=LOG_PATH):
    """Attach the current status to a table of exceptions."""
    latest = read_log(path).drop_duplicates("exception_id", keep="last").set_index("exception_id")["status"]
    return exceptions.assign(status=exceptions["exception_id"].map(latest).fillna("Open"))


def advance_status(exception_id, new_status, user, note="", path=LOG_PATH):
    """Move an exception exactly one step forward and record who did it and why."""
    now = current_status(exception_id, path)
    step = STATUS_FLOW.index(now) + 1
    # Skipping steps is blocked so nothing gets resolved without a human approval first.
    if step >= len(STATUS_FLOW) or new_status != STATUS_FLOW[step]:
        raise ValueError(f"Cannot move from {now} to {new_status}")
    if new_status in ("Approved", "Resolved") and not user.strip():
        raise ValueError("A person's name is required to approve or resolve")
    if new_status == "Resolved" and not note.strip():
        raise ValueError("Record what was done before resolving")
    row = pd.DataFrame([{"exception_id": exception_id, "status": new_status, "user": user.strip(),
                         "note": note.strip(), "timestamp": datetime.now().isoformat(timespec="seconds")}])
    # Append only: old rows are never edited, which gives an audit trail.
    row.to_csv(path, mode="a", header=not path.exists(), index=False)
