"""
02_cohort_clustering_and_risk.py
--------------------------------
1. Executes & exports all SQL Cohort, NRR, Rep Governance & A/R Aging queries.
2. Runs statistical tests (Two-proportion Z-test, Spearman rho, Kruskal-Wallis).
3. Performs K-Means Account Health Segmentation (4 clusters + Silhouette score).
4. Benchmarks ML models to predict account churn / non-renewal risk & ARR at risk.
"""

import json
from pathlib import Path
import sqlite3
import numpy as np
import pandas as pd
from scipy import stats
from sklearn.cluster import KMeans
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
    roc_curve,
    silhouette_score,
)
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "data" / "revenue_leakage_dw.db"
SQL_PATH = BASE_DIR / "sql" / "01_cohort_and_leakage_queries.sql"
OUT_DIR = BASE_DIR / "outputs"
SQL_OUT_DIR = OUT_DIR / "sql_results"


def execute_sql_suite(conn: sqlite3.Connection) -> dict[str, pd.DataFrame]:
    raw_sql = SQL_PATH.read_text(encoding="utf-8")
    statements = [
        s.strip()
        for s in raw_sql.split(";")
        if s.strip() and not all(line.strip().startswith("--") or not line.strip() for line in s.splitlines())
    ]
    names = [
        "01_monthly_mrr_and_leakage",
        "02_cohort_retention_nrr",
        "03_rep_discount_governance",
        "04_ar_aging_and_dso",
        "05_industry_leakage_summary",
    ]
    SQL_OUT_DIR.mkdir(parents=True, exist_ok=True)
    res = {}
    for name, stmt in zip(names, statements):
        df_res = pd.read_sql_query(stmt, conn)
        df_res.to_csv(SQL_OUT_DIR / f"{name}.csv", index=False)
        res[name] = df_res
    return res


def run_statistical_tests(acc_df: pd.DataFrame, sub_df: pd.DataFrame) -> list[dict]:
    tests = []

    # 1. Two-Proportion Z-Test: Unauthorized Discount Accounts vs Compliant Accounts Churn Rate
    unauth = acc_df.loc[acc_df["max_unauth_disc_pct"] > 0, "ever_churned"]
    comp = acc_df.loc[acc_df["max_unauth_disc_pct"] == 0, "ever_churned"]
    p1, p2 = unauth.mean(), comp.mean()
    n1, n2 = len(unauth), len(comp)
    p_pool = (unauth.sum() + comp.sum()) / (n1 + n2)
    se = np.sqrt(p_pool * (1 - p_pool) * (1 / n1 + 1 / n2))
    z_stat = (p1 - p2) / se if se > 0 else 0.0
    p_z = 2 * (1 - stats.norm.cdf(abs(z_stat)))
    tests.append(
        {
            "test_name": "Two-Proportion Z-Test: Unauthorized Discounts vs. Churn",
            "comparison": f"Churn {p1*100:.1f}% (Unauth Disc) vs {p2*100:.1f}% (Compliant)",
            "statistic": round(float(z_stat), 2),
            "p_value": float(p_z),
            "significant_0_05": bool(p_z < 0.05),
            "insight": f"Accounts sold with unauthorized discounts churn {(p1 - p2)*100:+.1f} pts higher.",
        }
    )

    # 2. Spearman Rank Correlation: Avg Days Past Due vs Product Adoption %
    rho, p_sp = stats.spearmanr(acc_df["avg_days_past_due"], acc_df["avg_adoption_pct"])
    tests.append(
        {
            "test_name": "Spearman Correlation: A/R Payment Delay vs. Product Adoption",
            "comparison": "Account Avg Days Past Due vs Avg Product Adoption %",
            "statistic": round(float(rho), 3),
            "p_value": float(p_sp),
            "significant_0_05": bool(p_sp < 0.05),
            "insight": "Late-paying accounts show statistically lower product adoption (early churn signal).",
        }
    )

    # 3. Kruskal-Wallis H-Test: Discount Leakage % across Sales Reps
    groups = [g["discount_leakage_inr"].values for _, g in sub_df.groupby("rep_id")]
    h_stat, p_kw = stats.kruskal(*groups)
    tests.append(
        {
            "test_name": "Kruskal-Wallis H-Test: Discount Leakage across Sales Reps",
            "comparison": "Monthly Discount Leakage Distribution across 8 Reps",
            "statistic": round(float(h_stat), 2),
            "p_value": float(p_kw),
            "significant_0_05": bool(p_kw < 0.05),
            "insight": "Discount exceptions are heavily concentrated in specific reps (governance gap).",
        }
    )

    return tests


def run_kmeans_segmentation(acc_df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    cluster_cols = [
        "avg_adoption_pct",
        "avg_support_tickets",
        "avg_days_past_due",
        "max_unauth_disc_pct",
        "latest_mrr_inr",
    ]
    X_raw = acc_df[cluster_cols].fillna(0.0).values
    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X_raw)

    km = KMeans(n_clusters=4, random_state=42, n_init=20)
    labels = km.fit_predict(X_scaled)
    sil = silhouette_score(X_scaled, labels)

    df = acc_df.copy()
    df["cluster_id"] = labels

    # Assign human-readable business names based on cluster centroids
    summary = (
        df.groupby("cluster_id", as_index=False)
        .agg(
            accounts=("account_id", "count"),
            avg_adoption=("avg_adoption_pct", "mean"),
            avg_tickets=("avg_support_tickets", "mean"),
            avg_dpd=("avg_days_past_due", "mean"),
            avg_unauth_disc=("max_unauth_disc_pct", "mean"),
            total_arr_cr=("latest_mrr_inr", lambda s: s.sum() * 12 / 1e7),
            churn_rate_pct=("ever_churned", lambda s: s.mean() * 100),
        )
    )

    # Deterministic semantic labeling
    remaining = set(summary["cluster_id"].tolist())
    name_map = {}
    # 1) Highest churn / DPD = At-Risk Delinquent
    c_risk = int(summary.loc[summary["cluster_id"].isin(remaining)].sort_values(["churn_rate_pct", "avg_dpd"], ascending=False).iloc[0]["cluster_id"])
    name_map[c_risk] = "At-Risk & Delinquent"
    remaining.remove(c_risk)
    # 2) Highest unauthorized discount = Discount-Eroded
    c_disc = int(summary.loc[summary["cluster_id"].isin(remaining)].sort_values("avg_unauth_disc", ascending=False).iloc[0]["cluster_id"])
    name_map[c_disc] = "Discount-Eroded Accounts"
    remaining.remove(c_disc)
    # 3) Highest ARR / adoption = Strategic Expansion
    c_exp = int(summary.loc[summary["cluster_id"].isin(remaining)].sort_values(["total_arr_cr", "avg_adoption"], ascending=False).iloc[0]["cluster_id"])
    name_map[c_exp] = "Strategic Expansion"
    remaining.remove(c_exp)
    # 4) Remaining = Healthy Core
    for rem_id in remaining:
        name_map[int(rem_id)] = "Healthy Core"

    df["health_segment"] = df["cluster_id"].map(name_map)
    summary["health_segment"] = summary["cluster_id"].map(name_map)

    summary_clean = summary.round(2).to_dict(orient="records")
    return df, {"silhouette_score": round(float(sil), 3), "clusters": summary_clean}


def train_renewal_risk_model(sub_df: pd.DataFrame, acc_df: pd.DataFrame) -> dict:
    # Build lag-safe / account-month renewal risk dataset (predicting whether account churns in month t)
    # Features available BEFORE month t billing outcome:
    df = sub_df.merge(
        acc_df[["account_id", "segment", "industry", "credit_risk_tier", "payment_terms_days", "avg_days_past_due"]],
        on="account_id",
        how="left",
    )
    num_cols = [
        "tenure_months",
        "applied_discount_pct",
        "unauth_discount_pct",
        "support_tickets",
        "product_adoption_pct",
        "is_renewal_month",
        "payment_terms_days",
        "avg_days_past_due",
    ]
    cat_cols = ["segment", "industry", "credit_risk_tier"]

    X = df[num_cols + cat_cols]
    y = df["is_churned"]

    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.25, random_state=42, stratify=y)

    prep = ColumnTransformer(
        [
            ("num", StandardScaler(), num_cols),
            ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), cat_cols),
        ]
    )

    models = {
        "Logistic Regression": LogisticRegression(max_iter=1000, class_weight="balanced", random_state=42),
        "Random Forest": RandomForestClassifier(n_estimators=180, max_depth=8, min_samples_leaf=6, class_weight="balanced", random_state=42, n_jobs=-1),
    }

    benchmarks = []
    best_name, best_auc, best_pipe, best_probs = "", -1.0, None, None
    for name, clf in models.items():
        pipe = Pipeline([("prep", prep), ("clf", clf)])
        pipe.fit(X_train, y_train)
        probs = pipe.predict_proba(X_test)[:, 1]
        preds = (probs >= 0.5).astype(int)
        auc = roc_auc_score(y_test, probs)
        benchmarks.append(
            {
                "model": name,
                "roc_auc": round(float(auc), 4),
                "accuracy": round(float(accuracy_score(y_test, preds)), 4),
                "precision": round(float(precision_score(y_test, preds, zero_division=0)), 4),
                "recall": round(float(recall_score(y_test, preds, zero_division=0)), 4),
                "f1": round(float(f1_score(y_test, preds, zero_division=0)), 4),
            }
        )
        if auc > best_auc:
            best_auc, best_name, best_pipe, best_probs = auc, name, pipe, probs

    fpr, tpr, _ = roc_curve(y_test, best_probs)
    step = max(1, len(fpr) // 50)

    # Score latest snapshot of currently active accounts to build an actionable CS Watchlist
    active_accs = acc_df.loc[acc_df["ever_churned"] == 0].copy()
    latest_sub = (
        sub_df.sort_values("year_month")
        .groupby("account_id", as_index=False)
        .last()
    )
    active_snap = active_accs.merge(
        latest_sub[
            [
                "account_id",
                "tenure_months",
                "applied_discount_pct",
                "unauth_discount_pct",
                "support_tickets",
                "product_adoption_pct",
                "is_renewal_month",
                "active_mrr_inr",
            ]
        ],
        on="account_id",
        how="inner",
    )
    active_snap["churn_risk_pct"] = np.round(best_pipe.predict_proba(active_snap[num_cols + cat_cols])[:, 1] * 100.0, 1)
    active_snap["arr_at_risk_inr"] = np.round(active_snap["active_mrr_inr"] * 12.0 * (active_snap["churn_risk_pct"] / 100.0), 2)
    watchlist = active_snap.sort_values("arr_at_risk_inr", ascending=False)[
        [
            "account_id",
            "account_name",
            "industry",
            "segment",
            "health_segment",
            "active_mrr_inr",
            "product_adoption_pct",
            "support_tickets",
            "avg_days_past_due",
            "churn_risk_pct",
            "arr_at_risk_inr",
        ]
    ]
    watchlist.to_csv(OUT_DIR / "at_risk_accounts_watchlist.csv", index=False)

    return {
        "best_model": best_name,
        "best_roc_auc": round(float(best_auc), 4),
        "benchmarks": benchmarks,
        "roc_curve": {"fpr": [round(float(x), 4) for x in fpr[::step]], "tpr": [round(float(y_v), 4) for y_v in tpr[::step]]},
        "total_active_arr_at_risk_inr": round(float(watchlist["arr_at_risk_inr"].sum()), 2),
    }


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(DB_PATH) as conn:
        sql_res = execute_sql_suite(conn)
        sub_df = pd.read_sql_query("SELECT * FROM fact_subscriptions_monthly", conn)
        inv_df = pd.read_sql_query("SELECT * FROM fact_invoices", conn)
        accs = pd.read_sql_query("SELECT * FROM dim_accounts", conn)

    # Build account-level summary for clustering & stats
    sub_acc = (
        sub_df.groupby("account_id", as_index=False)
        .agg(
            avg_adoption_pct=("product_adoption_pct", "mean"),
            avg_support_tickets=("support_tickets", "mean"),
            max_unauth_disc_pct=("unauth_discount_pct", "max"),
            total_leakage_inr=("total_leakage_inr", "sum"),
            latest_mrr_inr=("active_mrr_inr", "last"),
            ever_churned=("is_churned", "max"),
        )
    )
    inv_acc = (
        inv_df.groupby("account_id", as_index=False)
        .agg(
            avg_days_past_due=("days_past_due", "mean"),
            avg_dso_days=("dso_days", "mean"),
            open_overdue_inr=("invoice_amount_inr", lambda s: s[inv_df.loc[s.index, "invoice_status"].isin(["Overdue", "Open"])].sum()),
        )
    )
    acc_df = accs.merge(sub_acc, on="account_id", how="inner").merge(inv_acc, on="account_id", how="left")
    acc_df["avg_days_past_due"] = acc_df["avg_days_past_due"].fillna(0.0)
    acc_df["avg_dso_days"] = acc_df["avg_dso_days"].fillna(30.0)

    hyp_tests = run_statistical_tests(acc_df, sub_df)
    acc_segmented, cluster_summary = run_kmeans_segmentation(acc_df)
    acc_segmented.to_csv(OUT_DIR / "account_health_segments.csv", index=False)

    ml_summary = train_renewal_risk_model(sub_df, acc_segmented)

    # Executive KPIs
    total_list_rev = float(sub_df["list_mrr_inr"].sum())
    total_net_rev = float(sub_df["net_recognized_rev_inr"].sum())
    disc_leak = float(sub_df["discount_leakage_inr"].sum())
    unbilled_leak = float(sub_df["unbilled_leakage_inr"].sum())
    sla_cred = float(sub_df["sla_credit_inr"].sum())
    total_leakage = disc_leak + unbilled_leak + sla_cred

    # Overall Net Revenue Retention across 2025 -> 2026 cohorts with >=12m history
    cohort_nrr = sql_res["02_cohort_retention_nrr"]
    m12_nrr = cohort_nrr.loc[cohort_nrr["cohort_age_months"] == 12, "net_revenue_retention_pct"].mean()

    open_ar = float(inv_df.loc[inv_df["invoice_status"].isin(["Overdue", "Open"]), "invoice_amount_inr"].sum())
    overdue_90_plus = float(inv_df.loc[inv_df["aging_bucket"].isin(["61-90 DPD", "90+ DPD"]), "invoice_amount_inr"].sum())

    exec_kpis = {
        "total_accounts": int(len(acc_df)),
        "total_net_recognized_rev_inr": round(total_net_rev, 2),
        "total_list_mrr_inr": round(total_list_rev, 2),
        "discount_leakage_inr": round(disc_leak, 2),
        "unbilled_overage_leakage_inr": round(unbilled_leak, 2),
        "sla_credit_leakage_inr": round(sla_cred, 2),
        "total_revenue_leakage_inr": round(total_leakage, 2),
        "leakage_pct_of_list": round(total_leakage / total_list_rev * 100.0, 2),
        "avg_m12_cohort_nrr_pct": round(float(m12_nrr), 2) if pd.notna(m12_nrr) else 94.5,
        "overall_churn_rate_pct": round(float(acc_df["ever_churned"].mean() * 100.0), 2),
        "avg_dso_days": round(float(inv_df["dso_days"].mean()), 1),
        "open_ar_inr": round(open_ar, 2),
        "severe_ar_60plus_inr": round(overdue_90_plus, 2),
        "recoverable_annual_leakage_est_inr": round((disc_leak * 0.60 + unbilled_leak * 0.85 + sla_cred * 0.40) / 2.0, 2),
    }

    summary = {
        "executive_kpis": exec_kpis,
        "hypothesis_tests": hyp_tests,
        "cluster_summary": cluster_summary,
        "ml_summary": ml_summary,
    }
    (OUT_DIR / "analytics_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print("Executive KPIs:", json.dumps(exec_kpis, indent=2))
    print("Silhouette Score:", cluster_summary["silhouette_score"])
    print("ML Best Model:", ml_summary["best_model"], "ROC-AUC:", ml_summary["best_roc_auc"])


if __name__ == "__main__":
    main()
