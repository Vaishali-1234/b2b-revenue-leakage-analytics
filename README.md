# B2B Enterprise Revenue Leakage, Cohort NRR & A/R Aging Analytics

An end-to-end **Commercial Finance & Customer Retention Analytics** project built on a **dual-fact Star Schema** (`fact_subscriptions_monthly` + `fact_invoices`), combining SQL cohort analysis, statistical governance audits, **K-Means account health clustering**, **Random Forest renewal risk scoring**, an **Excel financial workbook**, **Power BI DAX**, and an **interactive 4-tab Plotly HTML dashboard**.

---

## Architecture

```mermaid
flowchart LR
    A["Raw Billing & Invoice CSVs"] --> B["Python ETL Pipeline<br/>(01_data_generator_and_etl.py)"]
    B --> C["SQLite DW<br/>(revenue_leakage_dw.db)"]
    B --> D["Power BI Dual-Fact Star Schema<br/>(4 Dims + 2 Facts)"]
    C --> E["SQL Cohort NRR & A/R Queries<br/>(sql/01_cohort_and_leakage_queries.sql)"]
    E --> F["SciPy Stats + K-Means + Churn ML<br/>(02_cohort_clustering_and_risk.py)"]
    F --> G["Excel NRR & A/R Workbook<br/>(03_build_excel_workbook.py)"]
    F --> H["Interactive HTML Dashboard<br/>(04_build_html_dashboard.py)"]
    D --> I["Power BI Desktop + DAX<br/>(docs/POWER_BI_SETUP_AND_DAX.md)"]
```

---

## Key Verified Findings (480 B2B Accounts · 2025–2026)

| Metric / Finding | Observed Result |
| :--- | :--- |
| **Net Recognized Revenue (24M)** | **₹91.45 Cr** (`23.33%` cumulative account churn) |
| **Total Revenue Leakage (24M)** | **₹2.51 Cr** (`₹1.81 Cr` unauthorized discounts · `₹54.99L` unbilled overages · `₹15.32L` SLA credits) |
| **Recoverable Annual Leakage Est.** | **₹80.79 Lakhs/yr** |
| **Month-12 Avg Cohort NRR %** | **82.97%** (SQL `FIRST_VALUE` & tenure-cohort tracking) |
| **Average DSO & Open A/R** | **41.5 days** DSO · **₹3.94 Cr** Open A/R (`₹94.60L` in 60+ DPD buckets) |
| **Discount Governance Proof** | Unauthorized-discount accounts churn **37.4% vs 20.1%** (`Z = 3.51, p = 0.00044`) |
| **A/R Payment vs. Adoption** | Spearman `ρ = -0.369` (`p = 6.47e-17`) — overdue accounts disengage early |
| **K-Means Account Health (4 Clusters)** | Silhouette `0.301`: *Strategic Expansion* (`0%` churn, `₹33.33 Cr` ARR) vs. *At-Risk & Delinquent* (`50.0%` churn) |
| **Churn Risk Classifier** | **Random Forest: 0.7616 ROC-AUC** |

---

## Project Files

```text
b2b-revenue-leakage-analytics/
├── 01_data_generator_and_etl.py
├── 02_cohort_clustering_and_risk.py
├── 03_build_excel_workbook.py
├── 04_build_html_dashboard.py
├── sql/01_cohort_and_leakage_queries.sql
├── data/
│   ├── powerbi/                       # 6 Power BI-ready CSVs (4 Dims + 2 Facts)
│   └── revenue_leakage_dw.db
├── outputs/
│   ├── B2B_Revenue_Leakage_Dashboard.html
│   ├── B2B_Revenue_Leakage_NRR_and_AR_Workbook.xlsx
│   ├── account_health_segments.csv
│   ├── at_risk_accounts_watchlist.csv
│   ├── analytics_summary.json
│   └── sql_results/
└── docs/
    ├── POWER_BI_SETUP_AND_DAX.md
    └── RESUME_AND_INTERVIEW_PREP.md
```

---

## Run Locally

```bash
pip install -r requirements.txt
python 01_data_generator_and_etl.py
python 02_cohort_clustering_and_risk.py
python 03_build_excel_workbook.py
python 04_build_html_dashboard.py
```
