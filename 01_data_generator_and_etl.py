"""
01_data_generator_and_etl.py
----------------------------
Generates realistic B2B Enterprise SaaS & Services billing/contract staging data
(with intentional data-quality issues), runs an ETL pipeline, builds a dual-fact
Power BI-ready Star Schema, and loads an indexed SQLite Data Warehouse.
"""

from pathlib import Path
import sqlite3
import numpy as np
import pandas as pd

SEED = 108
rng = np.random.default_rng(SEED)

BASE_DIR = Path(__file__).resolve().parent
RAW_DIR = BASE_DIR / "data" / "raw"
PBI_DIR = BASE_DIR / "data" / "powerbi"
DB_PATH = BASE_DIR / "data" / "revenue_leakage_dw.db"


def ensure_dirs() -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    PBI_DIR.mkdir(parents=True, exist_ok=True)


def build_dimensions() -> dict[str, pd.DataFrame]:
    # 1. Calendar dimension: 2025-01-01 to 2026-12-31
    dates = pd.date_range("2025-01-01", "2026-12-31", freq="D")
    dim_calendar = pd.DataFrame(
        {
            "date_key": dates.strftime("%Y%m%d").astype(int),
            "full_date": dates.strftime("%Y-%m-%d"),
            "year": dates.year,
            "quarter": dates.year.astype(str) + "-Q" + dates.quarter.astype(str),
            "month_num": dates.month,
            "month_name": dates.strftime("%b"),
            "year_month": dates.strftime("%Y-%m"),
            "is_quarter_end_month": dates.month.isin([3, 6, 9, 12]).astype(int),
        }
    )

    # 2. Subscription Plans / Service Tiers
    dim_plans = pd.DataFrame(
        [
            ("PLN-STR", "Starter Cloud", "SMB", 25000.0, 100, 180.0, 0.10),
            ("PLN-GRW", "Growth Suite", "Mid-Market", 75000.0, 350, 140.0, 0.15),
            ("PLN-ENT", "Enterprise Core", "Enterprise", 210000.0, 1200, 110.0, 0.18),
            ("PLN-PLT", "Enterprise Managed+", "Strategic", 420000.0, 3000, 85.0, 0.20),
        ],
        columns=[
            "plan_id",
            "plan_name",
            "target_segment",
            "list_mrr_inr",
            "included_api_k_units",
            "overage_rate_per_k_inr",
            "max_approved_discount_pct",
        ],
    )

    # 3. Sales & Account Management Reps (with subtle discount governance variance)
    dim_sales_reps = pd.DataFrame(
        [
            ("REP-01", "Aarav Mehta", "West", "Enterprise AE", 0.08),
            ("REP-02", "Priya Nair", "South", "Enterprise AE", 0.06),
            ("REP-03", "Rohan Kulkarni", "North", "Mid-Market AE", 0.24),
            ("REP-04", "Sneha Iyer", "South", "Strategic AM", 0.05),
            ("REP-05", "Vikram Malhotra", "North", "Enterprise AE", 0.27),
            ("REP-06", "Ananya Verma", "West", "Mid-Market AE", 0.10),
            ("REP-07", "Karthik Rao", "East", "Mid-Market AE", 0.14),
            ("REP-08", "Neha Sharma", "West", "Strategic AM", 0.07),
        ],
        columns=[
            "rep_id",
            "rep_name",
            "region",
            "role_title",
            "discount_exception_propensity",
        ],
    )

    # 4. B2B Customer Accounts (480 accounts acquired across 2024-Q3 to 2026-Q2)
    industries = ["BFSI", "Healthcare", "Manufacturing", "Retail & E-Com", "Telecom", "Logistics"]
    regions = ["West", "South", "North", "East"]
    cohort_months = pd.date_range("2024-07-01", "2026-06-01", freq="MS").strftime("%Y-%m").tolist()

    account_rows = []
    for i in range(1, 481):
        acc_id = f"ACC-{i:04d}"
        seg = rng.choice(["SMB", "Mid-Market", "Enterprise", "Strategic"], p=[0.28, 0.36, 0.25, 0.11])
        plan_map = {"SMB": "PLN-STR", "Mid-Market": "PLN-GRW", "Enterprise": "PLN-ENT", "Strategic": "PLN-PLT"}
        plan_id = plan_map[seg]
        ind = rng.choice(industries)
        reg = rng.choice(regions, p=[0.32, 0.30, 0.26, 0.12])
        # Assign rep mostly from same region
        reg_reps = dim_sales_reps.loc[dim_sales_reps["region"] == reg, "rep_id"].values
        rep_id = rng.choice(reg_reps) if len(reg_reps) > 0 else rng.choice(dim_sales_reps["rep_id"].values)
        cohort_ym = rng.choice(cohort_months)
        cohort_q = f"{cohort_ym[:4]}-Q{(int(cohort_ym[5:7]) - 1)//3 + 1}"
        payment_terms = int(rng.choice([15, 30, 45, 60], p=[0.18, 0.48, 0.22, 0.12]))
        credit_risk = rng.choice(["Low", "Medium", "High"], p=[0.58, 0.29, 0.13])

        account_rows.append(
            (
                acc_id,
                f"{ind.split()[0]} Corp {i:04d}",
                ind,
                seg,
                reg,
                plan_id,
                rep_id,
                cohort_ym,
                cohort_q,
                payment_terms,
                credit_risk,
            )
        )

    dim_accounts = pd.DataFrame(
        account_rows,
        columns=[
            "account_id",
            "account_name",
            "industry",
            "segment",
            "region",
            "initial_plan_id",
            "owner_rep_id",
            "cohort_month",
            "cohort_quarter",
            "payment_terms_days",
            "credit_risk_tier",
        ],
    )

    return {
        "dim_calendar": dim_calendar,
        "dim_plans": dim_plans,
        "dim_sales_reps": dim_sales_reps,
        "dim_accounts": dim_accounts,
    }


def generate_raw_billing_and_usage(dims: dict[str, pd.DataFrame]) -> tuple[pd.DataFrame, pd.DataFrame]:
    accounts = dims["dim_accounts"]
    plans = dims["dim_plans"].set_index("plan_id")
    reps = dims["dim_sales_reps"].set_index("rep_id")
    months = pd.date_range("2025-01-01", "2026-12-01", freq="MS")

    sub_rows = []
    inv_rows = []
    inv_counter = 100001
    sub_counter = 500001

    for _, acc in accounts.iterrows():
        acc_id = acc["account_id"]
        plan_id = acc["initial_plan_id"]
        plan = plans.loc[plan_id]
        rep = reps.loc[acc["owner_rep_id"]]
        cohort_dt = pd.to_datetime(acc["cohort_month"] + "-01")
        list_mrr = float(plan["list_mrr_inr"])
        max_disc = float(plan["max_approved_discount_pct"])

        # Discount governance leakage: certain reps & quarter-end signups grant unauthorized discounts
        is_q_end_cohort = int(acc["cohort_month"][5:7]) in [3, 6, 9, 12]
        unauth_prob = float(rep["discount_exception_propensity"]) + (0.12 if is_q_end_cohort else 0.0)
        has_unauth_disc = rng.random() < unauth_prob
        if has_unauth_disc:
            applied_disc = round(float(max_disc + rng.uniform(0.05, 0.16)), 4)
        else:
            applied_disc = round(float(rng.uniform(0.0, max_disc * 0.85)), 4)

        unauth_disc_pct = max(0.0, round(applied_disc - max_disc, 4))
        contracted_mrr = round(list_mrr * (1.0 - applied_disc), 2)

        # Account health trajectory: support tickets, adoption %, churn / expansion
        base_adoption = rng.uniform(0.55, 1.18)
        if acc["credit_risk_tier"] == "High":
            base_adoption -= 0.16
        if has_unauth_disc:
            # Heavily discounted deals often have lower product fit / higher churn
            base_adoption -= 0.08

        churned = False
        has_expanded_once = False
        active_mrr = contracted_mrr

        for m_dt in months:
            if m_dt < cohort_dt or churned:
                continue

            tenure_months = (m_dt.year - cohort_dt.year) * 12 + (m_dt.month - cohort_dt.month) + 1
            ym = m_dt.strftime("%Y-%m")
            m_key = int(m_dt.strftime("%Y%m%d"))

            # Usage & overage leakage (unbilled overage occurs ~24% of overage months due to billing sync gaps)
            adoption_score = float(np.clip(base_adoption + rng.normal(0.0, 0.11), 0.15, 1.65))
            actual_api_k = int(round(float(plan["included_api_k_units"]) * adoption_score))
            overage_units_k = max(0, actual_api_k - int(plan["included_api_k_units"]))
            gross_overage_inr = round(overage_units_k * float(plan["overage_rate_per_k_inr"]), 2)
            overage_unbilled_flag = int((overage_units_k > 0) and (rng.random() < 0.24))
            billed_overage_inr = 0.0 if overage_unbilled_flag else gross_overage_inr
            unbilled_leakage_inr = gross_overage_inr if overage_unbilled_flag else 0.0

            # Support friction & SLA credits
            support_tickets = int(rng.poisson(1.7 if adoption_score > 0.65 else 4.8))
            sla_credit_inr = round(float(active_mrr * rng.uniform(0.03, 0.08)), 2) if (support_tickets >= 6 and rng.random() < 0.45) else 0.0

            # Expansion or Contraction at annual renewal (month 12, 24) or mid-cycle high adoption
            expansion_inr = 0.0
            contraction_inr = 0.0
            churn_inr = 0.0
            is_renewal_month = int(tenure_months % 12 == 0)

            # Invoice payment behavior (drives A/R Aging & DSO)
            terms = int(acc["payment_terms_days"])
            delay_bias = 0.0
            if acc["credit_risk_tier"] == "High":
                delay_bias += 24.0
            elif acc["credit_risk_tier"] == "Medium":
                delay_bias += 8.0
            if support_tickets >= 5:
                delay_bias += 11.0

            pay_delay_days = max(0, int(round(rng.exponential(5.0 + delay_bias * 0.55) + (delay_bias if rng.random() < 0.45 else -3))))
            if acc["credit_risk_tier"] == "Low" and support_tickets < 4 and rng.random() < 0.65:
                pay_delay_days = 0

            # Churn probability concentrated on renewal/risky months (~20-25% cumulative over 24M)
            churn_logit = (
                -5.6
                + (2.1 if is_renewal_month else 0.0)
                + (1.8 if adoption_score < 0.55 else 0.0)
                + (1.1 if support_tickets >= 5 else 0.0)
                + (1.0 if pay_delay_days >= 30 else 0.0)
                + (0.75 if has_unauth_disc else 0.0)
                + (0.55 if acc["credit_risk_tier"] == "High" else 0.0)
            )
            churn_prob = 1.0 / (1.0 + np.exp(-churn_logit))

            status = "Active"
            if tenure_months >= 4 and rng.random() < churn_prob:
                churn_inr = active_mrr
                status = "Churned"
                churned = True
            elif (not has_expanded_once) and adoption_score >= 1.08 and rng.random() < 0.16:
                exp = round(active_mrr * rng.uniform(0.14, 0.28), 2)
                active_mrr = round(active_mrr + exp, 2)
                expansion_inr = exp
                has_expanded_once = True
                status = "Expanded"
            elif is_renewal_month and adoption_score < 0.72 and rng.random() < 0.28:
                con = round(active_mrr * rng.uniform(0.10, 0.22), 2)
                active_mrr = round(max(10000.0, active_mrr - con), 2)
                contraction_inr = con
                status = "Contracted"

            discount_leakage_inr = round(list_mrr * unauth_disc_pct, 2)
            net_recognized_rev_inr = round(max(0.0, (0.0 if churned else active_mrr) + billed_overage_inr - sla_credit_inr), 2)

            sub_rows.append(
                (
                    f"SUB-{sub_counter}",
                    acc_id,
                    plan_id,
                    acc["owner_rep_id"],
                    m_key,
                    ym,
                    tenure_months,
                    list_mrr,
                    round(applied_disc * 100.0, 2),
                    round(unauth_disc_pct * 100.0, 2),
                    discount_leakage_inr,
                    round(0.0 if churned else active_mrr, 2),
                    expansion_inr,
                    contraction_inr,
                    churn_inr,
                    actual_api_k,
                    overage_units_k,
                    billed_overage_inr,
                    unbilled_leakage_inr,
                    sla_credit_inr,
                    net_recognized_rev_inr,
                    support_tickets,
                    round(adoption_score * 100.0, 1),
                    is_renewal_month,
                    status,
                )
            )
            sub_counter += 1

            # Generate corresponding monthly invoice (unless churned before billing)
            if not churned:
                inv_amount = round(active_mrr + billed_overage_inr - sla_credit_inr, 2)
                issue_dt = m_dt
                due_dt = issue_dt + pd.to_timedelta(terms, unit="D")
                # Reference snapshot date: 2026-12-31 (recent overdue invoices remain open!)
                paid_dt = due_dt + pd.to_timedelta(pay_delay_days, unit="D")
                snapshot_end = pd.Timestamp("2026-12-31")
                if paid_dt > snapshot_end:
                    inv_status = "Overdue" if due_dt < snapshot_end else "Open"
                    days_past_due = max(0, (snapshot_end - due_dt).days)
                    paid_date_str = None
                    dso_days = (snapshot_end - issue_dt).days
                else:
                    inv_status = "Paid Late" if pay_delay_days > 0 else "Paid On-Time"
                    days_past_due = pay_delay_days
                    paid_date_str = paid_dt.strftime("%Y-%m-%d")
                    dso_days = (paid_dt - issue_dt).days

                inv_rows.append(
                    (
                        f"INV-{inv_counter}",
                        acc_id,
                        plan_id,
                        acc["owner_rep_id"],
                        m_key,
                        issue_dt.strftime("%Y-%m-%d"),
                        due_dt.strftime("%Y-%m-%d"),
                        paid_date_str,
                        inv_amount,
                        days_past_due,
                        dso_days,
                        inv_status,
                    )
                )
                inv_counter += 1

    raw_subs = pd.DataFrame(
        sub_rows,
        columns=[
            "subscription_line_id",
            "account_id",
            "plan_id",
            "rep_id",
            "billing_date_key",
            "year_month",
            "tenure_months",
            "list_mrr_inr",
            "applied_discount_pct",
            "unauth_discount_pct",
            "discount_leakage_inr",
            "active_mrr_inr",
            "expansion_mrr_inr",
            "contraction_mrr_inr",
            "churned_mrr_inr",
            "actual_api_k_units",
            "overage_k_units",
            "billed_overage_inr",
            "unbilled_leakage_inr",
            "sla_credit_inr",
            "net_recognized_rev_inr",
            "support_tickets",
            "product_adoption_pct",
            "is_renewal_month",
            "account_status",
        ],
    )

    raw_invs = pd.DataFrame(
        inv_rows,
        columns=[
            "invoice_id",
            "account_id",
            "plan_id",
            "rep_id",
            "issue_date_key",
            "issue_date",
            "due_date",
            "paid_date",
            "invoice_amount_inr",
            "days_past_due",
            "dso_days",
            "invoice_status_raw",
        ],
    )

    # Inject raw staging anomalies (~1% rows) to demonstrate ETL cleansing
    dup_subs = raw_subs.sample(n=65, random_state=SEED)
    dirty_subs = pd.concat([raw_subs, dup_subs], ignore_index=True)
    bad_idx = rng.choice(len(dirty_subs), size=24, replace=False)
    dirty_subs.loc[bad_idx, "net_recognized_rev_inr"] = -999.0

    dirty_invs = raw_invs.copy()
    messy_inv_idx = rng.choice(len(dirty_invs), size=90, replace=False)
    dirty_invs.loc[messy_inv_idx, "invoice_status_raw"] = dirty_invs.loc[messy_inv_idx, "invoice_status_raw"].str.lower() + "  "

    return dirty_subs, dirty_invs


def run_etl_and_export(dirty_subs: pd.DataFrame, dirty_invs: pd.DataFrame, dims: dict[str, pd.DataFrame]) -> dict:
    raw_sub_cnt = len(dirty_subs)
    raw_inv_cnt = len(dirty_invs)

    # Clean Subscriptions Fact
    subs = dirty_subs.drop_duplicates(subset=["subscription_line_id"], keep="first").copy()
    subs_dups = raw_sub_cnt - len(subs)
    invalid_rev = int((subs["net_recognized_rev_inr"] < 0).sum())
    subs = subs.loc[subs["net_recognized_rev_inr"] >= 0].copy()
    subs["total_leakage_inr"] = np.round(
        subs["discount_leakage_inr"] + subs["unbilled_leakage_inr"] + subs["sla_credit_inr"], 2
    )
    subs["is_churned"] = (subs["account_status"] == "Churned").astype(int)

    # Clean Invoices Fact
    invs = dirty_invs.drop_duplicates(subset=["invoice_id"], keep="first").copy()
    invs["invoice_status"] = invs["invoice_status_raw"].astype(str).str.strip().str.title()
    invs.drop(columns=["invoice_status_raw"], inplace=True)
    invs["aging_bucket"] = np.where(
        invs["days_past_due"] == 0,
        "Current (0d)",
        np.where(
            invs["days_past_due"] <= 30,
            "1-30 DPD",
            np.where(
                invs["days_past_due"] <= 60,
                "31-60 DPD",
                np.where(invs["days_past_due"] <= 90, "61-90 DPD", "90+ DPD"),
            ),
        ),
    )

    tables = {
        **dims,
        "fact_subscriptions_monthly": subs,
        "fact_invoices": invs,
    }
    for name, tbl in tables.items():
        tbl.to_csv(PBI_DIR / f"{name}.csv", index=False)

    if DB_PATH.exists():
        DB_PATH.unlink()
    with sqlite3.connect(DB_PATH) as conn:
        for name, tbl in tables.items():
            tbl.to_sql(name, conn, if_exists="replace", index=False)
        for idx_sql in [
            "CREATE INDEX idx_sub_acc ON fact_subscriptions_monthly(account_id);",
            "CREATE INDEX idx_sub_ym ON fact_subscriptions_monthly(billing_date_key);",
            "CREATE INDEX idx_sub_rep ON fact_subscriptions_monthly(rep_id);",
            "CREATE INDEX idx_inv_acc ON fact_invoices(account_id);",
            "CREATE INDEX idx_inv_ym ON fact_invoices(issue_date_key);",
        ]:
            conn.execute(idx_sql)
        conn.commit()

    return {
        "raw_sub_records": int(raw_sub_cnt),
        "sub_dups_removed": int(subs_dups),
        "invalid_rev_removed": int(invalid_rev),
        "clean_fact_subscriptions": int(len(subs)),
        "raw_inv_records": int(raw_inv_cnt),
        "clean_fact_invoices": int(len(invs)),
    }


def main() -> None:
    ensure_dirs()
    dims = build_dimensions()
    dirty_subs, dirty_invs = generate_raw_billing_and_usage(dims)
    dirty_subs.to_csv(RAW_DIR / "raw_subscriptions_staging.csv", index=False)
    dirty_invs.to_csv(RAW_DIR / "raw_invoices_staging.csv", index=False)
    etl_stats = run_etl_and_export(dirty_subs, dirty_invs, dims)
    print("ETL Summary:", etl_stats)
    print("Power BI CSVs exported to:", PBI_DIR)
    print("SQLite DW created at:", DB_PATH)


if __name__ == "__main__":
    main()
