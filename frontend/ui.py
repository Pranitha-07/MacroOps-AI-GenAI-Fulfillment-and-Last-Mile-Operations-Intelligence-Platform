"""Shared UI helpers: cached data, sidebar filters, charts and the explainer box.

Why it exists: so the six pages stay short and look the same.
"""
import plotly.express as px
import streamlit as st

from backend import exceptions, sla_model
from backend.data_loader import filter_data, load_data

BLUE = "#2a78d6"  # one hue for all single-series charts: colour carries no extra meaning here


@st.cache_data
def all_data():
    """Load the CSVs once per server."""
    return load_data()


@st.cache_data(max_entries=5)
def get_filtered(start, end, stores):
    """Filtered tables, cached per filter choice."""
    return filter_data(all_data(), start, end, list(stores))


@st.cache_data(max_entries=5)
def get_exceptions(start, end, stores):
    """Run the exception rules once per filter choice."""
    return exceptions.detect_exceptions(get_filtered(start, end, stores))


@st.cache_resource
def get_models():
    """Load (or train on first use) the SLA models."""
    return sla_model.load_models()


@st.cache_data
def get_features():
    """Model features for every order. Built on ALL data so store workload is complete."""
    return sla_model.build_features(all_data())


def sidebar_filters():
    """Date range and store filters, remembered across pages."""
    orders = all_data()["orders"]
    low, high = orders["date"].min().date(), orders["date"].max().date()
    st.sidebar.header("Filters")
    picked = st.sidebar.date_input("Order date range", (low, high), min_value=low, max_value=high)
    # While the user is still choosing, only one date exists: treat it as a single day.
    start, end = (picked[0], picked[-1]) if picked else (low, high)
    stores = st.sidebar.multiselect("Stores (empty = all)", sorted(orders["store_id"].unique()))
    st.session_state["filters"] = (start, end, tuple(stores))
    st.sidebar.caption("Inventory and workforce are snapshots: the date filter does not apply to them.")


def filters():
    """Current (start, end, stores)."""
    return st.session_state["filters"]


def current_data():
    """Data for the current filters; stops the page politely if nothing matches."""
    data = get_filtered(*filters())
    if data["orders"].empty:
        st.warning("No orders match these filters.")
        st.stop()
    return data


def how_it_works(text):
    """The small explainer on every page."""
    with st.expander("How this works"):
        st.markdown(text)


def style(fig):
    """Same quiet look for every chart."""
    fig.update_layout(height=320, margin=dict(l=10, r=10, t=40, b=10), showlegend=False)
    return fig


def bar_chart(frame, category, value, title, labels=None, horizontal=False):
    """Single-series bar chart with hover values."""
    x, y = (value, category) if horizontal else (category, value)
    fig = px.bar(frame, x=x, y=y, title=title, labels=labels, orientation="h" if horizontal else "v",
                 color_discrete_sequence=[BLUE])
    if horizontal:
        fig.update_yaxes(autorange="reversed")  # first row on top
    st.plotly_chart(style(fig), width="stretch")


def line_chart(frame, x, y, title, labels=None):
    """Single-series line chart. Used for rates, where a zoomed axis is acceptable (unlike bars)."""
    fig = px.line(frame, x=x, y=y, title=title, labels=labels, markers=True,
                  color_discrete_sequence=[BLUE])
    st.plotly_chart(style(fig), width="stretch")
