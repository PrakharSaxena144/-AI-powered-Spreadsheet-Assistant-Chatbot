"""
core/data_cleaning.py
---------------------
All the "messy data" handling lives here, in one auditable place.

Design principle (per the challenge brief): NEVER silently guess when the
data is genuinely ambiguous or invalid. If something can't be confidently
resolved, it is labelled clearly (e.g. "Unmapped: ...") and logged to the
data-quality report instead of being force-mapped to a canonical value.
This keeps the assistant honest and defensible under scrutiny.
"""

import re
import pandas as pd
from rapidfuzz import process, fuzz

# --------------------------------------------------------------------------
# Canonical value tables (derived by inspecting the actual dataset provided)
# --------------------------------------------------------------------------

REGION_CANON = ["Cornwall", "East Anglia", "Midlands", "Sussex", "Yorkshire"]
REGION_ALIASES = {
    "cornwall": "Cornwall", "crnwl": "Cornwall",
    "east anglia": "East Anglia", "eest anglia": "East Anglia",
    "midlands": "Midlands", "mdlnds": "Midlands",
    "sussex": "Sussex", "ssx": "Sussex",
    "yorkshire": "Yorkshire", "yorks": "Yorkshire",
}

CHANNEL_CANON = ["Retail", "Online", "Distributor", "Marketplace", "Corporate"]
CHANNEL_ALIASES = {
    "retail": "Retail", "retail store": "Retail", "store": "Retail",
    "online": "Online", "e-com": "Online", "ecommerce": "Online", "e commerce": "Online",
    "distributor": "Distributor", "dist.": "Distributor", "dist": "Distributor",
    "channel partner": "Distributor",
    "marketplace": "Marketplace", "mktplace": "Marketplace", "amazon/flipkart": "Marketplace",
    "corporate": "Corporate", "corp": "Corporate", "b2b": "Corporate", "enterprise": "Corporate",
}

STATUS_CANON = ["Paid", "Unpaid", "Overdue", "Partial", "Pending", "Unknown"]
STATUS_ALIASES = {
    "paid": "Paid", "payment received": "Paid", "received": "Paid",
    "unpaid": "Unpaid", "not paid": "Unpaid",
    "overdue": "Overdue", "over due": "Overdue", "past due": "Overdue",
    "partial": "Partial", "part paid": "Partial", "partially paid": "Partial",
    "pending": "Pending",
    "none": "Unknown", "nan": "Unknown", "": "Unknown",
}

# The 10 known reps (surname is the reliable anchor for fuzzy/initial matching)
REP_CANON = [
    "Amelia Foster", "Charlotte Hughes", "Daniel Carter", "Emily Clarke",
    "Grace Wilson", "Henry Walker", "James Whitfield", "Oliver Bennett",
    "Sophie Hartley", "Thomas Harrison",
]
REP_SURNAME_MAP = {n.split()[-1].lower(): n for n in REP_CANON}
REP_FIRSTNAME_MAP = {n.split()[0].lower(): n for n in REP_CANON}

WORD_NUMBERS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
}

DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%d-%b-%y", "%d-%b-%Y", "%d.%m.%Y")


def _norm(s):
    if pd.isna(s):
        return ""
    return re.sub(r"\s+", " ", str(s).strip().lower())


# --------------------------------------------------------------------------
# Individual column resolvers
# --------------------------------------------------------------------------

def resolve_categorical(raw_value, alias_map, canon_list, quality_log, field_name, fuzzy_threshold=82):
    """Normalize -> alias dict lookup -> fuzzy fallback -> flag as unmapped."""
    key = _norm(raw_value)
    key = re.sub(r"\s*(zone|-1)\s*$", "", key).strip()  # strip decorative suffixes
    if key in alias_map:
        return alias_map[key]
    if key == "":
        quality_log.append({"field": field_name, "raw_value": raw_value, "reason": "empty/missing"})
        return "Unknown"
    if field_name == "Region" and re.fullmatch(r"[nsew]\.?\s*uk", key):
        # Compass-direction codes (e.g. "E. UK") cannot be reliably mapped to one
        # of the 5 named regions without guessing - surfaced as ambiguous rather
        # than silently assigned.
        quality_log.append({
            "field": field_name, "raw_value": raw_value,
            "reason": "ambiguous compass-direction code, cannot map to a named region without guessing"
        })
        return f"Ambiguous: {raw_value}"
    match = process.extractOne(key, alias_map.keys(), scorer=fuzz.token_sort_ratio)
    if match and match[1] >= fuzzy_threshold:
        return alias_map[match[0]]
    quality_log.append({"field": field_name, "raw_value": raw_value, "reason": "no confident match"})
    return f"Unmapped: {raw_value}"


def resolve_rep(raw_value, quality_log):
    key = _norm(raw_value)
    key_compact = key.replace(".", "").strip()
    tokens = key_compact.split()
    if not tokens:
        quality_log.append({"field": "Sales_Rep", "raw_value": raw_value, "reason": "empty"})
        return "Unknown"
    # try surname as last token, or single-token entries (surname-only / first-name-only)
    for tok in [tokens[-1]] + tokens:
        if tok in REP_SURNAME_MAP:
            return REP_SURNAME_MAP[tok]
    # try "Firstname + surname-initial" pattern, e.g. "Thomas H", "James W"
    if tokens[0] in REP_FIRSTNAME_MAP:
        candidate = REP_FIRSTNAME_MAP[tokens[0]]
        if len(tokens) == 1:
            return candidate
        last_tok = tokens[-1]
        surname = candidate.split()[-1].lower()
        if len(last_tok) == 1 and surname.startswith(last_tok):
            return candidate
        if surname.startswith(last_tok) or last_tok.startswith(surname[:3]):
            return candidate
    # fuzzy fallback against full canonical names
    match = process.extractOne(key_compact, [n.lower() for n in REP_CANON], scorer=fuzz.token_sort_ratio)
    if match and match[1] >= 75:
        return REP_CANON[[n.lower() for n in REP_CANON].index(match[0])]
    quality_log.append({"field": "Sales_Rep", "raw_value": raw_value, "reason": "no confident match"})
    return f"Unmapped: {raw_value}"


def parse_date_safe(raw_value):
    if pd.isna(raw_value):
        return pd.NaT
    if isinstance(raw_value, pd.Timestamp):
        return raw_value
    s = str(raw_value).strip()
    for fmt in DATE_FORMATS:
        try:
            return pd.to_datetime(s, format=fmt)
        except (ValueError, TypeError):
            continue
    return pd.to_datetime(s, dayfirst=True, errors="coerce")


def parse_price_safe(raw_value, field_name, quality_log):
    """Handles currency-prefixed/suffixed and unavailable price strings, e.g.
    '£445.20', '445.20 GBP', 'N/A Price'."""
    if isinstance(raw_value, (int, float)) and not pd.isna(raw_value):
        return float(raw_value)
    if isinstance(raw_value, str):
        m = re.search(r"\d+(\.\d+)?", raw_value)
        if m:
            return float(m.group())
    quality_log.append({"field": field_name, "raw_value": raw_value, "reason": "unparseable price"})
    return None


def parse_quantity_safe(raw_value, quality_log):
    if isinstance(raw_value, (int, float)) and not pd.isna(raw_value):
        return float(raw_value)
    if isinstance(raw_value, str):
        s = raw_value.strip().lower()
        m = re.search(r"\d+(\.\d+)?", s)
        if m:
            return float(m.group())
        for word, num in WORD_NUMBERS.items():
            if word in s:
                return float(num)
    quality_log.append({"field": "Quantity", "raw_value": raw_value, "reason": "unparseable quantity"})
    return None


# --------------------------------------------------------------------------
# Main entry point
# --------------------------------------------------------------------------

def clean_dataset(sales_raw: pd.DataFrame, products_raw: pd.DataFrame):
    """
    Returns (sales_clean, products_clean, quality_log_df)

    sales_clean gains these columns beyond the originals:
      Order_Date_Clean, Region_Clean, Sales_Rep_Clean, Sales_Channel_Clean,
      Payment_Status_Clean, Quantity_Clean, Unit_Price_Clean, Total_Sales_Clean,
      Total_Sales_Expected, Total_Sales_Discrepancy_Flag, Product_Name_Mismatch_Flag
    """
    sales = sales_raw.copy()
    products = products_raw.copy()
    quality_log = []

    sales["Order_Date_Clean"] = sales["Order_Date"].apply(parse_date_safe)
    sales["Region_Clean"] = sales["Region"].apply(
        lambda v: resolve_categorical(v, REGION_ALIASES, REGION_CANON, quality_log, "Region")
    )
    sales["Sales_Rep_Clean"] = sales["Sales_Rep"].apply(lambda v: resolve_rep(v, quality_log))
    sales["Sales_Channel_Clean"] = sales["Sales_Channel"].apply(
        lambda v: resolve_categorical(v, CHANNEL_ALIASES, CHANNEL_CANON, quality_log, "Sales_Channel")
    )
    sales["Payment_Status_Clean"] = sales["Payment_Status"].apply(
        lambda v: resolve_categorical(v, STATUS_ALIASES, STATUS_CANON, quality_log, "Payment_Status")
    )
    sales["Quantity_Clean"] = pd.to_numeric(
        sales["Quantity"].apply(lambda v: parse_quantity_safe(v, quality_log)), errors="coerce"
    )
    sales["Unit_Price_Clean"] = pd.to_numeric(
        sales["Unit_Price"].apply(lambda v: parse_price_safe(v, "Unit_Price", quality_log)), errors="coerce"
    )
    sales["Total_Sales_Clean"] = pd.to_numeric(
        sales["Total_Sales"].apply(lambda v: parse_price_safe(v, "Total_Sales", quality_log)), errors="coerce"
    )

    # Cross-sheet ground truth: Product_ID is an exact key, so use it for joins
    # (do NOT rely on the free-text Product_Name_Raw for matching).
    name_lookup = products.set_index("Product_ID_Master")["Product_Name_Standard"].to_dict()
    sales["Product_Name_Standard"] = sales["Product_ID"].map(name_lookup)

    def name_mismatch(row):
        std = row["Product_Name_Standard"]
        raw = row["Product_Name_Raw"]
        if pd.isna(std) or pd.isna(raw):
            return True
        score = fuzz.token_sort_ratio(_norm(std), _norm(raw))
        if score < 55:
            quality_log.append({
                "field": "Product_Name_Raw", "raw_value": raw,
                "reason": f"raw name doesn't match Product_ID {row['Product_ID']} "
                          f"(expected '{std}') - possible mislabeled row"
            })
            return True
        return False

    sales["Product_Name_Mismatch_Flag"] = sales.apply(name_mismatch, axis=1)

    # Total_Sales integrity check
    sales["Total_Sales_Expected"] = (sales["Quantity_Clean"] * sales["Unit_Price_Clean"]).round(2)
    sales["Total_Sales_Discrepancy_Flag"] = (
        (sales["Total_Sales_Clean"] - sales["Total_Sales_Expected"]).abs() > 0.5
    )

    # Physically nonsensical values (negative quantity/price) are a distinct issue
    # from rounding discrepancies - flag rather than silently include in revenue totals.
    sales["Negative_Value_Anomaly_Flag"] = (
        (sales["Quantity_Clean"] < 0) | (sales["Unit_Price_Clean"] < 0) | (sales["Total_Sales_Clean"] < 0)
    )
    for _, row in sales[sales["Negative_Value_Anomaly_Flag"]].iterrows():
        quality_log.append({
            "field": "Quantity/Unit_Price/Total_Sales", "raw_value": row["Order_ID"],
            "reason": "negative value(s) recorded - physically implausible, excluded from KPI totals "
                      "in the dashboard but retained in raw data for audit"
        })

    quality_df = pd.DataFrame(quality_log)
    return sales, products, quality_df
