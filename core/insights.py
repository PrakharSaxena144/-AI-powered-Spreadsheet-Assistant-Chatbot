"""
core/insights.py
------------------
Pre-computed, no-LLM-needed summary stats for the dashboard tab.
Gives instant business context and doubles as a demonstration that the
cleaning pipeline produces trustworthy aggregates.
"""

import pandas as pd


def build_kpis(sales: pd.DataFrame, products: pd.DataFrame) -> dict:
    clean_sales = sales[~sales["Negative_Value_Anomaly_Flag"]]
    total_revenue = clean_sales["Total_Sales_Clean"].sum()
    total_orders = len(sales)
    avg_order_value = clean_sales["Total_Sales_Clean"].mean()
    overdue_value = clean_sales.loc[clean_sales["Payment_Status_Clean"] == "Overdue", "Total_Sales_Clean"].sum()
    below_min_price_orders = 0
    if "Product_ID" in sales.columns:
        merged = sales.merge(products, left_on="Product_ID", right_on="Product_ID_Master", how="left")
        below_min_price_orders = int((merged["Unit_Price_Clean"] < merged["Expected_Min_Price"]).sum())

    return {
        "total_revenue": total_revenue,
        "total_orders": total_orders,
        "avg_order_value": avg_order_value,
        "overdue_value": overdue_value,
        "discrepancy_rows": int(sales["Total_Sales_Discrepancy_Flag"].sum()),
        "name_mismatch_rows": int(sales["Product_Name_Mismatch_Flag"].sum()),
        "below_min_price_orders": below_min_price_orders,
        "negative_anomaly_rows": int(sales["Negative_Value_Anomaly_Flag"].sum()),
    }


def revenue_by_region(sales: pd.DataFrame) -> pd.DataFrame:
    clean_sales = sales[~sales["Negative_Value_Anomaly_Flag"]]
    return (
        clean_sales.groupby("Region_Clean")["Total_Sales_Clean"]
        .sum()
        .sort_values(ascending=False)
        .reset_index()
        .rename(columns={"Region_Clean": "Region", "Total_Sales_Clean": "Revenue"})
    )


def revenue_by_channel(sales: pd.DataFrame) -> pd.DataFrame:
    clean_sales = sales[~sales["Negative_Value_Anomaly_Flag"]]
    return (
        clean_sales.groupby("Sales_Channel_Clean")["Total_Sales_Clean"]
        .sum()
        .sort_values(ascending=False)
        .reset_index()
        .rename(columns={"Sales_Channel_Clean": "Channel", "Total_Sales_Clean": "Revenue"})
    )


def revenue_by_rep(sales: pd.DataFrame) -> pd.DataFrame:
    clean_sales = sales[~sales["Negative_Value_Anomaly_Flag"]]
    return (
        clean_sales.groupby("Sales_Rep_Clean")["Total_Sales_Clean"]
        .sum()
        .sort_values(ascending=False)
        .reset_index()
        .rename(columns={"Sales_Rep_Clean": "Sales Rep", "Total_Sales_Clean": "Revenue"})
    )


def payment_status_breakdown(sales: pd.DataFrame) -> pd.DataFrame:
    clean_sales = sales[~sales["Negative_Value_Anomaly_Flag"]]
    return (
        clean_sales.groupby("Payment_Status_Clean")["Total_Sales_Clean"]
        .agg(["count", "sum"])
        .reset_index()
        .rename(columns={"Payment_Status_Clean": "Status", "count": "Orders", "sum": "Value"})
        .sort_values("Value", ascending=False)
    )
