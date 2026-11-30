"""AI Operations Copilot: chat over operations data and SOPs."""
import streamlit as st

import ui
from backend import copilot, llm

SUGGESTIONS = [
    "Which stores have the worst SLA breach rate?",
    "Why are orders late?",
    "Which stores are at risk?",
    "What is the procedure for an inventory discrepancy above 10 units?",
    "Which pickers are slowest?",
    "What are the escalation levels for an SLA breach?",
]


def show(answer):
    """Render one copilot answer with its evidence."""
    st.markdown(answer["text"])
    st.caption(f"Mode: {answer['mode']} · {answer['response_time']} s")
    with st.expander("Sources and numbers used"):
        for source in answer["sources"] or ["No source matched"]:
            st.markdown(f"- {source}")
        if answer["numbers"]:
            st.json(answer["numbers"])


st.title("AI Operations Copilot")
data = ui.current_data()
st.caption("Gemini rewording is ON." if llm.available() else "Rule-based mode (no GEMINI_API_KEY set).")

history = st.session_state.setdefault("chat", [])
asked = None
columns = st.columns(3)
for i, suggestion in enumerate(SUGGESTIONS):
    if columns[i % 3].button(suggestion, key=f"suggestion{i}", width="stretch"):
        asked = suggestion
asked = st.chat_input("Ask about operations or SOPs") or asked

if asked:
    history.append((asked, copilot.ask(asked, data)))

for question, answer in history:
    st.chat_message("user").write(question)
    with st.chat_message("assistant"):
        show(answer)

ui.how_it_works(
    "Your question is matched to an intent with keyword patterns. Data questions run pandas functions on "
    "the filtered data; procedure questions search the SOP files with TF-IDF. Answers reflect the sidebar "
    "filters at the time you asked. The copilot does not remember earlier questions."
)
