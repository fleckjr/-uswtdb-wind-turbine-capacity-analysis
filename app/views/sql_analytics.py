"""SQL Analytics: the eight analytical questions, executed live against MySQL."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import streamlit as st  # noqa: E402

import common  # noqa: E402
from wtdb.analytics import build_figure  # noqa: E402

common.page_header("SQL Analytics", "Each question is a `.sql` file in `sql/analytics/`, executed against "
                   "MySQL when you open it. These are database queries, not model predictions.")

with common.db_errors("list the analytical questions"):
    questions = common.list_questions()
labels = {qid: f"{qid.upper()} · {q}" for qid, q in questions}
qid = st.selectbox("Question", list(labels), format_func=labels.get)

with st.spinner(f"Executing {qid} on MySQL…"), common.db_errors(f"run query {qid}"):
    result = common.run_question(qid)

st.subheader(result.question)
fig = build_figure(result)
if fig is not None:
    st.plotly_chart(fig, width="stretch")

for q, df in result.parts:
    title = f"Part {q.part}: {q.title}" if q.part else q.title
    st.markdown(f"#### {title}")
    st.markdown(f"**What the query does.** {q.meta.get('purpose', '')}")
    st.caption(f"SQL concepts: {q.meta.get('concepts', '')}")
    with st.expander(f"SQL statement · sql/analytics/{q.path.name}"):
        st.code(q.sql, language="sql")
    st.markdown(f"**Result: {len(df):,} rows** (live from MySQL)")
    st.dataframe(df, hide_index=True, width="stretch", height=min(38 + 35 * len(df), 420))
    st.download_button(f"Download result ({q.path.stem}.csv)", df.to_csv(index=False).encode(),
                       f"{q.path.stem}.csv", "text/csv", key=f"dl_{q.path.stem}")

st.markdown("#### Interpretation")
note = common.interpretations().get(qid)
if note:
    st.markdown(note)
    st.caption("Written in Phase 4 from these query results for the current dataset "
               "(`reports/phase4_analytics_report.md`). The table above is always live. If the data is "
               "reloaded with a newer USWTDB release, re-check the numbers quoted here.")
else:
    st.info("No written interpretation for this question.")
