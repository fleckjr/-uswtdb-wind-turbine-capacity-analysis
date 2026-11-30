"""Wind Turbine Rated Capacity: Analysis & Prediction System (Streamlit entry point).

Run from the project root:
    streamlit run app/streamlit_app.py
"""
import streamlit as st

st.set_page_config(page_title="Wind Turbine Capacity System", page_icon="🌬️", layout="wide",
                   initial_sidebar_state="expanded")

import common  # noqa: E402  (after set_page_config)

pages = {
    "Overview": [
        st.Page("views/dashboard.py", title="Dashboard", icon=":material/dashboard:", default=True),
        st.Page("views/explorer.py", title="Database Explorer", icon=":material/table_view:"),
    ],
    "Analysis": [
        st.Page("views/sql_analytics.py", title="SQL Analytics", icon=":material/query_stats:"),
        st.Page("views/model_performance.py", title="Model Performance", icon=":material/insights:"),
    ],
    "Machine learning": [
        st.Page("views/prediction.py", title="Capacity Prediction", icon=":material/bolt:"),
        st.Page("views/history.py", title="Prediction History", icon=":material/history:"),
    ],
}
nav = st.navigation(pages)

with st.sidebar:
    st.markdown("**US Wind Turbine Database**  \nRated-capacity analysis & prediction")
    try:
        version = common.check_database()
        st.success(f"MySQL {version} connected", icon=":material/database:")
    except Exception as exc:  # noqa: BLE001
        st.error(f"Database not reachable: {type(exc).__name__}. Check that MySQL is running and `.env` is set.")
    if st.button("Refresh data", help="Clear cached query results and re-read MySQL", width="stretch"):
        st.cache_data.clear()
        st.toast("Cached results cleared – data re-read from MySQL")
    st.caption("SQL analytics = database queries.  \nCapacity prediction = machine-learning model.")

nav.run()
