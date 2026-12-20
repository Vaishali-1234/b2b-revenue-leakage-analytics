"""
03_build_excel_workbook.py
--------------------------
Generates a multi-sheet, formula-driven executive Excel workbook
(`outputs/B2B_Revenue_Leakage_NRR_and_AR_Workbook.xlsx`):
  1. Executive_Revenue_Summary
  2. Cohort_NRR_Matrix
  3. Rep_Discount_Governance
  4. AR_Aging_and_DSO
  5. At_Risk_Account_Watchlist
"""

import json
from pathlib import Path
import pandas as pd
from openpyxl import Workbook
from openpyxl.formatting.rule import ColorScaleRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

BASE_DIR = Path(__file__).resolve().parent
OUT_DIR = BASE_DIR / "outputs"
SQL_OUT = OUT_DIR / "sql_results"
WB_PATH = OUT_DIR / "B2B_Revenue_Leakage_NRR_and_AR_Workbook.xlsx"

NAVY_FILL = PatternFill("solid", fgColor="1E293B")
INDIGO_FILL = PatternFill("solid", fgColor="3730A3")
LIGHT_FILL = PatternFill("solid", fgColor="F1F5F9")
ALT_FILL = PatternFill("solid", fgColor="F8FAFC")
AMBER_FILL = PatternFill("solid", fgColor="FEF3C7")

HEADER_FONT = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
TITLE_FONT = Font(name="Calibri", size=15, bold=True, color="1E293B")
SUB_FONT = Font(name="Calibri", size=10, italic=True, color="475569")
BOLD_FONT = Font(name="Calibri", size=11, bold=True, color="0F172A")
BODY_FONT = Font(name="Calibri", size=10, color="1E293B")

BORDER = Border(
    left=Side(style="thin", color="CBD5E1"),
    right=Side(style="thin", color="CBD5E1"),
    top=Side(style="thin", color="CBD5E1"),
    bottom=Side(style="thin", color="CBD5E1"),
)


def style_grid(ws, start_r: int, end_r: int, max_c: int, num_fmt: dict[int, str] | None = None) -> None:
    num_fmt = num_fmt or {}
    for c in range(1, max_c + 1):
        cell = ws.cell(row=start_r, column=c)
        cell.fill = NAVY_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = BORDER
    ws.row_dimensions[start_r].height = 26

    for r in range(start_r + 1, end_r + 1):
        for c in range(1, max_c + 1):
            cell = ws.cell(row=r, column=c)
            cell.font = BODY_FONT
            cell.border = BORDER
            if (r - start_r) % 2 == 0:
                cell.fill = ALT_FILL
            if c in num_fmt:
                cell.number_format = num_fmt[c]
            is_num = isinstance(cell.value, (int, float)) or (isinstance(cell.value, str) and cell.value.startswith("="))
            cell.alignment = Alignment(horizontal="right" if is_num else "left", vertical="center")


def autofit(ws, max_c: int, min_w: int = 12, max_w: int = 34) -> None:
    for c in range(1, max_c + 1):
        col_letter = get_column_letter(c)
        w = min_w
        for cell in ws[col_letter]:
            if cell.value is not None and not str(cell.value).startswith("="):
                w = max(w, len(str(cell.value)) + 3)
        ws.column_dimensions[col_letter].width = min(max_w, w)


def build_workbook() -> None:
    summary = json.loads((OUT_DIR / "analytics_summary.json").read_text(encoding="utf-8"))
    kpis = summary["executive_kpis"]

    mrr_df = pd.read_csv(SQL_OUT / "01_monthly_mrr_and_leakage.csv")
    cohort_df = pd.read_csv(SQL_OUT / "02_cohort_retention_nrr.csv")
    rep_df = pd.read_csv(SQL_OUT / "03_rep_discount_governance.csv")
    ar_df = pd.read_csv(SQL_OUT / "04_ar_aging_and_dso.csv")
    watch_df = pd.read_csv(OUT_DIR / "at_risk_accounts_watchlist.csv").head(100)

    wb = Workbook()

    # 1. Executive_Revenue_Summary
    ws1 = wb.active
    ws1.title = "Executive_Revenue_Summary"
    ws1["A1"] = "B2B Revenue Leakage, Cohort NRR & A/R Aging Analytics"
    ws1["A1"].font = TITLE_FONT
    ws1["A2"] = "Executive Summary & Monthly MRR Leakage Waterfall (2025–2026)"
    ws1["A2"].font = SUB_FONT

    cards = [
        ("Total B2B Accounts", kpis["total_accounts"], "#,##0"),
        ("Net Recognized Revenue (24M)", kpis["total_net_recognized_rev_inr"], "₹#,##0"),
        ("Total Revenue Leakage (24M)", kpis["total_revenue_leakage_inr"], "₹#,##0"),
        ("Month-12 Avg Cohort NRR %", kpis["avg_m12_cohort_nrr_pct"] / 100.0, "0.0%"),
        ("Average DSO (Days)", kpis["avg_dso_days"], "0.0"),
        ("Open A/R Balance", kpis["open_ar_inr"], "₹#,##0"),
        ("Recoverable Annual Leakage Est.", kpis["recoverable_annual_leakage_est_inr"], "₹#,##0"),
    ]
    ws1["A4"] = "Executive Metric"
    ws1["B4"] = "Observed Value"
    ws1["A4"].fill = INDIGO_FILL
    ws1["B4"].fill = INDIGO_FILL
    ws1["A4"].font = HEADER_FONT
    ws1["B4"].font = HEADER_FONT
    for i, (lbl, val, fmt) in enumerate(cards, start=5):
        ws1[f"A{i}"] = lbl
        ws1[f"B{i}"] = val
        ws1[f"A{i}"].font = BOLD_FONT
        ws1[f"B{i}"].font = BOLD_FONT
        ws1[f"A{i}"].fill = LIGHT_FILL
        ws1[f"B{i}"].fill = AMBER_FILL
        ws1[f"B{i}"].number_format = fmt
        ws1[f"A{i}"].border = BORDER
        ws1[f"B{i}"].border = BORDER

    s_r = 14
    for c_i, col in enumerate(mrr_df.columns, start=1):
        ws1.cell(row=s_r, column=c_i, value=col)
    for idx, row in mrr_df.iterrows():
        r_n = s_r + 1 + idx
        for c_i, col in enumerate(mrr_df.columns, start=1):
            v = row[col]
            ws1.cell(row=r_n, column=c_i, value=None if pd.isna(v) else v)

    tot_r = s_r + 1 + len(mrr_df)
    ws1.cell(row=tot_r, column=1, value="24M Total / Avg").font = BOLD_FONT
    for col_idx in [3, 4, 5, 6, 7, 8, 9, 10, 11, 12]:
        col_l = get_column_letter(col_idx)
        ws1.cell(row=tot_r, column=col_idx, value=f"=SUM({col_l}{s_r+1}:{col_l}{tot_r-1})").font = BOLD_FONT
    ws1.cell(row=tot_r, column=2, value=f"=AVERAGE(B{s_r+1}:B{tot_r-1})").font = BOLD_FONT

    style_grid(
        ws1,
        s_r,
        tot_r,
        len(mrr_df.columns),
        {2: "#,##0", 3: "0.00", 4: "0.00", 5: "0.00", 6: "0.00", 7: "0.00", 8: "0.00", 9: "0.00", 10: "0.00", 11: "0.00", 12: "#,##0", 13: "+0.00;-0.00;0.00"},
    )
    autofit(ws1, len(mrr_df.columns))

    # 2. Cohort_NRR_Matrix
    ws2 = wb.create_sheet("Cohort_NRR_Matrix")
    ws2["A1"] = "Quarterly Cohort Net Revenue Retention (NRR %) Matrix"
    ws2["A1"].font = TITLE_FONT
    ws2["A2"] = "Values >100% indicate expansion outpaced churn & contraction"
    ws2["A2"].font = SUB_FONT

    piv = cohort_df.pivot(index="cohort_quarter", columns="cohort_age_months", values="net_revenue_retention_pct")
    # Keep age 0 to 18 for crisp display
    keep_ages = [c for c in piv.columns if c <= 18]
    piv = piv[keep_ages]
    ws2.cell(row=4, column=1, value="Cohort Quarter")
    for idx, age in enumerate(keep_ages, start=2):
        ws2.cell(row=4, column=idx, value=f"M{age}")
    for r_idx, (q_name, row_vals) in enumerate(piv.iterrows(), start=5):
        ws2.cell(row=r_idx, column=1, value=q_name)
        for c_idx, age in enumerate(keep_ages, start=2):
            v = row_vals[age]
            ws2.cell(row=r_idx, column=c_idx, value=None if pd.isna(v) else round(float(v), 1))
    end_c_r = 4 + len(piv)
    style_grid(ws2, 4, end_c_r, 1 + len(keep_ages), {c: "0.0" for c in range(2, 2 + len(keep_ages))})
    last_col_l = get_column_letter(1 + len(keep_ages))
    ws2.conditional_formatting.add(
        f"B5:{last_col_l}{end_c_r}",
        ColorScaleRule(start_type="num", start_value=65, start_color="F8696B", mid_type="num", mid_value=95, mid_color="FFEB84", end_type="num", end_value=112, end_color="63BE7B"),
    )
    autofit(ws2, 1 + len(keep_ages), min_w=9)

    # 3. Rep_Discount_Governance
    ws3 = wb.create_sheet("Rep_Discount_Governance")
    ws3["A1"] = "Sales Rep Discount Exception & Margin Leakage Audit"
    ws3["A1"].font = TITLE_FONT
    r_headers = list(rep_df.columns) + ["leakage_share_pct"]
    r_end = 3 + len(rep_df)
    for c_i, h in enumerate(r_headers, start=1):
        ws3.cell(row=3, column=c_i, value=h)
    for idx, row in rep_df.iterrows():
        rn = 4 + idx
        for c_i, col in enumerate(rep_df.columns, start=1):
            ws3.cell(row=rn, column=c_i, value=row[col])
        ws3.cell(row=rn, column=len(rep_df.columns) + 1, value=f"=H{rn}/SUM($H$4:$H${r_end})")
    style_grid(ws3, 3, r_end, len(r_headers), {5: "#,##0", 6: "0.00", 7: "0.00", 8: "0.00", 9: "0.00", 10: "#,##0", 11: "0.0%"})
    autofit(ws3, len(r_headers))

    # 4. AR_Aging_and_DSO
    ws4 = wb.create_sheet("AR_Aging_and_DSO")
    ws4["A1"] = "Accounts Receivable (A/R) Aging Buckets & DSO by Segment"
    ws4["A1"].font = TITLE_FONT
    for c_i, h in enumerate(ar_df.columns, start=1):
        ws4.cell(row=3, column=c_i, value=h)
    for idx, row in ar_df.iterrows():
        for c_i, col in enumerate(ar_df.columns, start=1):
            ws4.cell(row=4 + idx, column=c_i, value=row[col])
    style_grid(ws4, 3, 3 + len(ar_df), len(ar_df.columns), {3: "#,##0", 4: "0.00", 5: "0.0", 6: "0.0", 7: "0.00"})
    autofit(ws4, len(ar_df.columns))

    # 5. At_Risk_Account_Watchlist
    ws5 = wb.create_sheet("At_Risk_Account_Watchlist")
    ws5["A1"] = "Top 100 Active Accounts Ranked by Expected ARR at Risk"
    ws5["A1"].font = TITLE_FONT
    w_cols = list(watch_df.columns) + ["excel_arr_at_risk_check"]
    for c_i, h in enumerate(w_cols, start=1):
        ws5.cell(row=3, column=c_i, value=h)
    for idx, row in watch_df.iterrows():
        rn = 4 + idx
        for c_i, col in enumerate(watch_df.columns, start=1):
            v = row[col]
            ws5.cell(row=rn, column=c_i, value=round(float(v), 2) if isinstance(v, float) else v)
        # Dynamic Excel formula check: active_mrr_inr (F) * 12 * (churn_risk_pct (J)/100)
        ws5.cell(row=rn, column=len(watch_df.columns) + 1, value=f"=F{rn}*12*(J{rn}/100)")
    style_grid(ws5, 3, 3 + len(watch_df), len(w_cols), {6: "₹#,##0", 7: "0.0", 8: "0", 9: "0.0", 10: "0.0", 11: "₹#,##0", 12: "₹#,##0"})
    autofit(ws5, len(w_cols))

    wb.save(WB_PATH)
    print(f"Saved Excel workbook to: {WB_PATH}")


if __name__ == "__main__":
    build_workbook()
