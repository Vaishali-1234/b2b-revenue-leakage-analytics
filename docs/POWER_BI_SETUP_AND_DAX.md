# Power BI Dual-Fact Star Schema & DAX Measure Library

Import all 6 CSV files from `data/powerbi/` into **Power BI Desktop** (`Get Data → Text/CSV`) to build a Finance + SaaS Retention model.

## 1. Dual-Fact Star Schema Relationships

| Dimension (`1`) | Key | Fact Table (`*`) | Foreign Key | Cross-Filter |
| :--- | :--- | :--- | :--- | :---: |
| `dim_calendar` | `date_key` | `fact_subscriptions_monthly` | `billing_date_key` | Single |
| `dim_accounts` | `account_id` | `fact_subscriptions_monthly` | `account_id` | Single |
| `dim_plans` | `plan_id` | `fact_subscriptions_monthly` | `plan_id` | Single |
| `dim_sales_reps` | `rep_id` | `fact_subscriptions_monthly` | `rep_id` | Single |
| `dim_calendar` | `date_key` | `fact_invoices` | `issue_date_key` | Single |
| `dim_accounts` | `account_id` | `fact_invoices` | `account_id` | Single |

> Load `outputs/account_health_segments.csv` as a `1:1` enrichment table on `dim_accounts[account_id]` to slice all visuals by K-Means `health_segment`.

---

## 2. Core DAX Measures

```dax
Net Recognized Revenue (INR) =
SUM(fact_subscriptions_monthly[net_recognized_rev_inr])

Total Revenue Leakage (INR) =
SUM(fact_subscriptions_monthly[discount_leakage_inr])
    + SUM(fact_subscriptions_monthly[unbilled_leakage_inr])
    + SUM(fact_subscriptions_monthly[sla_credit_inr])

Leakage % of List MRR =
DIVIDE(
    [Total Revenue Leakage (INR)],
    SUM(fact_subscriptions_monthly[list_mrr_inr]),
    0
)

Unauthorized Discount Rate % =
DIVIDE(
    CALCULATE(
        COUNTROWS(fact_subscriptions_monthly),
        fact_subscriptions_monthly[unauth_discount_pct] > 0
    ),
    COUNTROWS(fact_subscriptions_monthly),
    0
)

Average DSO (Days) =
AVERAGE(fact_invoices[dso_days])

Open A/R Exposure (INR) =
CALCULATE(
    SUM(fact_invoices[invoice_amount_inr]),
    fact_invoices[invoice_status] IN {"Overdue", "Open"}
)

Severe Overdue 60+ DPD (INR) =
CALCULATE(
    SUM(fact_invoices[invoice_amount_inr]),
    fact_invoices[aging_bucket] IN {"61-90 DPD", "90+ DPD"}
)
```
