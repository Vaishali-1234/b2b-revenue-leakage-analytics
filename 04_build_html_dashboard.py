"""
04_build_html_dashboard.py
--------------------------
Builds a standalone, interactive, 4-tab executive Plotly HTML dashboard
(`outputs/B2B_Revenue_Leakage_Dashboard.html`).
"""

import json
from pathlib import Path
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent
OUT_DIR = BASE_DIR / "outputs"
SQL_OUT = OUT_DIR / "sql_results"
HTML_PATH = OUT_DIR / "B2B_Revenue_Leakage_Dashboard.html"


def fmt_inr(val: float) -> str:
    if val >= 1e7:
        return f"₹{val / 1e7:.2f} Cr"
    if val >= 1e5:
        return f"₹{val / 1e5:.2f} L"
    return f"₹{val:,.0f}"


def build_dashboard() -> None:
    summary = json.loads((OUT_DIR / "analytics_summary.json").read_text(encoding="utf-8"))
    kpis = summary["executive_kpis"]
    hyp_tests = summary["hypothesis_tests"]
    clusters = summary["cluster_summary"]
    ml = summary["ml_summary"]

    mrr = pd.read_csv(SQL_OUT / "01_monthly_mrr_and_leakage.csv")
    cohort = pd.read_csv(SQL_OUT / "02_cohort_retention_nrr.csv")
    reps = pd.read_csv(SQL_OUT / "03_rep_discount_governance.csv")
    ar = pd.read_csv(SQL_OUT / "04_ar_aging_and_dso.csv")
    ind = pd.read_csv(SQL_OUT / "05_industry_leakage_summary.csv")
    watchlist = pd.read_csv(OUT_DIR / "at_risk_accounts_watchlist.csv").head(25)

    # Cohort Heatmap Pivot (Age 0..16)
    piv = cohort.loc[cohort["cohort_age_months"] <= 16].pivot(
        index="cohort_quarter", columns="cohort_age_months", values="net_revenue_retention_pct"
    )
    piv = piv.sort_index(ascending=False)

    # A/R Aging grouped by aging_bucket
    bucket_order = ["Current (0d)", "1-30 DPD", "31-60 DPD", "61-90 DPD", "90+ DPD"]
    ar_agg = ar.groupby("aging_bucket", as_index=False).agg(
        total_billed_lakhs=("total_billed_lakhs", "sum"),
        open_receivable_lakhs=("open_receivable_lakhs", "sum"),
        invoice_count=("invoice_count", "sum"),
    )
    ar_agg["order"] = ar_agg["aging_bucket"].map({b: i for i, b in enumerate(bucket_order)})
    ar_agg = ar_agg.sort_values("order")

    payload = {
        "mrr": mrr.to_dict(orient="list"),
        "reps": reps.to_dict(orient="list"),
        "ind": ind.to_dict(orient="list"),
        "ar_agg": ar_agg.to_dict(orient="list"),
        "ar_seg": ar.to_dict(orient="list"),
        "cohort_heatmap": {
            "x": [f"M{int(c)}" for c in piv.columns],
            "y": piv.index.tolist(),
            "z": [[None if pd.isna(v) else round(float(v), 1) for v in row] for row in piv.values],
        },
        "clusters": clusters["clusters"],
        "ml": ml,
        "leakage_breakdown": {
            "labels": ["Unauthorized Discounts", "SLA Credits", "Unbilled Overages"],
            "values": [
                round(kpis["discount_leakage_inr"] / 1e5, 2),
                round(kpis["sla_credit_leakage_inr"] / 1e5, 2),
                round(kpis["unbilled_overage_leakage_inr"] / 1e5, 2),
            ],
        },
    }

    hyp_html = "\n".join(
        f"""
        <tr>
          <td><strong>{t['test_name']}</strong></td>
          <td>{t['comparison']}</td>
          <td>{t['statistic']}</td>
          <td><code>{t['p_value']:.2e}</code></td>
          <td><span class="badge {'badge-ok' if t['significant_0_05'] else 'badge-warn'}">{'Significant (p < 0.05)' if t['significant_0_05'] else 'Not Sig.'}</span></td>
          <td>{t['insight']}</td>
        </tr>
        """
        for t in hyp_tests
    )

    cluster_html = "\n".join(
        f"""
        <tr>
          <td><strong>{c['health_segment']}</strong></td>
          <td>{int(c['accounts'])}</td>
          <td>{c['avg_adoption']}%</td>
          <td>{c['avg_tickets']}</td>
          <td>{c['avg_dpd']} d</td>
          <td>{c['avg_unauth_disc']}%</td>
          <td>₹{c['total_arr_cr']:.2f} Cr</td>
          <td><span class="badge {'badge-danger' if c['churn_rate_pct'] >= 30 else 'badge-ok'}">{c['churn_rate_pct']}%</span></td>
        </tr>
        """
        for c in clusters["clusters"]
    )

    watch_html = "\n".join(
        f"""
        <tr>
          <td><code>{r['account_id']}</code></td>
          <td>{r['account_name']}</td>
          <td>{r['segment']}</td>
          <td>{r['health_segment']}</td>
          <td>₹{r['active_mrr_inr']:,.0f}</td>
          <td>{r['product_adoption_pct']}%</td>
          <td>{r['avg_days_past_due']:.1f} d</td>
          <td><span class="badge {'badge-danger' if r['churn_risk_pct'] >= 45 else 'badge-warn'}">{r['churn_risk_pct']}%</span></td>
          <td><strong>{fmt_inr(r['arr_at_risk_inr'])}</strong></td>
        </tr>
        """
        for r in watchlist.to_dict(orient="records")
    )

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>B2B Revenue Leakage, Cohort NRR & A/R Aging Analytics</title>
  <script src="https://cdn.plot.ly/plotly-2.32.0.min.js"></script>
  <style>
    :root {{
      --ink: #0f172a; --indigo: #4338ca; --emerald: #059669;
      --amber: #d97706; --rose: #e11d48; --bg: #f8fafc;
      --card: #ffffff; --border: #e2e8f0; --muted: #64748b;
    }}
    * {{ box-sizing: border-box; }}
    body {{ margin: 0; font-family: 'Segoe UI', system-ui, sans-serif; background: var(--bg); color: var(--ink); }}
    header {{
      background: linear-gradient(135deg, #1e1b4b 0%, #3730a3 55%, #065f46 100%);
      color: #fff; padding: 24px 36px; box-shadow: 0 4px 18px rgba(15,23,42,0.2);
    }}
    header h1 {{ margin: 0 0 6px 0; font-size: 24px; }}
    header p {{ margin: 0; font-size: 13.5px; color: #e2e8f0; }}
    .pills {{ display: flex; flex-wrap: wrap; gap: 10px; margin-top: 12px; }}
    .pill {{ background: rgba(255,255,255,0.14); border: 1px solid rgba(255,255,255,0.24); padding: 4px 12px; border-radius: 999px; font-size: 12px; }}
    .nav-tabs {{ display: flex; gap: 8px; padding: 14px 36px 0 36px; background: #fff; border-bottom: 1px solid var(--border); flex-wrap: wrap; }}
    .tab-btn {{ padding: 11px 18px; border: none; background: transparent; cursor: pointer; font-size: 14px; font-weight: 600; color: var(--muted); border-bottom: 3px solid transparent; }}
    .tab-btn.active {{ color: var(--indigo); border-bottom-color: var(--indigo); }}
    .container {{ max-width: 1400px; margin: 24px auto; padding: 0 28px 40px 28px; }}
    .kpi-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 16px; margin-bottom: 22px; }}
    .kpi-card {{ background: var(--card); border: 1px solid var(--border); border-radius: 14px; padding: 16px 18px; border-top: 4px solid var(--indigo); box-shadow: 0 2px 8px rgba(15,23,42,0.04); }}
    .kpi-card.emerald {{ border-top-color: var(--emerald); }}
    .kpi-card.rose {{ border-top-color: var(--rose); }}
    .kpi-card.amber {{ border-top-color: var(--amber); }}
    .kpi-label {{ font-size: 12px; font-weight: 600; color: var(--muted); text-transform: uppercase; }}
    .kpi-value {{ font-size: 26px; font-weight: 700; margin: 6px 0 4px 0; }}
    .kpi-sub {{ font-size: 12px; color: var(--muted); }}
    .tab-panel {{ display: none; }}
    .tab-panel.active {{ display: block; }}
    .grid-2 {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(520px, 1fr)); gap: 20px; margin-bottom: 20px; }}
    .card {{ background: var(--card); border: 1px solid var(--border); border-radius: 14px; padding: 18px 20px; margin-bottom: 20px; box-shadow: 0 2px 10px rgba(15,23,42,0.04); }}
    .card h3 {{ margin: 0 0 4px 0; font-size: 16px; }}
    .sub {{ font-size: 12.5px; color: var(--muted); margin-bottom: 12px; }}
    .chart-box {{ width: 100%; height: 370px; }}
    .insight {{ background: #eef2ff; border-left: 4px solid var(--indigo); padding: 12px 16px; border-radius: 8px; font-size: 13.5px; color: #1e1b4b; margin-bottom: 18px; }}
    table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
    th, td {{ padding: 9px 10px; text-align: left; border-bottom: 1px solid var(--border); }}
    th {{ background: #f8fafc; font-weight: 600; }}
    .badge {{ padding: 3px 9px; border-radius: 999px; font-size: 11.5px; font-weight: 600; }}
    .badge-ok {{ background: #dcfce7; color: #166534; }}
    .badge-warn {{ background: #fef3c7; color: #92400e; }}
    .badge-danger {{ background: #ffe4e6; color: #9f1239; }}
    @media (max-width: 768px) {{ .grid-2 {{ grid-template-columns: 1fr; }} }}
  </style>
</head>
<body>
  <header>
    <h1>B2B Enterprise Revenue Leakage, Cohort NRR & A/R Aging Analytics</h1>
    <p>Dual-Fact Star Schema (SQLite + Power BI Ready) · Cohort Retention · K-Means Account Health · Renewal Risk Modeling</p>
    <div class="pills">
      <span class="pill">{kpis['total_accounts']} B2B Accounts · 4 Service Tiers</span>
      <span class="pill">M12 Avg Cohort NRR: {kpis['avg_m12_cohort_nrr_pct']}%</span>
      <span class="pill">K-Means Silhouette: {clusters['silhouette_score']} (4 Segments)</span>
      <span class="pill">Churn Model ROC-AUC: {ml['best_roc_auc']:.3f} ({ml['best_model']})</span>
    </div>
  </header>

  <div class="nav-tabs">
    <button class="tab-btn active" onclick="switchTab('leakage', this)">1. Revenue & Leakage Audit</button>
    <button class="tab-btn" onclick="switchTab('cohorts', this)">2. Cohort NRR Heatmap</button>
    <button class="tab-btn" onclick="switchTab('aging', this)">3. A/R Aging & DSO</button>
    <button class="tab-btn" onclick="switchTab('health', this)">4. K-Means Health & Churn Risk</button>
  </div>

  <div class="container">
    <div class="kpi-grid">
      <div class="kpi-card emerald">
        <div class="kpi-label">Net Recognized Revenue (24M)</div>
        <div class="kpi-value">{fmt_inr(kpis['total_net_recognized_rev_inr'])}</div>
        <div class="kpi-sub">Cumulative Churn: {kpis['overall_churn_rate_pct']}%</div>
      </div>
      <div class="kpi-card rose">
        <div class="kpi-label">Total Revenue Leakage (24M)</div>
        <div class="kpi-value">{fmt_inr(kpis['total_revenue_leakage_inr'])}</div>
        <div class="kpi-sub">Recoverable Est.: {fmt_inr(kpis['recoverable_annual_leakage_est_inr'])}/yr</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">M12 Avg Cohort NRR %</div>
        <div class="kpi-value">{kpis['avg_m12_cohort_nrr_pct']}%</div>
        <div class="kpi-sub">Net expansion minus churn</div>
      </div>
      <div class="kpi-card amber">
        <div class="kpi-label">Average DSO & Open A/R</div>
        <div class="kpi-value">{kpis['avg_dso_days']} days</div>
        <div class="kpi-sub">Open A/R: {fmt_inr(kpis['open_ar_inr'])} (60+ DPD: {fmt_inr(kpis['severe_ar_60plus_inr'])})</div>
      </div>
    </div>

    <!-- TAB 1 -->
    <div id="tab-leakage" class="tab-panel active">
      <div class="insight">
        <strong>Governance Finding:</strong> Unauthorized discounting accounts for the largest share of revenue leakage, heavily concentrated in two sales reps (Kruskal-Wallis p &lt; 0.05), followed by unbilled API overages and SLA credits.
      </div>
      <div class="card">
        <h3>Monthly Net Recognized Revenue vs. Leakage Streams (₹ Lakhs)</h3>
        <div class="sub">24-month trend comparing net recognized revenue against discount, unbilled overage & SLA credit leakage</div>
        <div id="chart-mrr-leakage" class="chart-box"></div>
      </div>
      <div class="grid-2">
        <div class="card">
          <h3>Leakage Composition Breakdown (₹ Lakhs)</h3>
          <div class="sub">Share of total revenue leakage across the 3 audit pillars</div>
          <div id="chart-leakage-pie" class="chart-box"></div>
        </div>
        <div class="card">
          <h3>Sales Rep Discount Leakage & Exception Rate</h3>
          <div class="sub">Comparing unauthorized discount frequency vs. total margin erosion</div>
          <div id="chart-rep-gov" class="chart-box"></div>
        </div>
      </div>
    </div>

    <!-- TAB 2 -->
    <div id="tab-cohorts" class="tab-panel">
      <div class="card">
        <h3>Quarterly Cohort Net Revenue Retention (NRR %) Heatmap</h3>
        <div class="sub">SQL window-function cohort tracking from Month 0 to Month 16 (&gt;100% = net expansion)</div>
        <div id="chart-cohort-heatmap" class="chart-box" style="height:430px;"></div>
      </div>
      <div class="card">
        <h3>Industry Revenue Leakage vs. Average Product Adoption</h3>
        <div class="sub">Identifying verticals with high margin erosion and weak platform adoption</div>
        <div id="chart-industry" class="chart-box"></div>
      </div>
    </div>

    <!-- TAB 3 -->
    <div id="tab-aging" class="tab-panel">
      <div class="grid-2">
        <div class="card">
          <h3>Open A/R Exposure & Billed Volume by Aging Bucket</h3>
          <div class="sub">Tracking collections risk from Current (0d) through 90+ Days Past Due (DPD)</div>
          <div id="chart-ar-buckets" class="chart-box"></div>
        </div>
        <div class="card">
          <h3>Average DSO (Days Sales Outstanding) by Customer Segment</h3>
          <div class="sub">Comparing payment velocity across SMB, Mid-Market, Enterprise & Strategic tiers</div>
          <div id="chart-dso-seg" class="chart-box"></div>
        </div>
      </div>
    </div>

    <!-- TAB 4 -->
    <div id="tab-health" class="tab-panel">
      <div class="grid-2">
        <div class="card">
          <h3>K-Means Customer Health Segments (Adoption vs. Payment Delay)</h3>
          <div class="sub">4 unsupervised clusters sized by ARR (Silhouette = {clusters['silhouette_score']})</div>
          <div id="chart-kmeans" class="chart-box"></div>
        </div>
        <div class="card">
          <h3>ROC Curve — Account Churn / Non-Renewal Risk Model</h3>
          <div class="sub">{ml['best_model']} ROC-AUC = {ml['best_roc_auc']:.4f} | Active ARR at Risk: {fmt_inr(ml['total_active_arr_at_risk_inr'])}</div>
          <div id="chart-roc" class="chart-box"></div>
        </div>
      </div>

      <div class="card">
        <h3>K-Means Cluster Profiles</h3>
        <table>
          <thead><tr><th>Health Segment</th><th>Accounts</th><th>Avg Adoption</th><th>Avg Tickets</th><th>Avg DPD</th><th>Max Unauth Disc</th><th>ARR</th><th>Churn Rate</th></tr></thead>
          <tbody>{cluster_html}</tbody>
        </table>
      </div>

      <div class="card">
        <h3>Statistical Hypothesis Testing Results</h3>
        <table>
          <thead><tr><th>Test</th><th>Comparison</th><th>Statistic</th><th>p-value</th><th>Status</th><th>Insight</th></tr></thead>
          <tbody>{hyp_html}</tbody>
        </table>
      </div>

      <div class="card">
        <h3>Top 25 Active Accounts Ranked by Expected ARR at Risk</h3>
        <table>
          <thead><tr><th>Account ID</th><th>Name</th><th>Segment</th><th>Health Cluster</th><th>Active MRR</th><th>Adoption</th><th>Avg DPD</th><th>Churn Risk</th><th>Expected ARR at Risk</th></tr></thead>
          <tbody>{watch_html}</tbody>
        </table>
      </div>
    </div>
  </div>

  <script>
    const D = {json.dumps(payload)};
    function switchTab(name, btn) {{
      document.querySelectorAll('.tab-panel').forEach(p => p.classList.remove('active'));
      document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
      document.getElementById('tab-' + name).classList.add('active');
      btn.classList.add('active');
      window.dispatchEvent(new Event('resize'));
    }}

    Plotly.newPlot('chart-mrr-leakage', [
      {{ x: D.mrr.year_month, y: D.mrr.net_recognized_rev_lakhs, name: 'Net Recognized Rev (₹L)', type: 'scatter', mode: 'lines+markers', line: {{ color: '#059669', width: 3 }} }},
      {{ x: D.mrr.year_month, y: D.mrr.discount_leakage_lakhs, name: 'Discount Leakage (₹L)', type: 'bar', yaxis: 'y2', marker: {{ color: '#e11d48', opacity: 0.7 }} }},
      {{ x: D.mrr.year_month, y: D.mrr.unbilled_overage_lakhs, name: 'Unbilled Overage (₹L)', type: 'bar', yaxis: 'y2', marker: {{ color: '#d97706', opacity: 0.8 }} }},
      {{ x: D.mrr.year_month, y: D.mrr.sla_credit_lakhs, name: 'SLA Credits (₹L)', type: 'bar', yaxis: 'y2', marker: {{ color: '#4338ca', opacity: 0.7 }} }}
    ], {{
      barmode: 'stack', margin: {{ t: 20, r: 60, b: 45, l: 55 }},
      yaxis: {{ title: 'Net Recognized Revenue (₹ Lakhs)' }},
      yaxis2: {{ title: 'Monthly Leakage (₹ Lakhs)', overlaying: 'y', side: 'right', showgrid: false }},
      legend: {{ orientation: 'h', y: -0.2 }}, hovermode: 'x unified'
    }}, {{ responsive: true }});

    Plotly.newPlot('chart-leakage-pie', [{{
      labels: D.leakage_breakdown.labels, values: D.leakage_breakdown.values,
      type: 'pie', hole: 0.48, marker: {{ colors: ['#e11d48', '#4338ca', '#d97706'] }}
    }}], {{ margin: {{ t: 20, b: 20, l: 20, r: 20 }} }}, {{ responsive: true }});

    Plotly.newPlot('chart-rep-gov', [
      {{ y: D.reps.rep_name, x: D.reps.total_discount_leakage_lakhs, name: 'Discount Leakage (₹L)', type: 'bar', orientation: 'h', marker: {{ color: '#e11d48' }} }}
    ], {{ margin: {{ t: 10, r: 30, b: 40, l: 130 }}, xaxis: {{ title: 'Total Discount Leakage (₹ Lakhs)' }} }}, {{ responsive: true }});

    Plotly.newPlot('chart-cohort-heatmap', [{{
      z: D.cohort_heatmap.z, x: D.cohort_heatmap.x, y: D.cohort_heatmap.y,
      type: 'heatmap', colorscale: 'RdYlGn', zmin: 70, zmax: 115,
      text: D.cohort_heatmap.z.map(r => r.map(v => v === null ? '' : v + '%')),
      texttemplate: '%{{text}}', hovertemplate: 'Cohort: %{{y}}<br>Age: %{{x}}<br>NRR: %{{z}}%<extra></extra>'
    }}], {{ margin: {{ t: 20, r: 20, b: 45, l: 90 }} }}, {{ responsive: true }});

    Plotly.newPlot('chart-industry', [
      {{ x: D.ind.industry, y: D.ind.total_leakage_lakhs, name: 'Total Leakage (₹L)', type: 'bar', marker: {{ color: '#4338ca' }} }},
      {{ x: D.ind.industry, y: D.ind.avg_adoption_pct, name: 'Avg Adoption %', type: 'scatter', mode: 'lines+markers', yaxis: 'y2', line: {{ color: '#059669', width: 3 }} }}
    ], {{
      margin: {{ t: 20, r: 55, b: 50, l: 55 }},
      yaxis: {{ title: 'Leakage (₹ Lakhs)' }}, yaxis2: {{ title: 'Adoption %', overlaying: 'y', side: 'right', range: [50, 100] }},
      legend: {{ orientation: 'h', y: -0.2 }}
    }}, {{ responsive: true }});

    Plotly.newPlot('chart-ar-buckets', [
      {{ x: D.ar_agg.aging_bucket, y: D.ar_agg.open_receivable_lakhs, name: 'Open/Overdue A/R (₹L)', type: 'bar', marker: {{ color: ['#10b981', '#fbbf24', '#f97316', '#ef4444', '#9f1239'] }} }}
    ], {{ margin: {{ t: 20, r: 20, b: 50, l: 55 }}, yaxis: {{ title: 'Open Receivable (₹ Lakhs)' }} }}, {{ responsive: true }});

    // Avg DSO by Segment
    const segDso = {{}};
    D.ar_seg.segment.forEach((s, i) => {{
      if (!segDso[s]) segDso[s] = {{ sum: 0, cnt: 0 }};
      segDso[s].sum += D.ar_seg.avg_dso_days[i] * D.ar_seg.invoice_count[i];
      segDso[s].cnt += D.ar_seg.invoice_count[i];
    }});
    const segNames = Object.keys(segDso);
    Plotly.newPlot('chart-dso-seg', [{{
      x: segNames, y: segNames.map(s => +(segDso[s].sum / segDso[s].cnt).toFixed(1)),
      type: 'bar', marker: {{ color: '#3730a3' }}
    }}], {{ margin: {{ t: 20, r: 20, b: 50, l: 55 }}, yaxis: {{ title: 'Weighted Avg DSO (Days)' }} }}, {{ responsive: true }});

    Plotly.newPlot('chart-kmeans', [{{
      x: D.clusters.map(c => c.avg_dpd),
      y: D.clusters.map(c => c.avg_adoption),
      text: D.clusters.map(c => c.health_segment + ' (' + c.accounts + ' accts)'),
      mode: 'markers+text', textposition: 'top center',
      marker: {{
        size: D.clusters.map(c => Math.max(18, c.total_arr_cr * 10)),
        color: D.clusters.map(c => c.churn_rate_pct),
        colorscale: 'RdYlGn', reversescale: true, showscale: false
      }}
    }}], {{
      margin: {{ t: 20, r: 25, b: 50, l: 55 }},
      xaxis: {{ title: 'Avg Invoice Days Past Due (DPD)' }},
      yaxis: {{ title: 'Avg Product Adoption (%)' }}
    }}, {{ responsive: true }});

    Plotly.newPlot('chart-roc', [
      {{ x: D.ml.roc_curve.fpr, y: D.ml.roc_curve.tpr, name: D.ml.best_model + ' (AUC=' + D.ml.best_roc_auc + ')', type: 'scatter', mode: 'lines', line: {{ color: '#4338ca', width: 3 }} }},
      {{ x: [0, 1], y: [0, 1], name: 'Baseline', type: 'scatter', mode: 'lines', line: {{ color: '#94a3b8', dash: 'dash' }} }}
    ], {{
      margin: {{ t: 20, r: 20, b: 50, l: 55 }},
      xaxis: {{ title: 'False Positive Rate' }}, yaxis: {{ title: 'True Positive Rate' }},
      legend: {{ x: 0.45, y: 0.1 }}
    }}, {{ responsive: true }});
  </script>
</body>
</html>
"""
    HTML_PATH.write_text(html, encoding="utf-8")
    print(f"Saved B2B Interactive Dashboard to: {HTML_PATH}")


if __name__ == "__main__":
    build_dashboard()
