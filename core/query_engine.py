"""
core/query_engine.py
---------------------
The "RAG" core of the assistant, adapted for structured spreadsheet data:

  1. RETRIEVE : the LLM writes a SQL query against the cleaned tables
     (DuckDB), which we validate and execute. SQL, not embeddings, is the
     retrieval mechanism here - it is exact, auditable, and handles
     cross-sheet joins/aggregations correctly, which a text-chunk RAG
     approach cannot do reliably for numeric business questions.
  2. GROUND  : the actual returned rows are what get shown to the user
     and fed back to the LLM - the model never answers from memory.
  3. GENERATE: the LLM turns the retrieved rows into a plain-English,
     business-oriented answer that explicitly cites source rows
     (Order_IDs) and states uncertainty when the result is empty/partial.

Safety: only SELECT/WITH statements are allowed; one self-correction retry
is attempted if the first SQL fails to execute.
"""

import re
import duckdb
import pandas as pd

FORBIDDEN_KEYWORDS = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|ATTACH|COPY|PRAGMA|EXPORT|IMPORT|CALL)\b",
    re.IGNORECASE,
)

MAX_RESULT_ROWS_FOR_LLM = 40

SCHEMA_DESCRIPTION = """
You have exactly two tables available, both already cleaned:

TABLE sales  (one row per order line item; ~900 rows)
  Order_ID              TEXT   e.g. 'ORD-2024-00001'
  Order_Date_Clean      DATE   (NULL if the original date was invalid/missing)
  Customer_ID           TEXT
  Product_ID            TEXT   -- join key to products.Product_ID_Master
  Product_Name_Standard TEXT   -- clean canonical product name (use this, not raw)
  Sales_Rep_Clean       TEXT   -- one of the 10 canonical rep names
  Region_Clean          TEXT   -- one of: Cornwall, East Anglia, Midlands, Sussex, Yorkshire
                                   (or 'Ambiguous: ...' / 'Unmapped: ...' for unresolved originals)
  Sales_Channel_Clean   TEXT   -- one of: Retail, Online, Distributor, Marketplace, Corporate
  Payment_Status_Clean  TEXT   -- one of: Paid, Unpaid, Overdue, Partial, Pending, Unknown
  Quantity_Clean        DOUBLE (NULL if the original entry was unparseable)
  Unit_Price_Clean      DOUBLE (NULL if the original entry was unparseable)
  Total_Sales_Clean     DOUBLE (the sales value actually recorded, NULL if unparseable)
  Total_Sales_Expected  DOUBLE (= Quantity_Clean * Unit_Price_Clean; the mathematically correct value)
  Total_Sales_Discrepancy_Flag BOOLEAN (TRUE if recorded Total_Sales_Clean disagrees with the expected value)
  Product_Name_Mismatch_Flag   BOOLEAN (TRUE if the sales rep entered a product name that doesn't
                                          match this row's Product_ID - i.e. likely mislabeled data)
  Negative_Value_Anomaly_Flag  BOOLEAN (TRUE if Quantity/Unit_Price/Total_Sales was recorded as
                                          negative - physically implausible data entry error;
                                          exclude these rows from revenue totals unless the user
                                          specifically asks about anomalies/errors)

TABLE products  (one row per SKU; 52 rows)
  Product_ID_Master     TEXT   -- join key: sales.Product_ID = products.Product_ID_Master
  Product_Name_Standard TEXT
  Category              TEXT
  Sub_Category          TEXT
  Brand                 TEXT
  Supplier              TEXT
  Standard_Unit_Cost    DOUBLE
  Standard_List_Price   DOUBLE
  Expected_Min_Price    DOUBLE  -- floor price; sales below this should be flagged
  Expected_Max_Price    DOUBLE  -- ceiling price; sales above this are unusual
  Stock_Status          TEXT    -- Active, Stock-Out, Discontinued
  Seasonal_Flag         TEXT
"""

SQL_SYSTEM_PROMPT = f"""You are a precise SQL analyst for a UK electronics distributor.
Convert the user's plain-English business question into a single DuckDB SQL SELECT query.

{SCHEMA_DESCRIPTION}

Rules:
- Use ONLY the columns listed above. Never invent column names.
- Prefer the *_Clean columns over raw columns for filtering/grouping - the raw columns are messy.
- ALWAYS include Order_ID (or another identifying column) in the SELECT list when the question is
  about specific transactions, so the answer can be traced back to source rows.
- To compare a sale's price against a product's expected range, JOIN sales to products ON
  sales.Product_ID = products.Product_ID_Master.
- Write exactly ONE SQL statement. No comments, no markdown fences, no explanation - SQL only.
- Never write INSERT/UPDATE/DELETE/DROP or any statement that isn't a SELECT/WITH.
- If the question truly cannot be answered with the available columns, respond with exactly:
  NO_QUERY_POSSIBLE
"""

ANSWER_SYSTEM_PROMPT = """You are a business analyst assistant for NexaTech Distribution Ltd,
a UK electronics & IT accessories distributor. You answer finance/operations questions using
ONLY the query result data given to you - never invent numbers, rows, or facts not present in it.

Guidelines:
- Give a direct, concise, business-oriented answer first (numbers in GBP with the £ sign where relevant).
- Reference concrete evidence: mention specific Order_IDs, counts of rows, or column values from
  the data you were given, so the answer is verifiable.
- If the result set is empty, say plainly that no matching records were found, and suggest a
  reason (e.g. the filter may be too narrow, or the data may not cover that period).
- If the result set was truncated (only a sample shown), say so and give totals/aggregates if
  present rather than implying you've seen every row.
- If the question is ambiguous, note the assumption you made about how you interpreted it.
- Do not moralize or hedge excessively - be a confident, precise analyst, but never fabricate.
"""


def is_safe_select(sql: str) -> bool:
    stripped = sql.strip().rstrip(";")
    if not re.match(r"^\s*(SELECT|WITH)\b", stripped, re.IGNORECASE):
        return False
    if FORBIDDEN_KEYWORDS.search(stripped):
        return False
    if ";" in stripped:  # no stacked statements
        return False
    return True


class QueryEngine:
    def __init__(self, sales_df: pd.DataFrame, products_df: pd.DataFrame, llm):
        self.llm = llm
        self.con = duckdb.connect(database=":memory:")
        self.con.register("sales", sales_df)
        self.con.register("products", products_df)

    def _generate_sql(self, question: str, retry_error: str = None) -> str:
        prompt = f"Question: {question}"
        if retry_error:
            prompt += (
                f"\n\nYour previous SQL failed with this error:\n{retry_error}\n"
                "Fix the query and return only the corrected SQL."
            )
        raw = self.llm.complete(SQL_SYSTEM_PROMPT, prompt, temperature=0.0)
        sql = raw.strip()
        sql = re.sub(r"^```sql\s*|^```\s*|```$", "", sql, flags=re.MULTILINE).strip()
        return sql

    def answer(self, question: str) -> dict:
        """Returns a dict: {sql, result_df, answer_text, status}"""
        sql = self._generate_sql(question)

        if sql.strip().upper().startswith("NO_QUERY_POSSIBLE"):
            return {
                "sql": None,
                "result_df": None,
                "answer_text": (
                    "I can't answer that from the available data (Sales_Transactions and "
                    "Product_Master). Could you rephrase, or ask about sales, pricing, "
                    "payment status, regions, reps, or products instead?"
                ),
                "status": "no_query",
            }

        result_df, error = self._execute(sql)

        if error:
            # one self-correction attempt
            sql_retry = self._generate_sql(question, retry_error=error)
            result_df, error2 = self._execute(sql_retry)
            if error2:
                return {
                    "sql": sql_retry,
                    "result_df": None,
                    "answer_text": (
                        "I wasn't able to translate that into a valid query against the data "
                        f"after two attempts. Technical detail: {error2}\n\n"
                        "Try rephrasing your question more specifically (e.g. name a region, "
                        "date range, product, or rep)."
                    ),
                    "status": "sql_error",
                }
            sql = sql_retry

        answer_text = self._synthesize_answer(question, sql, result_df)
        return {
            "sql": sql,
            "result_df": result_df,
            "answer_text": answer_text,
            "status": "ok",
        }

    def _execute(self, sql: str):
        if not is_safe_select(sql):
            return None, "Generated SQL failed safety validation (must be a single read-only SELECT)."
        try:
            df = self.con.execute(sql).fetchdf()
            return df, None
        except Exception as e:  # noqa: BLE001 - surface any duckdb error to the retry loop
            return None, str(e)

    def _synthesize_answer(self, question: str, sql: str, result_df: pd.DataFrame) -> str:
        if result_df is None:
            return "No result could be computed."

        truncated = len(result_df) > MAX_RESULT_ROWS_FOR_LLM
        sample = result_df.head(MAX_RESULT_ROWS_FOR_LLM)
        data_block = sample.to_csv(index=False)

        prompt = (
            f"User question: {question}\n\n"
            f"SQL executed:\n{sql}\n\n"
            f"Result set ({len(result_df)} total row(s)"
            f"{', showing first ' + str(MAX_RESULT_ROWS_FOR_LLM) if truncated else ''}):\n"
            f"{data_block}\n\n"
            "Write the business-facing answer now."
        )
        return self.llm.complete(ANSWER_SYSTEM_PROMPT, prompt, temperature=0.2)
