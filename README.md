# NexaTech Spreadsheet Insight Assistant

A finance & operations chatbot for the "Spreadsheet Assistant Chatbot" hackathon brief.
Upload the NexaTech workbook, ask plain-English questions, get answers that are always
traceable back to real rows in the data — never invented.

> **Why this isn't built like the sample `PDF_chat` project:** that project embeds PDF
> *text* into a vector store (FAISS) and lets an LLM answer from retrieved text chunks.
> That works for documents, but for a spreadsheet full of numbers, dates, and cross-sheet
> joins, embeddings are the wrong retrieval tool — they can't reliably compute "total
> revenue in Cornwall" or "orders below the expected minimum price." Instead, this project
> lets the LLM write a **SQL query** against the cleaned data, executes it for real, and
> only then asks the LLM to explain the actual result in plain English. This is more
> accurate, fully auditable (you can see the exact SQL used), and far lighter to install.

---

## 1. What's inside

```
app.py                     Streamlit app (chat + dashboard + data-quality report)
core/
  data_loader.py           Loads the workbook, repairs known header issues
  data_cleaning.py         All messy-data normalization logic (see below)
  query_engine.py          NL -> SQL -> execute -> NL answer, with source-row grounding
  llm_provider.py          Swappable free LLM backend (Groq or Gemini)
  insights.py              No-LLM dashboard KPIs/aggregates
data/
  RAG_data_sample_UK.xlsx  The dataset you provided, bundled so it runs out of the box
requirements.txt
.env.example
setup.bat / run.bat        Windows helper scripts
```

## 2. Requirements

- **Python 3.10** is what this is built and tested against — use your
  `D:\Users\LENOVO\AppData\Local\Programs\Python\Python310\python.exe` install
  (run via `py -3.10`). Python 3.12 also works fine if you'd rather use that one.
  **Avoid Python 3.14** for this project — it's very new, and some dependencies here
  (`duckdb`, `google-generativeai`) don't reliably ship pre-built wheels for it yet, which
  is a common cause of installs silently failing or falling back to broken source builds.
- A **free** LLM API key (no credit card): either
  - [Groq](https://console.groq.com/keys) (recommended — very fast, generous free tier), or
  - [Google AI Studio / Gemini](https://aistudio.google.com/apikey) (also free tier)

## 3. Setup (Windows)

```
setup.bat
```

This creates a virtual environment with Python 3.10 (via `py -3.10`), installs
everything from `requirements.txt`, and creates a `.env` file for you from the
template. If `py -3.10` doesn't resolve on your machine (the `py` launcher isn't
always registered for every install), run `setup_alt_direct_path.bat` instead —
it points directly at the Python 3.10 path you listed.

Then open the new `.env` file and paste in your API key:

```
LLM_PROVIDER=groq
GROQ_API_KEY=gsk_your_key_here
```

(If you'd rather use Gemini, set `LLM_PROVIDER=gemini` and fill in `GOOGLE_API_KEY` instead.)

## 4. Run

```
run.bat
```

This opens the app at `http://localhost:8501`. The bundled sample workbook loads
automatically — or upload your own `.xlsx` with the same two sheets from the sidebar.

## 5. Manual setup (macOS/Linux, or if you don't want to use the .bat files)

```bash
python3.10 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env       # then edit .env and add your API key
streamlit run app.py
```

---

## 6. How it answers a question (architecture)

1. **Clean once, up front** (`data_cleaning.py`): regions, sales-rep names, sales
   channels, and payment statuses are normalized from spelling/case/abbreviation
   variants into a canonical set. Dates and numeric fields (which contain text like
   `'five units'` or `'£445.20'`) are parsed defensively. Anything genuinely ambiguous
   (e.g. a region logged as `'E. UK'`) is labelled `Ambiguous:` rather than guessed —
   see the **Data Quality Report** tab in the app for the full list.
2. **Retrieve via SQL, not embeddings** (`query_engine.py`): the question is sent to
   the LLM along with the exact schema of the two cleaned tables. The LLM writes one
   `SELECT` query (DuckDB dialect), which is validated (read-only, single statement,
   no destructive keywords) and executed against the real data. If it fails, the model
   gets one chance to self-correct using the actual database error.
3. **Answer only from the retrieved rows**: the executed result — not the LLM's
   memory — is fed back to the model to produce the final natural-language answer,
   with explicit references to `Order_ID`s or row counts so every claim is checkable.
4. **Transparency**: every chat answer has a "Show the SQL query & source rows"
   expander, so you can see exactly why the assistant said what it said — this
   directly addresses the brief's "stand by your decisions" requirement.

## 7. Specific messy-data handling (for defending under scrutiny)

| Issue in the data | How it's handled |
|---|---|
| Region typos/case/abbreviations (`'Crnwl'`, `'SUSSEX'`, `'Sussex-1'`) | Normalized to 5 canonical regions via alias table + fuzzy match |
| Region compass codes (`'E. UK'`, `'N. UK'`...) | **Not guessed** — labelled `Ambiguous:` since they can't be confidently mapped to one of the 5 named regions |
| Sales rep name variants (`'A. Foster'`, `'AMELIA FOSTER'`, `'Amelia  Foster'`) | Resolved to the 10 canonical rep names via surname/first-name/initial matching + fuzzy fallback |
| Sales channel variants (`'CORP'`, `'Dist.'`, `'E-Com'`) | Normalized to 5 canonical channels via alias table |
| Payment status variants (`'received'`, `'Over Due'`, `'Part Paid'`) | Normalized to Paid/Unpaid/Overdue/Partial/Pending |
| Quantity as text (`'five units'`, `'—'`) | Parsed to numbers where possible; unparseable values are `NULL`, not zero |
| Prices with currency text (`'£445.20'`, `'445.20 GBP'`, `'N/A Price'`) | Currency stripped and parsed; unparseable values are `NULL`, not a guess |
| Dates in multiple formats (`2024-11-14`, `15-Oct-25`, `06/02/2024`) | Parsed across explicit format list, falling back to flexible parsing |
| Genuinely invalid dates (`13/13/2024`, `31-02-2025`, `'TBD'`) | Correctly flagged as missing (`NaT`), not silently coerced |
| Product name typed inconsistently per rep | **Not used for joins** — `Product_ID` is the reliable key; `Product_Name_Standard` from `Product_Master` is used for display |
| Rows where the raw product name doesn't match its `Product_ID` at all | Flagged as `Product_Name_Mismatch_Flag` (likely a rep data-entry error) |
| `Total_Sales` not equal to `Quantity × Unit_Price` | Flagged as `Total_Sales_Discrepancy_Flag`, both values kept for audit |
| Negative quantities/prices (e.g. `-500` units) | Flagged as `Negative_Value_Anomaly_Flag` and excluded from dashboard revenue totals (but retained in raw data) |

## 8. Example questions to try

- "How much did we sell in Cornwall last November?"
- "Which invoices are still overdue, and what's the total value?"
- "Which orders were sold below the expected minimum price?"
- "Who is our top-performing sales rep by revenue?"
- "Show me orders where the recorded total doesn't match quantity times unit price."
- "What's our total revenue by sales channel?"

## 9. Troubleshooting

- **"GROQ_API_KEY is not set"** — you haven't filled in `.env`. Copy `.env.example`
  to `.env` and paste in a free key.
- **`pip install` fails on a package** — you're very likely on Python 3.14. Re-run
  `setup.bat` (or `setup_alt_direct_path.bat`), which use your Python 3.10 install instead.
- **Port already in use** — another Streamlit app is running; close it, or run
  `streamlit run app.py --server.port 8502`.
