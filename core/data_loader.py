"""
core/data_loader.py
--------------------
Loads the NexaTech workbook and applies the cleaning pipeline.
"""

import pandas as pd
from core.data_cleaning import clean_dataset

# Some source extracts of this workbook have a corrupted first header cell
# (reads as a stray "F" instead of "Order_ID"). We repair known header quirks
# here rather than silently failing downstream.
HEADER_REPAIRS = {
    "Sales_Transactions": {"F": "Order_ID"},
}

REQUIRED_SALES_COLUMNS = {
    "Order_ID", "Order_Date", "Customer_ID", "Product_ID", "Product_Name_Raw",
    "Sales_Rep", "Region", "Sales_Channel", "Quantity", "Unit_Price",
    "Total_Sales", "Payment_Status",
}
REQUIRED_PRODUCT_COLUMNS = {
    "Product_ID_Master", "Product_Name_Standard", "Category", "Sub_Category",
    "Brand", "Supplier", "Standard_Unit_Cost", "Standard_List_Price",
    "Expected_Min_Price", "Expected_Max_Price", "Stock_Status", "Seasonal_Flag",
}


def load_workbook(file_like_or_path):
    """Reads the two required sheets and repairs known header issues."""
    xls = pd.ExcelFile(file_like_or_path)
    sheet_names = xls.sheet_names

    def find_sheet(target):
        for name in sheet_names:
            if name.strip().lower() == target.lower():
                return name
        raise ValueError(f"Required sheet '{target}' not found. Found sheets: {sheet_names}")

    sales_sheet = find_sheet("Sales_Transactions")
    product_sheet = find_sheet("Product_Master")

    sales_raw = pd.read_excel(xls, sales_sheet)
    products_raw = pd.read_excel(xls, product_sheet)

    sales_raw = sales_raw.rename(columns=HEADER_REPAIRS.get("Sales_Transactions", {}))

    missing_sales = REQUIRED_SALES_COLUMNS - set(sales_raw.columns)
    missing_prod = REQUIRED_PRODUCT_COLUMNS - set(products_raw.columns)
    if missing_sales:
        raise ValueError(f"Sales_Transactions is missing expected columns: {missing_sales}")
    if missing_prod:
        raise ValueError(f"Product_Master is missing expected columns: {missing_prod}")

    return sales_raw, products_raw


def load_and_clean(file_like_or_path):
    """Full pipeline: load -> clean -> return (sales_clean, products_clean, quality_log)."""
    sales_raw, products_raw = load_workbook(file_like_or_path)
    sales_clean, products_clean, quality_log = clean_dataset(sales_raw, products_raw)
    return sales_clean, products_clean, quality_log
