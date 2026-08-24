# streamlit_app.py
import streamlit as st
import httpx

st.set_page_config(
    page_title="SQL Query Gen",
    page_icon="🗄️",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown("""
<style>
    .stApp { background-color: #0c0c0f; }
    [data-testid="stSidebar"] {
        background-color: #13131a;
        border-right: 1px solid #2a2a38;
    }
    .stTextArea textarea {
        background-color: #1a1a24 !important;
        color: #e8e8f0 !important;
        border: 1px solid #2a2a38 !important;
        font-family: monospace !important;
        font-size: 14px !important;
    }
    .stButton > button {
        background-color: #7c6cfa !important;
        color: white !important;
        border: none !important;
        border-radius: 8px !important;
        font-weight: 500 !important;
        width: 100%;
    }
    .stButton > button:hover { opacity: 0.88 !important; }
    .danger-box {
        background: #1a0a0a;
        border: 1px solid #f06060;
        border-radius: 10px;
        padding: 14px 18px;
        margin: 10px 0;
    }
    .safe-box {
        background: #0a1a0a;
        border: 1px solid #3dd68c;
        border-radius: 10px;
        padding: 14px 18px;
        margin: 10px 0;
    }
    .warning-box {
        background: #1a130a;
        border: 1px solid #f0a429;
        border-radius: 10px;
        padding: 14px 18px;
        margin: 10px 0;
    }
    .preview-box {
        background: #0e0e1a;
        border: 1px solid #2a2a38;
        border-radius: 10px;
        padding: 14px 18px;
        margin: 10px 0;
    }
    .step-header {
        color: #7c6cfa;
        font-size: 13px;
        font-weight: 600;
        letter-spacing: 0.08em;
        text-transform: uppercase;
        margin-bottom: 8px;
    }
    .db-connected { color: #3dd68c; font-size: 12px; }
    .db-error { color: #f06060; font-size: 12px; }
    #MainMenu { visibility: hidden; }
    footer { visibility: hidden; }
    header { visibility: hidden; }
    p, label { color: #e8e8f0 !important; }
</style>
""", unsafe_allow_html=True)

API_BASE = "http://localhost:8000"

# ── session state ─────────────────────────────────────────────────────────
for key in ["history", "generated", "dry_run", "executed", "nl_input"]:
    if key not in st.session_state:
        st.session_state[key] = [] if key == "history" else None


# ── helpers ───────────────────────────────────────────────────────────────
def check_health():
    try:
        return httpx.get(f"{API_BASE}/health", timeout=5).json()
    except:
        return None

def get_schema():
    try:
        return httpx.get(f"{API_BASE}/schema", timeout=10).json().get("tables", [])
    except:
        return []

def call_generate(question):
    r = httpx.post(f"{API_BASE}/generate", json={"question": question}, timeout=60)
    return r.json()

def call_dryrun(sql, limit=100):
    r = httpx.post(f"{API_BASE}/dryrun", json={"sql": sql, "result_limit": limit}, timeout=30)
    return r.json()

def call_execute(sql, limit=100):
    r = httpx.post(f"{API_BASE}/execute", json={"sql": sql, "result_limit": limit}, timeout=30)
    return r.json()

def query_type_color(qt):
    return {
        "SELECT": "#3dd68c", "WITH": "#3dd68c",
        "INSERT": "#f0a429", "UPDATE": "#f0a429", "ALTER": "#f0a429",
        "DELETE": "#f06060", "DROP": "#f06060", "TRUNCATE": "#f06060",
        "CREATE": "#7c6cfa",
    }.get(qt.upper(), "#6b6b88")

def is_dangerous(qt):
    return qt.upper() in ["DELETE", "DROP", "TRUNCATE", "UPDATE"]

def reset_flow():
    st.session_state.generated = None
    st.session_state.dry_run = None
    st.session_state.executed = None


# ── sidebar ───────────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown("## 🗄️ SQL Query Gen")
    st.markdown("---")

    health = check_health()
    if health and health.get("db_connected"):
        st.markdown('<p class="db-connected">● MySQL connected</p>', unsafe_allow_html=True)
    else:
        st.markdown('<p class="db-error">● MySQL disconnected</p>', unsafe_allow_html=True)

    st.markdown('<p style="color:#6b6b88;font-size:11px;">meta/llama-3.3-70b-instruct</p>', unsafe_allow_html=True)
    st.markdown("---")

    st.markdown("### Schema")
    for table in get_schema():
        with st.expander(f"▤  {table['table_name']}"):
            for col in table["columns"]:
                pk = "🔑 " if col.get("key") == "PRI" else "　"
                col_type = col["type"].split("(")[0]
                st.markdown(
                    f'<div style="font-size:11px;color:#b8b8d0;font-family:monospace;padding:2px 0">'
                    f'{pk}<b>{col["name"]}</b> <span style="color:#6b6b88">{col_type}</span></div>',
                    unsafe_allow_html=True,
                )

    st.markdown("---")
    st.markdown("### History")
    if st.session_state.history:
        for i, q in enumerate(st.session_state.history[-10:][::-1]):
            if st.button(q[:40] + ("..." if len(q) > 40 else ""), key=f"hist_{i}"):
                st.session_state.nl_input = q
                reset_flow()
                st.rerun()
    else:
        st.markdown('<p style="color:#6b6b88;font-size:12px;font-style:italic;">No queries yet</p>', unsafe_allow_html=True)


# ── main ──────────────────────────────────────────────────────────────────
st.markdown("# SQL Query Gen")
st.markdown('<p style="color:#6b6b88;font-size:13px;">Plain English → Preview Impact → Execute</p>', unsafe_allow_html=True)
st.markdown("---")

# Example chips
examples = [
    "Show all users from India",
    "Delete all cancelled orders",
    "Update Wireless Mouse stock to 0",
    "Insert a new product called AirPods",
    "Top 3 products by price",
]
cols = st.columns(len(examples))
for i, ex in enumerate(examples):
    with cols[i]:
        if st.button(ex, key=f"ex_{i}"):
            st.session_state.nl_input = ex
            reset_flow()
            st.rerun()

st.markdown("")

question = st.text_area(
    "Your question",
    value=st.session_state.nl_input or "",
    placeholder="e.g. Delete all cancelled orders...",
    height=100,
    label_visibility="collapsed",
    key="question_input",
)
limit = st.slider("Max rows", 10, 500, 100, step=10)

# RAG toggle
use_rag = st.toggle(
    "🔍 Use RAG (retrieve relevant tables only)",
    value=False,
    help="RAG embeds your question and retrieves only the most relevant tables instead of sending all tables to the LLM"
)


# ══════════════════════════════════════════════════════════════════════════
# STEP 1 — GENERATE SQL
# ══════════════════════════════════════════════════════════════════════════
st.markdown('<div class="step-header">Step 1 — Generate SQL</div>', unsafe_allow_html=True)

if st.button("⚡  Generate SQL", type="primary"):
    if question.strip():
        with st.spinner("Generating SQL with Llama 3.3 70B..."):
            try:
                # Use RAG endpoint or standard endpoint
                endpoint = "rag/generate" if use_rag else "generate"
                r = httpx.post(
                    f"{API_BASE}/{endpoint}",
                    json={"question": question.strip()},
                    timeout=60,
                )
                result = r.json()
                if "detail" in result:
                    st.error(f"❌ {result['detail']}")
                else:
                    st.session_state.generated = result
                    st.session_state.dry_run   = None
                    st.session_state.executed  = None
                    st.session_state.nl_input  = question.strip()
                    if question.strip() not in st.session_state.history:
                        st.session_state.history.append(question.strip())
                    if use_rag:
                        st.info("🔍 RAG mode — only relevant tables were sent to the LLM")
            except Exception as e:
                st.error(f"❌ Could not reach API: {e}")
    else:
        st.warning("Please enter a question first.")

# Show generated SQL
if st.session_state.generated:
    gen = st.session_state.generated
    sql = gen.get("sql", "")
    query_type = gen.get("query_type", "SELECT")
    color = query_type_color(query_type)

    st.markdown(
        f'<span style="background:{color}22;color:{color};border:1px solid {color};'
        f'padding:2px 12px;border-radius:20px;font-size:12px;font-family:monospace;">'
        f'{query_type}</span>'
        f'<span style="color:#6b6b88;font-size:11px;margin-left:10px;">⏱ {gen.get("latency_ms")}ms</span>',
        unsafe_allow_html=True,
    )
    st.markdown("")
    st.code(sql, language="sql")

st.markdown("---")


# ══════════════════════════════════════════════════════════════════════════
# STEP 2 — DRY RUN PREVIEW
# ══════════════════════════════════════════════════════════════════════════
if st.session_state.generated:
    sql = st.session_state.generated.get("sql", "")
    query_type = st.session_state.generated.get("query_type", "SELECT")

    st.markdown('<div class="step-header">Step 2 — Preview Impact (Dry Run)</div>', unsafe_allow_html=True)

    if st.button("🔍  Preview Impact", type="primary"):
        with st.spinner("Running safe preview..."):
            try:
                dry = call_dryrun(sql, limit)
                st.session_state.dry_run = dry
                st.session_state.executed = None
            except Exception as e:
                st.error(f"❌ Dry run failed: {e}")

    # Show dry run results
    if st.session_state.dry_run:
        dry = st.session_state.dry_run
        description = dry.get("preview_description", "")
        preview_available = dry.get("preview_available", False)
        preview_results = dry.get("preview_results")
        preview_row_count = dry.get("preview_row_count", 0)
        preview_sql = dry.get("preview_sql")

        # Show description box
        if is_dangerous(query_type):
            st.markdown(
                f'<div class="danger-box">⚠️ <b style="color:#f06060">{description}</b></div>',
                unsafe_allow_html=True,
            )
        elif query_type in ("INSERT", "ALTER"):
            st.markdown(
                f'<div class="warning-box">ℹ️ <b style="color:#f0a429">{description}</b></div>',
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                f'<div class="safe-box">✅ <b style="color:#3dd68c">{description}</b></div>',
                unsafe_allow_html=True,
            )

        # Show preview SQL used
        if preview_sql and preview_sql != sql:
            with st.expander("Preview query used"):
                st.code(preview_sql, language="sql")

        # Show preview results
        if preview_available and preview_results is not None:
            if preview_results:
                st.markdown(
                    f'<p style="color:#6b6b88;font-size:12px;">{preview_row_count} rows shown in preview</p>',
                    unsafe_allow_html=True,
                )
                st.dataframe(preview_results, use_container_width=True, hide_index=True)
            else:
                st.info("Preview returned no rows — query may have no impact.")
        elif not preview_available:
            st.warning("Dry run preview not available for this query type. Review the SQL carefully.")

    st.markdown("---")


# ══════════════════════════════════════════════════════════════════════════
# STEP 3 — CONFIRM AND EXECUTE
# ══════════════════════════════════════════════════════════════════════════
if st.session_state.generated:
    sql = st.session_state.generated.get("sql", "")
    query_type = st.session_state.generated.get("query_type", "SELECT")
    dangerous = is_dangerous(query_type)

    st.markdown('<div class="step-header">Step 3 — Confirm & Execute</div>', unsafe_allow_html=True)

    if dangerous:
        st.markdown(
            f'<div class="danger-box">'
            f'⚠️ <b style="color:#f06060">You are about to run a {query_type} operation.</b><br>'
            f'<span style="color:#b8b8d0;font-size:13px;">This will permanently modify your database. '
            f'Make sure you reviewed the dry run preview above.</span>'
            f'</div>',
            unsafe_allow_html=True,
        )

    col1, col2 = st.columns(2)
    with col1:
        btn_label = f"⚠️ Confirm {query_type}" if dangerous else "✅ Execute Query"
        if st.button(btn_label, type="primary"):
            with st.spinner("Executing against database..."):
                try:
                    exe = call_execute(sql, limit)
                    if "detail" in exe:
                        st.session_state.executed = {"error": exe["detail"]}
                    else:
                        st.session_state.executed = exe
                except Exception as e:
                    st.session_state.executed = {"error": str(e)}
            st.rerun()

    with col2:
        if st.button("❌ Cancel & Reset"):
            reset_flow()
            st.rerun()

    st.markdown("---")


# ══════════════════════════════════════════════════════════════════════════
# STEP 4 — RESULTS
# ══════════════════════════════════════════════════════════════════════════
if st.session_state.executed:
    exe = st.session_state.executed
    st.markdown('<div class="step-header">Step 4 — Execution Results</div>', unsafe_allow_html=True)

    if "error" in exe:
        st.error(f"❌ Execution failed after auto-retry: {exe['error']}")
    else:
        query_type = exe.get("query_type", "")
        row_count  = exe.get("row_count", 0)
        latency    = exe.get("latency_ms", 0)
        results    = exe.get("results")
        retried    = exe.get("retried", False)
        retry_sql  = exe.get("retry_sql")

        # Show retry notice if SQL was auto-fixed
        if retried:
            st.markdown(
                '<div class="warning-box">'
                '🔄 <b style="color:#f0a429">Auto-retry triggered</b> — '
                'original SQL failed, LLM fixed and re-executed successfully.<br>'
                f'<span style="color:#6b6b88;font-size:12px;">Original failed SQL: <code>{retry_sql}</code></span>'
                '</div>',
                unsafe_allow_html=True,
            )

        if query_type in ("SELECT", "WITH"):
            st.success(f"✅ {row_count} rows returned in {latency}ms")
            if results:
                st.dataframe(results, use_container_width=True, hide_index=True)
            else:
                st.info("Query returned no rows.")
        else:
            st.success(
                f"✅ {query_type} executed successfully in {latency}ms "
                f"— {row_count} rows affected"
                f"{' (auto-fixed by LLM 🔧)' if retried else ''}"
            )


# ══════════════════════════════════════════════════════════════════════════
# LOGS TAB — shown in sidebar
# ══════════════════════════════════════════════════════════════════════════
with st.sidebar:
    st.markdown("---")
    st.markdown("### 🔍 RAG Index")
    try:
        rag_info = httpx.get(f"{API_BASE}/rag/status", timeout=5).json()
        status   = rag_info.get("status", "unknown")
        count    = rag_info.get("indexed_tables", 0)
        if status == "ready":
            st.markdown(f'<p style="color:#3dd68c;font-size:12px;">● {count} tables indexed</p>', unsafe_allow_html=True)
        else:
            st.markdown('<p style="color:#f0a429;font-size:12px;">● Index will build automatically on first RAG query</p>', unsafe_allow_html=True)
    except Exception:
        st.markdown('<p style="color:#6b6b88;font-size:12px;">● Status unknown</p>', unsafe_allow_html=True)

    if st.button("🔨 Force Rebuild Index", key="build_rag"):
        with st.spinner("Rebuilding vector index..."):
            try:
                r    = httpx.post(f"{API_BASE}/rag/build", timeout=60)
                data = r.json()
                st.success(f"✅ {data['message']}")
            except Exception as e:
                st.error(f"❌ {e}")

    if st.button("View Logs", key="view_logs"):
        try:
            r = httpx.get(f"{API_BASE}/logs?limit=20", timeout=10)
            logs = r.json().get("logs", [])
            if logs:
                for log in logs:
                    status = "✅" if log.get("success") else ("⏳" if not log.get("executed") else "❌")
                    st.markdown(
                        f'<div style="font-size:10px;color:#6b6b88;font-family:monospace;'
                        f'padding:4px 0;border-bottom:1px solid #2a2a38;">'
                        f'{status} <b style="color:#b8b8d0">{log.get("query_type","?")}</b> '
                        f'· {log.get("latency_ms","?")}ms<br>'
                        f'<span style="color:#6b6b88">{log.get("question","")[:50]}</span>'
                        f'</div>',
                        unsafe_allow_html=True,
                    )
            else:
                st.markdown('<p style="color:#6b6b88;font-size:12px;">No logs yet</p>', unsafe_allow_html=True)
        except Exception as e:
            st.error(f"Could not fetch logs: {e}")