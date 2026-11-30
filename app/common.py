"""Shared helpers for the Streamlit app: import path, cached read-only data
access (thin wrappers around the wtdb backend), error display and formatting.

Caching policy
  * read-only analytics / summaries / filter options: st.cache_data with a TTL
    (and a sidebar "Refresh data" button that clears it);
  * the selected model: cached once per process by wtdb.prediction itself;
  * predictions (writes) and prediction history: NEVER cached.
"""
from __future__ import annotations

import os
import sys
from contextlib import contextmanager
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from wtdb import analytics, explorer, model_info  # noqa: E402
from wtdb.db import get_engine  # noqa: E402

# predictions made in the UI are tagged with this source (tests override it)
UI_SOURCE = os.getenv("WTDB_UI_PREDICTION_SOURCE", "streamlit")
TTL_SHORT = 60
TTL_LONG = 600


@contextmanager
def db_errors(action: str):
    """Show a clear message instead of a stack trace when MySQL is unreachable or a query fails."""
    try:
        yield
    except Exception as exc:  # noqa: BLE001 - displayed to the user, then the page stops
        name = type(exc).__name__
        hint = ""
        if "OperationalError" in name or "InterfaceError" in name or "Can't connect" in str(exc):
            hint = (" Is MySQL running (`docker compose up -d`) and are the `MYSQL_*` values in `.env` correct?")
        elif "ModelIntegrityError" in name or "model file missing" in str(exc) or ".joblib" in str(exc):
            hint = " Run `python scripts/train_models.py` to create the model files."
        st.error(f"**Could not {action}.** {name}: {exc}.{hint}")
        st.stop()


def check_database() -> str:
    with get_engine().connect() as c:
        return c.exec_driver_sql("SELECT VERSION()").scalar()


# ------------------------------------------------------------------ cached read-only wrappers
@st.cache_data(ttl=TTL_SHORT, show_spinner=False)
def dataset_summary():
    return explorer.dataset_summary()


@st.cache_data(ttl=TTL_LONG, show_spinner=False)
def filter_options():
    return explorer.filter_options()


@st.cache_data(ttl=TTL_SHORT, show_spinner=False)
def search_turbines(f: explorer.TurbineFilter, page: int, page_size: int, sort_by: str, descending: bool):
    return explorer.search_turbines(f, page, page_size, sort_by, descending)


@st.cache_data(ttl=TTL_LONG, show_spinner=False)
def list_questions():
    return analytics.list_questions()


@st.cache_data(ttl=TTL_SHORT, show_spinner=False)
def run_question(qid: str):
    return analytics.run_question(qid)


@st.cache_data(ttl=TTL_LONG, show_spinner=False)
def interpretations():
    return analytics.interpretations()


@st.cache_data(ttl=TTL_SHORT, show_spinner=False)
def selected_model_info():
    return model_info.selected_model_info()


@st.cache_data(ttl=TTL_SHORT, show_spinner=False)
def leaderboard():
    return model_info.leaderboard()


@st.cache_data(ttl=TTL_LONG, show_spinner=False)
def test_set_predictions(model_run_id: int):
    # keyed by model_run_id: the saved model and its stored split never change for a run
    return model_info.test_set_predictions(model_run_id)


@st.cache_data(ttl=TTL_LONG, show_spinner=False)
def ml_interpretation():
    return model_info.interpretation_sections()


# ------------------------------------------------------------------ formatting
def kw(v) -> str:
    return "–" if v is None else f"{v:,.0f} kW"


def page_header(title: str, subtitle: str):
    st.title(title)
    st.caption(subtitle)
