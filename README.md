# 💷 NexaTech Finance Insight Assistant

> **Explainable AI for spreadsheet-grounded finance and operations analytics**  
> Ask business questions in plain English. Get answers backed by executed SQL, real source rows, and an auditable trail.

![Python](https://img.shields.io/badge/Python-3.10-3776AB?logo=python&logoColor=white)
![Streamlit](https://img.shields.io/badge/Streamlit-App-FF4B4B?logo=streamlit&logoColor=white)
![DuckDB](https://img.shields.io/badge/DuckDB-SQL-FFF000)
![LLM](https://img.shields.io/badge/LLM-Groq%20%7C%20Gemini-F55036)

---

## 📌 Overview

Finance and Operations teams often know that an answer exists **somewhere in a spreadsheet**. Finding it still means filtering columns, resolving inconsistent labels, joining reference sheets, checking calculations, and validating the result before it can be trusted.

**NexaTech Finance Insight Assistant** turns that workflow into a conversation.

> *“How much did we sell in Cornwall last November?”*  
> *“Which invoices are still overdue?”*  
> *“Which products were sold below expected minimum pricing?”*  
> *“Show me the orders behind this number.”*

The assistant cleans messy spreadsheet data, translates a question into a **read-only SQL query**, executes it against real data, and explains the result in plain English. The SQL and supporting rows remain visible for verification.

> **A finance answer should not merely sound correct — it should be traceable, reproducible, and defensible.**

---

## 🎯 Challenge

Built for the **E1 Engineering & Product Challenge — Spreadsheet Assistant Chatbot**, using a UK electronics and IT accessories distribution dataset for FY 2024–2025.

The solution is designed to:

- provide a natural-language interface for business users;
- ground answers in original spreadsheet data;
- handle inconsistent values automatically;
- reason across `Sales_Transactions` and `Product_Master`;
- communicate uncertainty rather than invent answers;
- expose evidence behind finance and business decisions.

---

## 💡 Why SQL-Grounded RAG Instead of Embedding Rows?

Classic RAG is excellent for unstructured text:

```text
Documents → Chunks → Embeddings → Similarity Search → LLM Answer
```

Financial spreadsheets need exact operations: sums, counts, date filters, grouped revenue, pricing comparisons, anomaly exclusions, and cross-sheet joins. “Approximately similar” rows are not enough for a finance number.

This project therefore uses the cleaned tables as the retrieval corpus:

```text
Business Question
       ↓
Schema-Aware LLM
       ↓
Read-Only SQL Generation
       ↓
Safety Validation
       ↓
DuckDB Execution on Real Data
       ↓
Self-Correction on Query Error
       ↓
Actual Result Rows
       ↓
Grounded Plain-English Answer
       ↓
Visible SQL + Source Rows
```

**The SQL query becomes the assistant’s audit trail.**

---

## 🏦 Finance-First Design

| Finance requirement | Project response |
|---|---|
| **Accuracy** | Numeric answers are computed by DuckDB from actual rows |
| **Traceability** | Generated SQL and supporting rows are shown |
| **Data quality** | Cleaning decisions and anomaly flags are explicit |
| **Conservatism** | Ambiguous values are flagged instead of guessed |
| **Reproducibility** | Queries can be inspected and independently re-run |
| **Safety** | Only a single read-only `SELECT` / `WITH` statement is accepted |
| **Resilience** | Failed SQL gets one error-aware self-correction retry |
| **Cross-sheet control** | Product pricing and metadata use exact `Product_ID` joins |

---

## 📊 Dataset

| Sheet | Scale | Purpose |
|---|---:|---|
| `Sales_Transactions` | 900 rows | Orders, dates, customers, products, reps, regions, channels, quantity, pricing, totals, payment status |
| `Product_Master` | 52 rows | Canonical product details, category, supplier, expected price bands, stock and seasonality |

**Coverage:** FY 2024–2025 · GBP (£) · UK regions · multi-channel B2B/B2C distribution.

The data is intentionally messy to reflect realistic operational spreadsheet problems.

---

## 🔍 Data Quality Findings & Controls

> **Normalise what can be confidently resolved. Flag what cannot. Preserve raw evidence for audit.**

| Data issue | Example | Treatment |
|---|---|---|
| Region typos and variants | `crnwl`, `SSX`, `Midlands Zone` | Alias mapping + fuzzy matching |
| Ambiguous compass regions | `E. UK`, `N. UK` | Labelled `Ambiguous:` — never guessed |
| Rep name variants | `Thomas H`, `A. Foster` | Canonical resolver using known reps |
| Channel/status variants | `B2B`, `Past Due`, `received` | Alias dictionaries + fuzzy fallback |
| Text quantities | `five units`, `—` | Parse when valid; otherwise `NULL`, not zero |
| Currency-formatted values | `£445.20`, `445.20 GBP` | Numeric extraction; invalid values flagged |
| Mixed date formats | ISO, UK slash dates, text months | Explicit multi-format parsing |
| Invalid dates | impossible day/month values | Rejected rather than reinterpreted |
| Product name vs ID mismatch | wrong name attached to an ID | Exact `Product_ID` trusted; mismatch flagged |
| Recorded total mismatch | `Total ≠ Quantity × Price` | Both values preserved; discrepancy flag raised |
| Negative sales anomalies | physically implausible values | Retained for audit; excluded from clean KPIs |

### Material quality findings

- **127** orders where recorded `Total_Sales` differs from `Quantity × Unit_Price`
- **49** product-name / product-ID mismatches
- **13** orders priced below the product’s expected minimum
- **5** negative-value anomalies, including one exceptionally large negative row

These issues can directly distort revenue reporting, pricing controls, commissions, and management decisions.

---

## 📈 Key Business Insights

| KPI | Result |
|---|---:|
| **Clean revenue** | **£1,490,229.45** |
| **Total orders** | **900** |
| **Average order value** | **£1,665.06** |
| **Currently overdue value** | **£73,313.10** |
| **Total mismatch orders** | **127** |
| **Product name/ID mismatches** | **49** |
| **Below-minimum-price orders** | **13** |

### Management-level observations

- **Sussex (~£583k)** and **Yorkshire (~£555k)** together contribute more than **75% of clean regional revenue**.
- More than **£590k** is associated with **Overdue + Partial + Unpaid** payment states — a clear working-capital and collections focus.
- **Distributor (~£573.6k)** and **Marketplace (~£468.8k)** are the two largest revenue channels.
- **Thomas Harrison (~£516k)** and **Emily Clarke (~£464k)** are the top two sales representatives by clean revenue.
- A very large negative row can materially distort rep-level reporting, showing why anomaly-aware KPIs are necessary.

---

## 🧠 How It Works

1. **Clean and standardise** — `core/data_cleaning.py` normalises regions, reps, channels, statuses, dates, quantities, and currency fields while preserving audit flags.
2. **Generate SQL** — the LLM receives the exact cleaned schema and produces one DuckDB query.
3. **Validate** — destructive SQL, DDL/DML, stacked statements, and non-read-only patterns are blocked.
4. **Execute** — DuckDB runs validated SQL against cleaned pandas DataFrames.
5. **Self-correct once** — if execution fails, the database error is returned for one constrained retry.
6. **Ground the answer** — the final explanation is generated from executed result rows, not model memory.
7. **Show evidence** — users can inspect SQL, result rows, and order references.

---

## 🧾 Example Audit Flow

**Question**

> How much revenue is currently overdue in Cornwall?

**Generated SQL pattern**

```sql
SELECT
    Order_ID,
    Sales_Rep_Clean,
    Total_Sales_Clean,
    Order_Date_Clean
FROM sales
WHERE Region_Clean = 'Cornwall'
  AND Payment_Status_Clean = 'Overdue'
  AND NOT Negative_Value_Anomaly_Flag;
```

The answer is generated from returned rows, while the user can inspect the query and source records.

**The reviewer does not have to trust the AI’s confidence; they can inspect its working.**

---

## 🖥️ Product Experience

- **💬 Chat** — ask business questions and inspect the SQL and rows behind each answer.
- **📊 Insights Dashboard** — deterministic KPIs and breakdowns calculated directly from cleaned data, with no LLM required.
- **🧹 Data Quality Report** — review anomalies, mismatches, ambiguous values, and cleaning decisions affecting reporting quality.

---

## 🛠️ Technology Stack

| Layer | Technology | Why |
|---|---|---|
| UI | Streamlit | Interactive analytics and simple cloud deployment |
| Data processing | pandas | Reliable tabular transformation |
| Fuzzy resolution | rapidfuzz | Confidence-aware matching for messy labels |
| Query engine | DuckDB | Fast in-memory SQL over DataFrames |
| LLM | Groq / Gemini | Natural-language-to-SQL and grounded explanation |
| Visual analytics | matplotlib | Reproducible dashboard charts |

---

## 🚀 Quick Start

**Requirements:** Python **3.10** and a Groq or Gemini API key.

```bash
git clone <your-repository-url>
cd <repository-folder>
```

### Windows

```bat
setup.bat
```

Add your key to the generated `.env`:

```env
LLM_PROVIDER=groq
GROQ_API_KEY=gsk_your_key_here
```

Launch:

```bat
run.bat
```

Open `http://localhost:8501`.

> The sample workbook is bundled. A compatible `.xlsx` can also be uploaded from the sidebar.

---

## 📁 Project Structure

```text
app.py
├── core/
│   ├── data_loader.py
│   ├── data_cleaning.py
│   ├── query_engine.py
│   ├── llm_provider.py
│   └── insights.py
├── data/
│   └── RAG_data_sample_UK.xlsx
├── requirements.txt
├── .env.example
├── setup.bat
└── run.bat
```

---

## 🔐 Security & Deployment

- `.env` is excluded from Git and must never be committed.
- `venv/` is excluded from the repository.
- Streamlit Cloud secrets belong in the deployment **Secrets** panel.
- SQL execution is constrained to validated read-only queries.

Example deployment secrets:

```toml
LLM_PROVIDER = "groq"
GROQ_API_KEY = "your_private_key"
```

---

## ⚠️ Limitations & Next Steps

- Ambiguous compass-direction regions remain excluded rather than guessed; authoritative source mapping is needed.
- The SQL self-correction loop currently permits one retry.
- A production version should log failed queries and validation events.
- Controlled write-back could turn the assistant into a broader **finance data-quality workflow**.
- Further governance could add role-based access, query logging, approvals, and controlled metric definitions.

---

## 🏁 Closing Perspective

This project is finance-oriented not simply because the spreadsheet contains sales values.

It is finance-oriented because the assistant behaves the way a finance function needs an AI system to behave:

- **show the calculation path;**
- **preserve source evidence;**
- **surface data-quality risk;**
- **avoid silent assumptions;**
- **make every important number defensible.**

> **From messy spreadsheet to auditable decision support — without asking the business user to become an analyst first.**

---

## 📄 License

Developed as a hackathon challenge submission. Add your preferred license before external reuse or distribution.
