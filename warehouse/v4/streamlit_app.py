"""Read-only Snowflake warehouse-runtime dashboard (not executed locally)."""
import streamlit as st
from snowflake.snowpark.context import get_active_session

st.set_page_config(page_title="MarketTrace • Evidence Ledger",layout="wide")
st.title("MarketTrace — Evidence Ledger")
st.caption("Synthetic replay evidence; no live exchange feed. No writes or AI decisions.")
session=get_active_session()
runs=session.sql("SELECT run_id,revision FROM MT3_RUNS ORDER BY revision").collect()
if not runs:
    st.info("No validated runs yet.")
    st.stop()
run=st.selectbox("Validated run",[r["RUN_ID"] for r in runs])
counts=session.sql("SELECT status,COUNT(*) n FROM MT3_WINDOWS WHERE run_id=? GROUP BY status",params=[run]).collect()
totals={r["STATUS"]:int(r["N"]) for r in counts}
a,b=st.columns(2);a.metric("Valid windows",totals.get("VALID",0));b.metric("Incomplete windows",totals.get("INCOMPLETE",0))
st.subheader("Incident evidence")
evidence=session.sql("SELECT * FROM MT4_INCIDENT_EVIDENCE WHERE run_id=? ORDER BY detected_ns",params=[run]).to_pandas()
if evidence.empty: st.info("No incident evidence for this run.")
else: st.dataframe(evidence,use_container_width=True)
st.subheader("Revision repair plan")
st.dataframe(session.sql("SELECT * FROM MT3_REPAIR_PLAN WHERE child_run_id=? ORDER BY end_ns,window_id",params=[run]).to_pandas(),use_container_width=True)
st.subheader("Streaming audit")
st.dataframe(session.sql("SELECT * FROM MT4_STREAM_AUDIT WHERE run_id=?",params=[run]).to_pandas(),use_container_width=True)
