"""
NexaTech Spreadsheet Insight Assistant
========================================
A finance/operations chatbot that answers plain-English questions about the
Sales_Transactions + Product_Master workbook, grounded entirely in the data
(text-to-SQL retrieval, not free-text embeddings), with full transparency
into the query used and the source rows behind every answer.

Run with:  streamlit run app.py
"""

import os
import io
import traceback

import pandas as pd
import streamlit as st
from dotenv import load_dotenv

from core.data_loader import load_and_clean
from core.query_engine import QueryEngine
from core.llm_provider import LLMProvider, LLMError
from core import insights

load_dotenv()

st.set_page_config(page_title="NexaTech Insight Assistant", page_icon="📊", layout="wide")

DEFAULT_DATA_PATH = os.path.join(os.path.dirname(__file__), "data", "RAG_data_sample_UK.xlsx")

EXAMPLE_QUESTIONS = [
    "How much did we sell in Cornwall last November?",
    "Which invoices are still overdue, and what's the total value?",
    "Which orders were sold below the expected minimum price?",
    "Who is our top-performing sales rep by revenue?",
    "Show me orders where the recorded total doesn't match quantity times unit price.",
    "What's our total revenue by sales channel?",
]


# --------------------------------------------------------------------------
# Data loading (cached so re-runs of the chat loop don't reprocess 900 rows)
# --------------------------------------------------------------------------

@st.cache_data(show_spinner=False)
def _load_data(file_bytes_or_path):
    if isinstance(file_bytes_or_path, (bytes, bytearray)):
        source = io.BytesIO(file_bytes_or_path)
    else:
        source = file_bytes_or_path
    sales, products, quality_log = load_and_clean(source)
    return sales, products, quality_log


def get_engine(sales, products):
    if "llm_provider" not in st.session_state:
        st.session_state.llm_provider = LLMProvider()
    return QueryEngine(sales, products, st.session_state.llm_provider)


# --------------------------------------------------------------------------
# Sidebar: data source + status
# --------------------------------------------------------------------------

st.sidebar.title("📁 Data Source")
uploaded = st.sidebar.file_uploader("Upload the workbook (.xlsx)", type=["xlsx"])

try:
    if uploaded is not None:
        sales, products, quality_log = _load_data(uploaded.getvalue())
        st.sidebar.success(f"Loaded uploaded file: {uploaded.name}")
    else:
        sales, products, quality_log = _load_data(DEFAULT_DATA_PATH)
        st.sidebar.info("Using bundled sample: RAG_data_sample_UK.xlsx")
except Exception as e:
    st.sidebar.error(f"Failed to load workbook: {e}")
    st.stop()

st.sidebar.markdown("---")
st.sidebar.metric("Sales rows loaded", len(sales))
st.sidebar.metric("Products loaded", len(products))
st.sidebar.metric("Data-quality flags logged", len(quality_log))

st.sidebar.markdown("---")
provider_name = os.getenv("LLM_PROVIDER", "groq").upper()
st.sidebar.caption(f"LLM provider: **{provider_name}**  \nChange this in your `.env` file.")

# --------------------------------------------------------------------------
# Main layout
# --------------------------------------------------------------------------

st.title("📊 NexaTech Distribution — Spreadsheet Insight Assistant")
st.caption(
    "Ask plain-English questions about sales, pricing, and payments. "
    "Every answer is generated from a live query against the actual data — never invented."
)

tab_chat, tab_dashboard, tab_quality = st.tabs(["💬 Chat", "📈 Insights Dashboard", "🧹 Data Quality Report"])

# ---------------- Chat tab ----------------
with tab_chat:
    with st.expander("💡 Example questions to try"):
        cols = st.columns(2)
        for i, q in enumerate(EXAMPLE_QUESTIONS):
            if cols[i % 2].button(q, key=f"example_{i}"):
                st.session_state["pending_question"] = q

    if "chat_history" not in st.session_state:
        st.session_state.chat_history = []

    for turn in st.session_state.chat_history:
        with st.chat_message("user"):
            st.markdown(turn["question"])
        with st.chat_message("assistant"):
            st.markdown(turn["answer_text"])
            if turn.get("sql"):
                with st.expander("🔎 Show the SQL query & source rows used for this answer"):
                    st.code(turn["sql"], language="sql")
                    if turn.get("result_df") is not None and not turn["result_df"].empty:
                        st.dataframe(turn["result_df"], use_container_width=True)
                    else:
                        st.caption("No rows matched this query.")

    question = st.chat_input("Ask a question about the sales data...")
    if "pending_question" in st.session_state:
        question = st.session_state.pop("pending_question")

    if question:
        with st.chat_message("user"):
            st.markdown(question)
        with st.chat_message("assistant"):
            with st.spinner("Querying the data..."):
                try:
                    engine = get_engine(sales, products)
                    result = engine.answer(question)
                except LLMError as e:
                    result = {"sql": None, "result_df": None, "answer_text": f"⚠️ {e}", "status": "config_error"}
                except Exception as e:  # noqa: BLE001
                    result = {
                        "sql": None, "result_df": None,
                        "answer_text": f"⚠️ Something went wrong answering that: {e}",
                        "status": "error",
                    }
            st.markdown(result["answer_text"])
            if result.get("sql"):
                with st.expander("🔎 Show the SQL query & source rows used for this answer"):
                    st.code(result["sql"], language="sql")
                    if result.get("result_df") is not None and not result["result_df"].empty:
                        st.dataframe(result["result_df"], use_container_width=True)
                    else:
                        st.caption("No rows matched this query.")
        st.session_state.chat_history.append({"question": question, **result})

# ---------------- Dashboard tab ----------------
with tab_dashboard:
    kpis = insights.build_kpis(sales, products)
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total Revenue", f"£{kpis['total_revenue']:,.0f}")
    c2.metric("Total Orders", f"{kpis['total_orders']:,}")
    c3.metric("Avg Order Value", f"£{kpis['avg_order_value']:,.2f}")
    c4.metric("Overdue Value", f"£{kpis['overdue_value']:,.0f}")

    c5, c6, c7 = st.columns(3)
    c5.metric("Orders below expected min price", kpis["below_min_price_orders"])
    c6.metric("Rows with Total_Sales discrepancies", kpis["discrepancy_rows"])
    c7.metric("Negative-value anomalies (excluded above)", kpis["negative_anomaly_rows"])

    st.markdown("---")
    col_a, col_b = st.columns(2)
    with col_a:
        st.subheader("Revenue by Region")
        st.bar_chart(insights.revenue_by_region(sales).set_index("Region"))
    with col_b:
        st.subheader("Revenue by Channel")
        st.bar_chart(insights.revenue_by_channel(sales).set_index("Channel"))

    col_c, col_d = st.columns(2)
    with col_c:
        st.subheader("Revenue by Sales Rep")
        st.bar_chart(insights.revenue_by_rep(sales).set_index("Sales Rep"))
    with col_d:
        st.subheader("Payment Status Breakdown")
        st.dataframe(insights.payment_status_breakdown(sales), use_container_width=True)

# ---------------- Data quality tab ----------------
with tab_quality:
    st.subheader("What the assistant automatically cleaned")
    st.markdown(
        "- **Regions**, **sales reps**, **sales channels**, and **payment statuses** were "
        "normalized from case/spelling/abbreviation variants to a canonical set.\n"
        "- **Dates** were parsed across multiple formats (`2024-11-14`, `15-Oct-25`, `06/02/2024`, ...).\n"
        "- **Quantities and prices** entered as text (`'five units'`, `'£445.20'`, `'445.20 GBP'`) were parsed to numbers.\n"
        "- **Product names** are resolved via the reliable `Product_ID` join key, not the messy free-text name.\n"
        "- Rows where the recorded `Total_Sales` doesn't match `Quantity × Unit_Price` are flagged, not silently corrected.\n"
        "- Rows with physically impossible negative quantities/prices (e.g. `-500` units) are flagged and "
        "excluded from the dashboard's revenue totals, but kept in the raw data for audit.\n"
        "- Anything that couldn't be confidently resolved (e.g. compass-direction region codes like `'E. UK'`) "
        "is labelled `Ambiguous:` / `Unmapped:` rather than guessed."
    )
    st.markdown("---")
    st.subheader(f"Full data-quality log ({len(quality_log)} flagged values)")
    if len(quality_log):
        st.dataframe(quality_log, use_container_width=True)
    else:
        st.info("No data-quality issues were logged.")
