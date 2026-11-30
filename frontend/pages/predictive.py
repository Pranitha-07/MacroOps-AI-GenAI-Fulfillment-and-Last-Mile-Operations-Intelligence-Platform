"""Predictive Intelligence: SLA breach risk for a new or running order."""
import pandas as pd
import streamlit as st

import ui
from backend import sla_model
from backend.copilot import WEEKDAYS

st.title("Predictive Intelligence")
bundles, report = ui.get_models()

stage = st.radio("When are you predicting?", ["At order time", "During fulfilment"], horizontal=True)
key = "pre_order" if stage == "At order time" else "in_flight"
bundle, scores = bundles[key], report[key]["scores"][report[key]["chosen"]]
st.warning(f"This model is weak (ROC-AUC {scores['roc_auc']:.2f}; 0.50 is a coin toss). "
           "Treat the result as a hint, not a decision.")

context = sla_model.store_context(ui.all_data())

with st.form("risk"):
    a, b, c = st.columns(3)
    store = a.selectbox("Store", context.index)
    hour = b.slider("Order hour", 0, 23, 19)
    weekday = c.selectbox("Weekday", range(7), format_func=lambda d: WEEKDAYS[d])
    item_count = a.number_input("Items", 1, 30, 5)
    order_value = b.number_input("Order value", 50.0, 5000.0, 550.0, step=50.0)
    promised = c.number_input("Promised delivery (minutes)", 15.0, 60.0, 30.0)
    load = a.number_input("Other orders at this store in the last hour", 0, 50, 1)
    live = {}
    if key == "in_flight":
        live["pick_duration_minutes"] = b.number_input("Pick duration (min)", 0.0, 60.0, 13.0)
        live["items_missing"] = c.number_input("Items missing", 0, 10, 0)
        live["assignment_delay_minutes"] = a.number_input("Rider assignment delay (min)", 0.0, 40.0, 8.0)
        live["distance_km"] = b.number_input("Delivery distance (km)", 0.5, 20.0, 3.0)
    submitted = st.form_submit_button("Estimate risk")

if submitted:
    row = {"hour": hour, "weekday": weekday, "item_count": item_count, "order_value": order_value,
           "promised_minutes": promised, "store_load_last_hour": load,
           **context.loc[store].to_dict(), **live}
    risk, factors = sla_model.explain(bundle, row)
    average = bundle["threshold"]
    left, right = st.columns(2)
    # Change vs average matters more than the raw number, because most orders breach anyway.
    left.metric("Breach probability", f"{risk:.1%}", f"{100 * (risk - average):+.1f} points vs average",
                delta_color="inverse", border=True)
    right.metric("Verdict", "Above average risk" if risk >= average else "Below average risk", border=True)
    table = pd.DataFrame(factors[:5])
    table["effect (points)"] = (100 * table.pop("effect")).round(1)
    st.markdown("**Top factors** (positive = raises risk compared with a typical value)")
    st.dataframe(table.round(2), hide_index=True, width="stretch")

st.subheader("Highest-risk recent orders")
features = ui.get_features()
start, end, stores = ui.filters()
# Only orders the model never trained on, within the sidebar filters.
recent = features[(features["order_time"] >= pd.Timestamp(report[key]["test_start"]))
                  & features["date"].between(pd.Timestamp(start), pd.Timestamp(end)) & features["is_delivered"]]
if stores:
    recent = recent[recent["store_id"].isin(stores)]
risky = sla_model.top_risk(bundle, recent)
if risky.empty:
    st.info(f"No test-period orders (from {report[key]['test_start'][:10]}) match the filters.")
else:
    columns = ["order_id", "store_id", "order_time", "item_count", "promised_minutes", "risk", "sla_breached"]
    st.dataframe(risky[columns].round({"risk": 3}), hide_index=True, width="stretch")
    st.caption("`sla_breached` is what actually happened, shown only to check the model.")

with st.expander("Model report"):
    st.dataframe(pd.DataFrame(report[key]["scores"]).T, width="stretch")
    importances = pd.DataFrame(list(report[key]["feature_importances"].items()),
                               columns=["feature", "importance"])
    ui.bar_chart(importances, "feature", "importance", "Random forest feature importance", horizontal=True)

ui.how_it_works(
    "A scikit-learn model trained on the first 80% of orders by time and tested on the rest. It never sees "
    "delivery time, delay or status (that would be leakage). Factors are found by replacing one input at a "
    "time with its typical value."
)
