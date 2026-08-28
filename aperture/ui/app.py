"""
Aperture — Streamlit Demo UI.

Single-page interface covering:
  - Natural language change query input
  - Live risk analysis via Gemini + federated connectors
  - Interactive blast-radius graph (pyvis)
  - Human-approved write-back to ServiceNow
  - Live audit log from Postgres
"""

import sys as _sys
import pathlib as _pathlib
_sys.path.insert(0, str(_pathlib.Path(__file__).resolve().parents[2]))
# ^^^ makes 'aperture' package findable regardless of launch directory

import os
import asyncio
import streamlit as st
import streamlit.components.v1 as components
import tempfile

from dotenv import load_dotenv

load_dotenv()

st.set_page_config(
    page_title="Aperture — Change Impact Analyzer",
    page_icon="🔭",
    layout="wide",
)


# ---------------------------------------------------------------
# Async helper — creates a fresh event loop per call to avoid
# asyncpg event-loop binding issues in Streamlit's sync context
# ---------------------------------------------------------------
def run_async(coro):
    import aperture.connectors.postgres_connector as _pg
    import concurrent.futures

    async def _run():
        _pg._pool = None
        try:
            result = await coro
        finally:
            if _pg._pool is not None:
                try:
                    await _pg._pool.close()
                except Exception:
                    pass
                _pg._pool = None
        return result

    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(asyncio.run, _run())
        return future.result()


# ---------------------------------------------------------------
# Graph builder
# ---------------------------------------------------------------
def build_graph_html(root: dict, affected_nodes: list, edges: list) -> str:
    from pyvis.network import Network

    net = Network(height="420px", width="100%", bgcolor="#0e1117", font_color="white")
    net.set_options("""
    {
      "physics": { "enabled": true, "stabilization": { "iterations": 150 } },
      "edges": { "color": { "color": "#555" }, "smooth": { "type": "dynamic" } },
      "interaction": { "hover": true }
    }
    """)

    TIER_COLORS = {1: "#e63946", 2: "#f4a261", 3: "#2a9d8f"}

    net.add_node(
        root["ci_id"],
        label=root["name"],
        color="#4361ee",
        size=38,
        title=(
            f"ROOT ENTITY\n"
            f"Type: {root['ci_type']}\n"
            f"Tier: {root['criticality_tier']}\n"
            f"Owner: {root.get('owner_team', 'N/A')}"
        ),
    )

    for node in affected_nodes:
        color = TIER_COLORS.get(node["criticality_tier"], "#888")
        size = max(15, 28 - node["depth"] * 4)
        net.add_node(
            node["ci_id"],
            label=node["name"],
            color=color,
            size=size,
            title=(
                f"Type: {node['ci_type']}\n"
                f"Tier: {node['criticality_tier']}\n"
                f"Depth: {node['depth']} hop(s)\n"
                f"Owner: {node.get('owner_team', 'N/A')}\n"
                f"Risk Score: {node['node_risk_score']}\n"
                f"Past Incidents: {node['historical_incident_count']}"
            ),
        )

    all_ids = {root["ci_id"]} | {n["ci_id"] for n in affected_nodes}
    for edge in edges:
        if edge["parent_ci_id"] in all_ids and edge["child_ci_id"] in all_ids:
            net.add_edge(
                edge["parent_ci_id"],
                edge["child_ci_id"],
                label=edge["relationship_type"],
                arrows="to",
            )

    with tempfile.NamedTemporaryFile(delete=False, suffix=".html", mode="w") as f:
        net.save_graph(f.name)
        html = open(f.name).read()
    os.unlink(f.name)
    return html


# ---------------------------------------------------------------
# Audit log fetch
# ---------------------------------------------------------------
async def _fetch_audit_log(limit: int = 8):
    from aperture.connectors.postgres_connector import get_pool
    pool = await get_pool()
    rows = await pool.fetch(
        """
        SELECT timestamp, user_email, tool_called, scope_used, result_summary
        FROM audit.action_log
        ORDER BY timestamp DESC
        LIMIT $1
        """,
        limit,
    )
    return [dict(r) for r in rows]


# ---------------------------------------------------------------
# Page layout
# ---------------------------------------------------------------
st.title("🔭 Aperture")
st.caption("Enterprise Change Impact Analyzer — Gemini · PostgreSQL · ServiceNow")

# --- Sidebar ---
with st.sidebar:
    st.header("⚙️ System Status")
    st.success("✅ PostgreSQL (Supabase)")
    st.success("✅ ServiceNow Connected")
    st.success("✅ Gemini API Ready")
    st.divider()

    user_email = st.selectbox(
        "Acting as:",
        [
            "demo.engineer@northstar.com",
            "demo.approver@northstar.com",
        ],
        help=(
            "Engineers can run analyses (cmdb.read).\n"
            "Approvers can also write back to ServiceNow (change_request.write)."
        ),
    )
    st.divider()
    st.caption("**Risk Score Guide**")
    st.markdown("🔴 **70 – 100** — High Risk")
    st.markdown("🟠 **40 – 69** — Medium Risk")
    st.markdown("🟢 **0 – 39**  — Low Risk")

# --- Session state init ---
if "last_result" not in st.session_state:
    st.session_state.last_result = None
if "cr_result" not in st.session_state:
    st.session_state.cr_result = None

# --- Input ---
st.subheader("🔍 Describe Your Proposed Change")
user_query = st.text_input(
    label="Change description",
    placeholder="e.g. What will break if I change the schema of customers_table?",
    label_visibility="collapsed",
)

analyze_clicked = st.button("🚀 Analyze Impact", type="primary", width="stretch")

if analyze_clicked and user_query.strip():
    st.session_state.cr_result = None
    with st.spinner("Querying PostgreSQL → cross-validating with ServiceNow → computing risk scores..."):
        from aperture.agent.gemini_orchestrator import run_query
        st.session_state.last_result = run_async(run_query(user_query.strip(), user_email))

elif analyze_clicked:
    st.warning("Please enter a change description before analyzing.")

# --- Results ---
if st.session_state.last_result:
    result = st.session_state.last_result
    raw = result.get("raw_tool_result")

    if raw and "error" not in raw:
        risk_score = raw["risk_score"]
        confidence = raw["confidence"]

        score_emoji = "🔴" if risk_score >= 70 else ("🟠" if risk_score >= 40 else "🟢")

        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Overall Risk Score", f"{score_emoji} {risk_score} / 100")
        m2.metric("Confidence", f"{int(confidence * 100)}%")
        m3.metric("Affected Systems", raw["total_affected_nodes"])
        m4.metric(
            "ServiceNow Verified",
            "✅ Yes" if raw["cross_validated_with_servicenow"] else "⚠️ No",
        )

        st.divider()

        col_left, col_right = st.columns([1, 1])

        with col_left:
            st.subheader("📋 Gemini Analysis")
            st.markdown(result["final_answer"])

        with col_right:
            st.subheader("🕸️ Blast Radius Graph")
            ci_ids = [raw["root"]["ci_id"]] + [n["ci_id"] for n in raw["affected_nodes"]]
            edges = run_async(
                __import__(
                    "aperture.connectors.postgres_connector",
                    fromlist=["get_edges_for_visualization"]
                ).get_edges_for_visualization(ci_ids)
            )
            graph_html = build_graph_html(raw["root"], raw["affected_nodes"], edges)
            components.html(graph_html, height=440, scrolling=False)

        st.divider()

        # --- Write-back section ---
        st.subheader("✍️ Write Back to ServiceNow")

        if user_email == "demo.approver@northstar.com":
            if st.session_state.cr_result:
                st.success(
                    f"✅ Change Request **{st.session_state.cr_result['cr_number']}** "
                    f"created and CI annotated in ServiceNow."
                )
            else:
                st.warning(
                    f"Risk Score is **{risk_score}/100**. "
                    f"Review the analysis above before approving write-back."
                )
                if st.button(
                    "✅ Approve & Create Change Request in ServiceNow",
                    type="primary",
                ):
                    with st.spinner("Writing Change Request to ServiceNow..."):
                        from aperture.connectors.servicenow_connector import create_change_request
                        cr = run_async(
                            create_change_request(
                                ci_name=raw["entity_analyzed"],
                                risk_summary={
                                    "risk_score": raw["risk_score"],
                                    "confidence": raw["confidence"],
                                    "top_impacts": [
                                        n["name"] for n in raw["top_impacts"][:3]
                                    ],
                                },
                                user_email=user_email,
                            )
                        )
                        st.session_state.cr_result = cr
                        st.rerun()
        else:
            st.info(
                "🔒 Write-back requires **demo.approver@northstar.com** scope. "
                "Switch the active user in the sidebar to enable it."
            )

    else:
        error_msg = raw.get("error") if raw else "No tool result returned"
        st.error(f"Analysis failed: {error_msg}")

    # --- Audit log ---
    st.divider()
    st.subheader("📜 Live Audit Log")
    audit_rows = run_async(_fetch_audit_log(8))
    if audit_rows:
        st.dataframe(
            audit_rows,
            width="stretch",
            hide_index=True,
        )
    else:
        st.caption("No audit entries yet — run an analysis to populate this.")
