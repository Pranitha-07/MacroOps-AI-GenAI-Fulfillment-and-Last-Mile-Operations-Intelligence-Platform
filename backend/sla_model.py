"""Predict whether an order will breach its SLA.

Why it exists: managers want a warning BEFORE the breach, not a report after it.
Two models:
  - "pre_order": only what is known when the order is placed.
  - "in_flight": also picking and rider data, known while the order is being fulfilled.
Run `python -m backend.sla_model` to train.
"""
import json

import joblib
import pandas as pd
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import precision_score, recall_score, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from backend.data_loader import ROOT, load_data

MODEL_DIR = ROOT / "models"
MODEL_PATH = MODEL_DIR / "sla_models.joblib"
METRICS_PATH = MODEL_DIR / "metrics.json"

PRE_ORDER = ["hour", "weekday", "item_count", "order_value", "promised_minutes",
             "store_load_last_hour", "store_stockout_rate", "store_pending_tasks"]
IN_FLIGHT = PRE_ORDER + ["pick_duration_minutes", "items_missing", "assignment_delay_minutes", "distance_km"]
FEATURE_SETS = {"pre_order": PRE_ORDER, "in_flight": IN_FLIGHT}
# Known only AFTER delivery, so using them would be cheating (target leakage).
LEAKY = ["sla_breached", "delivery_delay_minutes", "actual_delivery_time", "status", "delivery_time"]


def store_load_last_hour(orders):
    """For each order: how many OTHER orders the same store got in the previous 60 minutes."""
    ordered = orders.sort_values(["store_id", "order_time"])
    # A rolling window looks only backwards, so no future information is used.
    counts = ordered.set_index("order_time").groupby("store_id")["item_count"].rolling("60min").count()
    return pd.Series(counts.to_numpy() - 1, index=ordered.index).reindex(orders.index)


def store_context(data):
    """Per-store stockout rate and average pending tasks (both are snapshots in this dataset)."""
    inventory, workforce = data["inventory"], data["workforce"]
    return pd.DataFrame({
        "store_stockout_rate": (inventory["stockout"] == "Yes").groupby(inventory["store_id"]).mean(),
        "store_pending_tasks": workforce.groupby("store_id")["tasks_pending"].mean(),
    })


def build_features(data):
    """One row per order with every model feature plus the target."""
    df = data["orders"].copy()
    df["store_load_last_hour"] = store_load_last_hour(df)
    df = df.join(store_context(data), on="store_id")
    df = df.merge(data["picking"][["order_id", "pick_duration_minutes", "items_missing"]],
                  on="order_id", how="left")
    return df.merge(data["delivery"][["order_id", "assignment_delay_minutes", "distance_km"]],
                    on="order_id", how="left")


def evaluate(model, X_test, y_test, threshold):
    """Score a fitted model on unseen orders."""
    proba = model.predict_proba(X_test)[:, 1]
    flagged = (proba >= threshold).astype(int)
    return {
        "roc_auc": round(float(roc_auc_score(y_test, proba)), 3),
        "precision": round(float(precision_score(y_test, flagged, zero_division=0)), 3),
        "recall": round(float(recall_score(y_test, flagged, zero_division=0)), 3),
        # Share of truly on-time orders the model correctly left unflagged.
        "specificity": round(float(recall_score(y_test, flagged, pos_label=0, zero_division=0)), 3),
    }


def train_one(df, features):
    """Train baseline, logistic regression and random forest; keep the best by ROC-AUC."""
    df = df[df["is_delivered"]].dropna(subset=features).sort_values("order_time")
    # Time-based split: train on the first 80% of days, test on the latest 20%, like real use.
    cut = int(len(df) * 0.8)
    train, test = df.iloc[:cut], df.iloc[cut:]
    X_train, y_train = train[features], train["sla_breached"]
    X_test, y_test = test[features], test["sla_breached"]
    # About 90% of orders breach, so 0.5 would flag everything. Flag above the average rate instead.
    threshold = float(y_train.mean())
    candidates = {
        "baseline": DummyClassifier(strategy="prior"),
        "logistic_regression": make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000)),
        # Shallow trees with large leaves: less overfitting and a small saved file.
        "random_forest": RandomForestClassifier(n_estimators=100, max_depth=8, min_samples_leaf=50,
                                                random_state=42, n_jobs=-1),
    }
    scores = {}
    for name, model in candidates.items():
        model.fit(X_train, y_train)
        scores[name] = evaluate(model, X_test, y_test, threshold)
    best = max(("logistic_regression", "random_forest"), key=lambda n: scores[n]["roc_auc"])
    forest = candidates["random_forest"]
    importances = dict(sorted(zip(features, forest.feature_importances_.round(3).tolist()),
                              key=lambda item: -item[1]))
    bundle = {"model": candidates[best], "name": best, "features": features, "threshold": threshold,
              "medians": X_train.median().to_dict()}
    report = {"chosen": best, "threshold": round(threshold, 3), "train_rows": len(train),
              "test_rows": len(test), "test_start": str(test["order_time"].min()),
              "test_breach_rate": round(float(y_test.mean()), 3), "scores": scores,
              "feature_importances": importances}
    return bundle, report


def train(save=True):
    """Train both models and save them with their metrics."""
    df = build_features(load_data())
    bundles, reports = {}, {}
    for key, features in FEATURE_SETS.items():
        bundles[key], reports[key] = train_one(df, features)
    if save:
        MODEL_DIR.mkdir(exist_ok=True)
        joblib.dump(bundles, MODEL_PATH, compress=3)
        METRICS_PATH.write_text(json.dumps(reports, indent=2))
    return bundles, reports


def load_models():
    """Load saved models; retrain if missing or saved by an incompatible library version."""
    try:
        bundles = joblib.load(MODEL_PATH)
        return bundles, json.loads(METRICS_PATH.read_text())
    except Exception:
        return train()


def predict_proba(bundle, rows):
    """Breach probability for each row."""
    return bundle["model"].predict_proba(rows[bundle["features"]])[:, 1]


def explain(bundle, row):
    """Top factors for ONE order.

    For each feature: replace it with the typical (median) value and see how much the risk changes.
    A positive effect means this value pushes the risk up.
    """
    base = predict_proba(bundle, pd.DataFrame([row]))[0]
    effects = []
    for feature in bundle["features"]:
        typical = dict(row, **{feature: bundle["medians"][feature]})
        change = base - predict_proba(bundle, pd.DataFrame([typical]))[0]
        effects.append({"feature": feature, "value": row[feature], "effect": float(change)})
    effects.sort(key=lambda e: -abs(e["effect"]))
    return float(base), effects


def top_risk(bundle, features_df, n=50):
    """Highest-risk orders among those given."""
    rows = features_df.dropna(subset=bundle["features"])
    if rows.empty:
        return rows.assign(risk=[])
    return rows.assign(risk=predict_proba(bundle, rows)).nlargest(n, "risk")


if __name__ == "__main__":
    print(json.dumps(train()[1], indent=1))
