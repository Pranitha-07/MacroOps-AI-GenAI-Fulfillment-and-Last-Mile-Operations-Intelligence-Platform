"""Exception Management: prioritised issues with a human approval workflow."""
import streamlit as st

import ui
from backend import exceptions

st.title("Exception Management")
ui.current_data()  # stops early if the filters match nothing
found = exceptions.with_status(ui.get_exceptions(*ui.filters()))
if found.empty:
    st.success("No exceptions for these filters.")
    st.stop()

# A message saved before the rerun, so the user still sees that their click worked.
if "flash" in st.session_state:
    st.success(st.session_state.pop("flash"))

counts = found["severity"].value_counts()
for column, level in zip(st.columns(3), exceptions.SEVERITY_ORDER):
    column.metric(f"{level} severity", f"{int(counts.get(level, 0)):,}", border=True)

a, b, c = st.columns(3)
kinds = a.multiselect("Type", sorted(found["type"].unique()))
levels = b.multiselect("Severity", list(exceptions.SEVERITY_ORDER), default=["High"])
statuses = c.multiselect("Status", exceptions.STATUS_FLOW)

view = found
# An empty selection means "no filter".
for name, chosen in (("type", kinds), ("severity", levels), ("status", statuses)):
    if chosen:
        view = view[view[name].isin(chosen)]

shown = view.head(200)  # a longer table is slow and nobody reads it
# Count what is really on screen, which can be fewer than 200.
st.caption(f"Showing {len(shown):,} of {len(view):,} exceptions.")
st.dataframe(shown.drop(columns="exception_id"), hide_index=True, width="stretch")

if not shown.empty:
    st.subheader("Act on one exception")
    chosen_id = st.selectbox("Exception", shown["exception_id"])
    row = shown[shown["exception_id"] == chosen_id].iloc[0]
    st.markdown(f"**{row['type']}** · {row['severity']} severity · store {row['store_id']} · "
                f"status **{row['status']}**")
    st.markdown(f"**Root cause:** {row['root_cause']}  \n**Recommended action:** {row['action']}")
    user = st.text_input("Your name (needed to approve or resolve)")
    note = st.text_area("Note / what was done (needed to resolve)")

    # Each button is enabled only when it is the next step for this exception.
    steps = [("Send for approval", "Open", "Recommended"),
             ("Approve", "Recommended", "Approved"),
             ("Resolve", "Approved", "Resolved")]
    for column, (label, needed, new_status) in zip(st.columns(3), steps):
        if column.button(label, disabled=row["status"] != needed, width="stretch"):
            try:
                exceptions.advance_status(chosen_id, new_status, user, note)
                st.session_state["flash"] = f"{chosen_id} is now {new_status}."
                st.rerun()
            except ValueError as error:
                st.error(str(error))

st.subheader("Action history")
log = exceptions.read_log()
if log.empty:
    st.caption("No actions recorded yet.")
else:
    st.dataframe(log.iloc[::-1], hide_index=True, width="stretch")

ui.how_it_works(
    "Six threshold rules in `backend/exceptions.py` create the list. Workflow: Open → Recommended → "
    "Approved → Resolved. The system only suggests; a person approves and records the resolution. "
    "Every step is appended to `data/exception_log.csv`."
)
