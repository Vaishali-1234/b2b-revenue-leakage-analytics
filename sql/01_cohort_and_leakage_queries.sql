-- ============================================================================
-- B2B SaaS & Enterprise Revenue Leakage, Cohort NRR & A/R Aging Analytics
-- Advanced SQL Analytics Suite (SQLite / ANSI-SQL Compatible)
-- ============================================================================

-- 1. Monthly MRR Waterfall, Revenue Leakage & MoM Growth (CTEs + LAG)
WITH monthly_rev AS (
    SELECT
        year_month,
        COUNT(DISTINCT account_id) AS active_accounts,
        ROUND(SUM(list_mrr_inr) / 100000.0, 2) AS gross_list_mrr_lakhs,
        ROUND(SUM(active_mrr_inr) / 100000.0, 2) AS contracted_active_mrr_lakhs,
        ROUND(SUM(expansion_mrr_inr) / 100000.0, 2) AS expansion_mrr_lakhs,
        ROUND(SUM(contraction_mrr_inr + churned_mrr_inr) / 100000.0, 2) AS lost_mrr_lakhs,
        ROUND(SUM(discount_leakage_inr) / 100000.0, 2) AS discount_leakage_lakhs,
        ROUND(SUM(unbilled_leakage_inr) / 100000.0, 2) AS unbilled_overage_lakhs,
        ROUND(SUM(sla_credit_inr) / 100000.0, 2) AS sla_credit_lakhs,
        ROUND(SUM(total_leakage_inr) / 100000.0, 2) AS total_leakage_lakhs,
        ROUND(SUM(net_recognized_rev_inr) / 100000.0, 2) AS net_recognized_rev_lakhs,
        SUM(is_churned) AS churned_logos
    FROM fact_subscriptions_monthly
    GROUP BY year_month
)
SELECT
    *,
    ROUND(
        (net_recognized_rev_lakhs - LAG(net_recognized_rev_lakhs) OVER (ORDER BY year_month))
        / NULLIF(LAG(net_recognized_rev_lakhs) OVER (ORDER BY year_month), 0) * 100.0,
        2
    ) AS mom_net_rev_growth_pct
FROM monthly_rev
ORDER BY year_month;


-- 2. Cohort Retention Matrix (Quarterly Cohort NRR % by Account Tenure Month)
WITH cohort_base AS (
    SELECT
        a.cohort_quarter,
        s.account_id,
        (s.tenure_months - 1) AS cohort_age_months,
        s.active_mrr_inr
    FROM fact_subscriptions_monthly s
    JOIN dim_accounts a ON s.account_id = a.account_id
    WHERE a.cohort_month >= '2025-01'
),
cohort_agg AS (
    SELECT
        cohort_quarter,
        cohort_age_months,
        COUNT(DISTINCT account_id) AS retained_accounts,
        ROUND(SUM(active_mrr_inr), 2) AS cohort_mrr_inr
    FROM cohort_base
    WHERE cohort_age_months >= 0
    GROUP BY cohort_quarter, cohort_age_months
),
cohort_start AS (
    SELECT
        cohort_quarter,
        FIRST_VALUE(retained_accounts) OVER (PARTITION BY cohort_quarter ORDER BY cohort_age_months) AS initial_accounts,
        FIRST_VALUE(cohort_mrr_inr) OVER (PARTITION BY cohort_quarter ORDER BY cohort_age_months) AS initial_mrr_inr,
        cohort_age_months,
        retained_accounts,
        cohort_mrr_inr
    FROM cohort_agg
)
SELECT
    cohort_quarter,
    cohort_age_months,
    initial_accounts,
    retained_accounts,
    ROUND(retained_accounts * 100.0 / NULLIF(initial_accounts, 0), 2) AS logo_retention_pct,
    ROUND(cohort_mrr_inr * 100.0 / NULLIF(initial_mrr_inr, 0), 2) AS net_revenue_retention_pct
FROM cohort_start
ORDER BY cohort_quarter, cohort_age_months;


-- 3. Sales Rep Discount Governance & Margin Erosion Audit
SELECT
    r.rep_id,
    r.rep_name,
    r.region,
    r.role_title,
    COUNT(DISTINCT s.account_id) AS accounts_managed,
    ROUND(AVG(s.applied_discount_pct), 2) AS avg_applied_disc_pct,
    ROUND(AVG(CASE WHEN s.unauth_discount_pct > 0 THEN 1.0 ELSE 0.0 END) * 100.0, 2) AS unauth_discount_rate_pct,
    ROUND(SUM(s.discount_leakage_inr) / 100000.0, 2) AS total_discount_leakage_lakhs,
    ROUND(SUM(s.churned_mrr_inr) / 100000.0, 2) AS churned_mrr_lakhs,
    RANK() OVER (ORDER BY SUM(s.discount_leakage_inr) DESC) AS leakage_rank
FROM fact_subscriptions_monthly s
JOIN dim_sales_reps r ON s.rep_id = r.rep_id
GROUP BY r.rep_id, r.rep_name, r.region, r.role_title
ORDER BY total_discount_leakage_lakhs DESC;


-- 4. Accounts Receivable (A/R) Aging Buckets & DSO by Segment
SELECT
    a.segment,
    i.aging_bucket,
    COUNT(*) AS invoice_count,
    ROUND(SUM(i.invoice_amount_inr) / 100000.0, 2) AS total_billed_lakhs,
    ROUND(AVG(i.dso_days), 1) AS avg_dso_days,
    ROUND(AVG(i.days_past_due), 1) AS avg_days_past_due,
    ROUND(SUM(CASE WHEN i.invoice_status IN ('Overdue', 'Open') THEN i.invoice_amount_inr ELSE 0 END) / 100000.0, 2) AS open_receivable_lakhs
FROM fact_invoices i
JOIN dim_accounts a ON i.account_id = a.account_id
GROUP BY a.segment, i.aging_bucket
ORDER BY a.segment, avg_days_past_due;


-- 5. Industry & Segment Leakage + Churn Scorecard
SELECT
    a.industry,
    COUNT(DISTINCT a.account_id) AS total_accounts,
    ROUND(SUM(s.net_recognized_rev_inr) / 10000000.0, 2) AS net_rev_cr,
    ROUND(SUM(s.total_leakage_inr) / 100000.0, 2) AS total_leakage_lakhs,
    ROUND(SUM(s.total_leakage_inr) * 100.0 / NULLIF(SUM(s.list_mrr_inr), 0), 2) AS leakage_pct_of_list,
    ROUND(AVG(s.product_adoption_pct), 1) AS avg_adoption_pct,
    SUM(s.is_churned) AS churned_accounts
FROM fact_subscriptions_monthly s
JOIN dim_accounts a ON s.account_id = a.account_id
GROUP BY a.industry
ORDER BY total_leakage_lakhs DESC;
