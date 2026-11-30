"""Frontline Assistant: an associate's pending tasks and quick SOP help."""
import streamlit as st

import ui
from backend import copilot, rag

# Which SOPs each role is most likely to need.
ROLE_SOPS = {
    "Picker": ["delayed_picking.md", "missing_items.md"],
    "Packer": ["missing_items.md", "order_cancellation.md"],
    "Rider Coordinator": ["rider_allocation_delay.md", "failed_delivery.md"],
    "Store Associate": ["stockout_handling.md", "inventory_discrepancy.md"],
    "Supervisor": ["workforce_shortage.md", "sla_breach_escalation.md"],
}

st.title("Frontline Assistant")
workforce = ui.all_data()["workforce"]
a, b = st.columns(2)
store = a.selectbox("Your store", sorted(workforce["store_id"].unique()))
role = b.selectbox("Your role", list(ROLE_SOPS))

team = workforce[(workforce["store_id"] == store) & (workforce["role"] == role)]
st.subheader("Pending tasks")
if team.empty:
    st.info("No records for this role at this store.")
else:
    x, y = st.columns(2)
    x.metric("Pending tasks", int(team["tasks_pending"].sum()), border=True)
    y.metric("Completed tasks", int(team["tasks_completed"].sum()), border=True)
    st.dataframe(team.sort_values("tasks_pending", ascending=False)
                 [["employee_id", "shift", "tasks_pending", "tasks_completed"]],
                 hide_index=True, width="stretch")

st.subheader("Ask about a procedure")
question = st.text_input("Example: What do I do if an item cannot be found?")
if question:
    answer = copilot.sop_answer(question)
    st.markdown(answer["text"])
    for source in answer["sources"]:
        st.caption(source)

st.subheader(f"SOPs for {role}")
for name in ROLE_SOPS[role]:
    text = (rag.SOP_DIR / name).read_text(encoding="utf-8")
    with st.expander(text.splitlines()[0].lstrip("# ")):
        st.markdown(text)

ui.how_it_works(
    "Tasks come from the workforce snapshot. Procedure answers are the best matching SOP section "
    "(TF-IDF search), shown word for word with the source file. The sidebar filters do not apply here."
)
