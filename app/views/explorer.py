"""Database Explorer: filtered, paginated browsing of turbine records (paging done in MySQL)."""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import streamlit as st  # noqa: E402

import common  # noqa: E402
from wtdb.explorer import TurbineFilter  # noqa: E402

common.page_header("Database Explorer", "Browse turbine records from the `v_turbine_detail` view. "
                   "Filtering, counting and paging run in MySQL, so only one page is sent to the browser.")

with common.db_errors("load filter options"):
    opts = common.filter_options()

states = opts["states_with_turbines"]
state_label = dict(zip(states.state_code, states.state_code + " – " + states.state_name))
y0, y1 = opts["year_range"]
c0, c1 = opts["capacity_range"]

with st.form("filters"):
    a, b = st.columns(2)
    manus = a.multiselect("Manufacturer", opts["manufacturers"], placeholder="All manufacturers")
    sts = b.multiselect("State", list(states.state_code), format_func=state_label.get, placeholder="All states")
    a, b = st.columns(2)
    years = a.slider("Project online year", y0, y1, (y0, y1))
    caps = b.slider("Rated capacity (kW)", c0, c1, (c0, c1), step=50)
    a, b, c, d = st.columns([2, 2, 2, 2])
    project = a.text_input("Project name contains", placeholder="e.g. Wind Farm")
    offshore = b.radio("Location", ["all", "onshore", "offshore"], horizontal=True)
    include_missing = c.checkbox("Include turbines with unknown capacity / year", value=True,
                                 help="Unknown values are NULL in the database (-9999 or 'missing' in the source file)")
    sort_by = d.selectbox("Sort by", ["case_id", "online_year", "rated_capacity_kw", "rotor_diameter_m",
                                      "hub_height_m", "manufacturer_name", "project_name", "state_code"])
    a, b, _ = st.columns([2, 2, 4])
    descending = a.checkbox("Descending")
    page_size = b.selectbox("Rows per page", [25, 50, 100, 250], index=1)
    submitted = st.form_submit_button("Apply filters", type="primary")

full_years = years == (y0, y1)
full_caps = caps == (c0, c1)
f = TurbineFilter(
    manufacturers=manus or None, states=sts or None,
    year_min=None if (full_years and include_missing) else years[0],
    year_max=None if (full_years and include_missing) else years[1],
    capacity_min=None if full_caps else caps[0], capacity_max=None if full_caps else caps[1],
    include_missing_capacity=include_missing, offshore=offshore, project_search=project or None)

key = (f, page_size, sort_by, descending)
if submitted or st.session_state.get("explorer_key") != key:
    st.session_state.explorer_key = key
    st.session_state.explorer_page = 1

with st.spinner("Querying MySQL…"), common.db_errors("search turbines"):
    df, total = common.search_turbines(f, st.session_state.explorer_page, page_size, sort_by, descending)

pages = max(1, math.ceil(total / page_size))
page = min(st.session_state.explorer_page, pages)
first = (page - 1) * page_size + 1 if total else 0
st.markdown(f"**{total:,} matching turbines** · showing rows {first:,}–{min(page * page_size, total):,} · "
            f"page {page} of {pages:,}")
if total == 0:
    st.info("No turbines match these filters.")
else:
    st.dataframe(df, hide_index=True, width="stretch", column_config={
        "rated_capacity_kw": st.column_config.NumberColumn("capacity (kW)", format="%d"),
        "is_offshore": st.column_config.CheckboxColumn("offshore"),
        "case_id": st.column_config.NumberColumn("case_id", format="%d"),
        "online_year": st.column_config.NumberColumn("year", format="%d")})

nav = st.columns([1, 1, 2, 4])
if nav[0].button("◀ Previous", disabled=page <= 1, width="stretch"):
    st.session_state.explorer_page = page - 1
    st.rerun()
if nav[1].button("Next ▶", disabled=page >= pages, width="stretch"):
    st.session_state.explorer_page = page + 1
    st.rerun()
goto = nav[2].number_input("Go to page", 1, pages, page, label_visibility="collapsed")
if goto != page:
    st.session_state.explorer_page = int(goto)
    st.rerun()
if total:
    nav[3].download_button("Download this page (CSV)", df.to_csv(index=False).encode(), f"turbines_page_{page}.csv",
                           "text/csv")
with st.expander("How this works"):
    st.markdown("`wtdb.explorer.search_turbines()` runs two parameterised statements against `v_turbine_detail`: "
                "a `COUNT(*)` with the filters, and a `SELECT … ORDER BY … LIMIT :page_size OFFSET :offset` "
                "for the current page. Swept area is computed in the view from rotor diameter.")
