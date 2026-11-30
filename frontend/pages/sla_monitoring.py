"""SLA Monitoring: where and when orders are late."""
import streamlit as st

import ui
from backend import kpi
from backend.copilot import WEEKDAYS

st.title("SLA Monitoring")
data = ui.current_data()

hourly = kpi.breach_rate_by(data, "hour")
daily = kpi.breach_rate_by(data, "weekday")
daily["day"] = daily["weekday"].map(lambda d: WEEKDAYS[d])

left, right = st.columns(2)
with left:
    ui.line_chart(hourly, "hour", "breach_rate", "Breach rate by order hour (%)",
                  {"hour": "Hour", "breach_rate": "Breach %"})
with right:
    ui.line_chart(daily, "day", "breach_rate", "Breach rate by weekday (%)",
                  {"day": "Day", "breach_rate": "Breach %"})

st.subheader("Breach rate by store")
st.dataframe(kpi.store_ranking(data).round(1), hide_index=True, width="stretch")

st.subheader("Late orders")
min_delay = st.slider("Minimum delay (minutes)", 0, 30, 10)
orders = kpi.delivered(data["orders"])
late = orders[(orders["sla_breached"] == 1) & (orders["delivery_delay_minutes"] >= min_delay)]
shown = late.nlargest(500, "delivery_delay_minutes")  # keep the table small and fast
# Count what is really on screen, which can be fewer than 500.
st.caption(f"Showing {len(shown):,} of {len(late):,} late orders (longest delay first).")
columns = ["order_id", "store_id", "order_time", "promised_time", "actual_delivery_time",
           "delivery_delay_minutes", "item_count", "order_value"]
st.dataframe(shown[columns], hide_index=True, width="stretch")

st.subheader("What is more common in late orders?")
if data["fulfillment"].empty:
    st.info("No picking/delivery records for these filters.")
else:
    st.dataframe(kpi.root_cause_summary(data).round(1), hide_index=True, width="stretch")

ui.how_it_works(
    "Rates are grouped by the time the order was placed. The last table uses only orders that have "
    "picking and delivery records, and shows association, not proof of cause. The rate charts do not "
    "start at zero, so check the axis: differences between hours are small."
)
