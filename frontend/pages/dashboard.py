"""Operations Dashboard: headline KPIs, daily trend and store ranking."""
import streamlit as st

import ui
from backend import kpi

st.title("Operations Dashboard")
data = ui.current_data()
k = kpi.compute_kpis(data)

# (label, formatted value) pairs, shown as a grid of cards.
cards = [
    ("Orders", f"{k['order_volume']:,}"),
    ("SLA breach rate", f"{k['sla_breach_rate']:.1f}%"),
    ("Avg delay (late orders)", f"{k['avg_delay_minutes']:.1f} min"),
    ("Avg pick duration", f"{k['avg_pick_duration']:.1f} min"),
    ("Picker productivity", f"{k['picker_items_per_hour']:.1f} items/h"),
    ("Missing-item rate", f"{k['missing_item_rate']:.2f}%"),
    ("Avg assignment delay", f"{k['avg_assignment_delay']:.1f} min"),
    ("Avg delivery distance", f"{k['avg_distance_km']:.2f} km"),
    ("Stockout rate", f"{k['stockout_rate']:.3f}%"),
    ("Inventory accuracy", f"{k['inventory_accuracy']:.1f}%"),
    ("Task completion", f"{k['task_completion_rate']:.1f}%"),
]
for first in range(0, len(cards), 4):
    for column, (label, value) in zip(st.columns(4), cards[first:first + 4]):
        column.metric(label, value, border=True)

trend = kpi.daily_trend(data)
left, right = st.columns(2)
# Two separate charts instead of one chart with two y-axes, which is easy to misread.
with left:
    ui.bar_chart(trend, "date", "orders", "Orders per day", {"date": "Date", "orders": "Orders"})
with right:
    ui.line_chart(trend, "date", "breach_rate", "SLA breach rate per day (%)",
                  {"date": "Date", "breach_rate": "Breach %"})

st.subheader("Store ranking (worst SLA breach rate first)")
ranking = kpi.store_ranking(data)
ui.bar_chart(ranking.head(10), "store_id", "breach_rate", "10 stores with the highest breach rate (%)",
             {"store_id": "Store", "breach_rate": "Breach %"}, horizontal=True)
st.dataframe(ranking.round(1), hide_index=True, width="stretch")

ui.how_it_works(
    "KPIs are computed with pandas in `backend/kpi.py`. Breach rate = late orders ÷ delivered orders "
    "(cancelled and failed orders are excluded). Average delay uses late orders only."
)
