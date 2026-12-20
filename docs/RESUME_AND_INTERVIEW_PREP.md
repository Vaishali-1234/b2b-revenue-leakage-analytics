# Resume Bullets & Interview Prep — B2B Revenue Leakage, Cohort NRR & A/R Analytics

## 1. Resume-Ready Project Section (Pairs Cleanly with Supply Chain Project)

**B2B Revenue Leakage, Cohort NRR & A/R Aging Analytics** | *SQL, Python, Power BI, Excel, K-Means, SciPy*
* Built a **dual-fact Star Schema Data Warehouse** (SQLite & Power BI CSVs) across **480 B2B accounts (7,470 subscription months, 7,381 invoices)** to audit **₹91.45 Cr** in net revenue and uncover **₹2.51 Cr** in margin leakage (unauthorized discounts, unbilled usage overages, and SLA credits).
* Authored SQL cohort retention (`FIRST_VALUE`, `LAG`), rep governance, and **A/R aging (DSO 41.5 days)** queries; proved via **Two-Proportion Z-test (`p = 0.00044`)** and **Kruskal-Wallis (`p < 1e-100`)** that unauthorized discounts drive **+17.3 pts higher churn**.
* Segmented accounts using **K-Means clustering** (4 health tiers) and trained a **Random Forest renewal risk classifier (0.7616 ROC-AUC)**, delivering a **4-tab interactive Plotly dashboard** and **formula-driven Excel NRR & A/R workbook** targeting **₹80.79L/yr** in recoverable leakage.

---

## 2. How Both Projects Complement Each Other in a CGI Interview
* **Project 1 (Supply Chain OTIF & ABC-XYZ):** Shows **Operations/Logistics**, Safety Stock math, **Gradient Boosting**, and SLA bottleneck optimization.
* **Project 2 (B2B Revenue Leakage & Cohort NRR):** Shows **Commercial Finance & Retention**, **Cohort NRR % Heatmaps**, **A/R Aging & DSO**, **K-Means Unsupervised Clustering**, and **Sales Governance Hypothesis Testing**.

## 3. Top Interview Questions & Answers
1. **How is Cohort NRR calculated in SQL?** Using `FIRST_VALUE()` over `cohort_age_months` (`tenure_months - 1`) partitioned by `cohort_quarter`, comparing current retained MRR (including expansion/contraction) to the cohort's Month-0 starting MRR.
2. **Why use Spearman correlation & Kruskal-Wallis instead of standard Pearson/ANOVA?** Invoice Days Past Due and Rep Discount Leakage are heavily right-skewed with outliers, so non-parametric rank tests (`Spearman ρ = -0.369`, `Kruskal-Wallis H = 486.62`) give valid p-values without normality assumptions.
3. **Why K-Means + Supervised Random Forest together?** K-Means discovers holistic account personas (*Strategic Expansion* vs *Discount-Eroded* vs *At-Risk Delinquent*) for executive strategy, while Random Forest assigns an individual monthly churn probability so Customer Success teams prioritize accounts by **Expected ARR at Risk** (`Active MRR × 12 × Risk %`).
