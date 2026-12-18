"""Build self-contained offline interactive 3-page Plotly dashboard (in INR) at dashboard/index.html."""

import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd
from plotly.offline import get_plotlyjs
from statsmodels.stats.proportion import proportion_confint

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.config import USD_TO_INR, format_inr, format_inr_short  # noqa: E402

CSV_PATH = ROOT / "data" / "Telco-Customer-Churn.csv"
OUT_HTML = ROOT / "dashboard" / "index.html"
OUT_HTML.parent.mkdir(parents=True, exist_ok=True)


def wilson_ci_pct(churned: int, total: int) -> tuple[float, float]:
    if total == 0:
        return (0.0, 0.0)
    lo, hi = proportion_confint(churned, total, alpha=0.05, method="wilson")
    return round(lo * 100.0, 2), round(hi * 100.0, 2)


def summarize(df: pd.DataFrame, cols: list[str], total_churned_exp_inr: float) -> list[dict]:
    d = df.copy()
    d["churned"] = (d["Churn"] == "Yes").astype(int)
    d["churned_mc_inr"] = np.where(d["Churn"] == "Yes", d["MonthlyCharges_INR"], 0.0)
    g = (
        d.groupby(cols, as_index=False)
        .agg(
            customers=("customerID", "count"),
            churned_customers=("churned", "sum"),
            total_monthly_charges_inr=("MonthlyCharges_INR", "sum"),
            churned_monthly_charges_inr=("churned_mc_inr", "sum"),
        )
    )
    g["churn_rate_pct"] = (100.0 * g["churned_customers"] / g["customers"]).round(2)
    cis = [wilson_ci_pct(int(c), int(n)) for c, n in zip(g["churned_customers"], g["customers"])]
    g["ci_low_pct"] = [x[0] for x in cis]
    g["ci_high_pct"] = [x[1] for x in cis]
    g["total_monthly_charges_inr"] = g["total_monthly_charges_inr"].round(2)
    g["churned_monthly_charges_inr"] = g["churned_monthly_charges_inr"].round(2)
    g["churned_inr_exact"] = g["churned_monthly_charges_inr"].apply(lambda v: format_inr(v, 0))
    g["churned_inr_short"] = g["churned_monthly_charges_inr"].apply(format_inr_short)
    g["share_of_churned_exposure_pct"] = (
        100.0 * g["churned_monthly_charges_inr"] / total_churned_exp_inr
    ).round(2)
    g["small_group_flag"] = g["customers"] < 30
    return g.to_dict(orient="records")


def compute_dashboard_payload() -> dict:
    df = pd.read_csv(CSV_PATH)
    df["TotalCharges"] = pd.to_numeric(df["TotalCharges"], errors="coerce")
    df["MonthlyCharges_INR"] = df["MonthlyCharges"] * USD_TO_INR
    df["tenure_group"] = np.select(
        [df["tenure"] <= 12, df["tenure"] <= 24],
        ["0-12 months", "13-24 months"],
        default="25+ months",
    )
    q75_inr = float(df["MonthlyCharges_INR"].quantile(0.75))
    q75_label = format_inr(q75_inr, 0)
    df["HighChargeGroup"] = np.where(
        df["MonthlyCharges_INR"] >= q75_inr,
        f"High charge (>= {q75_label})",
        f"Standard (< {q75_label})",
    )

    total_customers = int(len(df))
    churned_customers = int((df["Churn"] == "Yes").sum())
    snapshot_churn_pct = round(100.0 * churned_customers / total_customers, 2)
    ci_lo, ci_hi = wilson_ci_pct(churned_customers, total_customers)
    total_mc_inr = round(float(df["MonthlyCharges_INR"].sum()), 2)
    churned_mc_inr = round(float(df.loc[df["Churn"] == "Yes", "MonthlyCharges_INR"].sum()), 2)
    charge_share_pct = round(100.0 * churned_mc_inr / total_mc_inr, 2)
    mean_churned_inr = round(float(df.loc[df["Churn"] == "Yes", "MonthlyCharges_INR"].mean()), 2)
    mean_retained_inr = round(float(df.loc[df["Churn"] == "No", "MonthlyCharges_INR"].mean()), 2)

    contract_data = sorted(
        summarize(df, ["Contract"], churned_mc_inr),
        key=lambda x: x["churn_rate_pct"],
        reverse=True,
    )
    tenure_order = {"0-12 months": 0, "13-24 months": 1, "25+ months": 2}
    tenure_data = sorted(
        summarize(df, ["tenure_group"], churned_mc_inr),
        key=lambda x: tenure_order[x["tenure_group"]],
    )

    ct_data = summarize(df, ["Contract", "tenure_group"], churned_mc_inr)
    ct_ranked = sorted(
        ct_data,
        key=lambda x: (-x["churned_monthly_charges_inr"], -x["churn_rate_pct"]),
    )
    for idx, row in enumerate(ct_ranked, start=1):
        row["exposure_rank"] = idx
        row["segment_label"] = f"{row['Contract']} | {row['tenure_group']}"

    inet = df[df["InternetService"] != "No"].copy()
    tech_contract = summarize(inet, ["Contract", "TechSupport"], churned_mc_inr)

    high_charge = sorted(
        summarize(df, ["HighChargeGroup"], churned_mc_inr),
        key=lambda x: x["churn_rate_pct"],
        reverse=True,
    )

    return {
        "baseline": {
            "total_customers": total_customers,
            "churned_customers": churned_customers,
            "retained_customers": total_customers - churned_customers,
            "snapshot_churn_pct": snapshot_churn_pct,
            "ci_low_pct": ci_lo,
            "ci_high_pct": ci_hi,
            "total_mc_exact": format_inr(total_mc_inr, 0),
            "total_mc_short": format_inr_short(total_mc_inr),
            "churned_mc_exact": format_inr(churned_mc_inr, 0),
            "churned_mc_short": format_inr_short(churned_mc_inr),
            "churned_charge_share_pct": charge_share_pct,
            "mean_churned_exact": format_inr(mean_churned_inr, 0),
            "mean_retained_exact": format_inr(mean_retained_inr, 0),
            "q75_exact": q75_label,
            "rate_per_dollar": int(USD_TO_INR),
            "internet_customers": int(len(inet)),
            "blank_total_charges": int(df["TotalCharges"].isna().sum()),
        },
        "contract": contract_data,
        "tenure": tenure_data,
        "contract_tenure_ranked": ct_ranked,
        "tech_contract": tech_contract,
        "high_charge": high_charge,
    }


def build_html(payload: dict) -> str:
    plotly_js = get_plotlyjs()
    data_json = json.dumps(payload)
    rate = payload["baseline"]["rate_per_dollar"]

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Telecom Customer Retention &amp; Monthly Charge Exposure Dashboard</title>
  <script>{plotly_js}</script>
  <style>
    :root {{
      --bg: #f4f6fb;
      --surface: #ffffff;
      --surface-alt: #f8fafc;
      --border: #e2e8f0;
      --text: #0f172a;
      --muted: #475569;
      --primary: #1d4ed8;
      --primary-soft: #eff6ff;
      --danger: #dc2626;
      --danger-soft: #fef2f2;
      --amber: #d97706;
      --success: #059669;
      --shadow: 0 2px 10px rgba(15, 23, 42, 0.06);
      --radius: 12px;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.5;
    }}
    header {{
      background: linear-gradient(135deg, #0f172a 0%, #1e3a8a 100%);
      color: #ffffff;
      padding: 20px 28px 16px;
      border-bottom: 3px solid #3b82f6;
    }}
    .header-top {{
      max-width: 1320px;
      margin: 0 auto;
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: flex-end;
      gap: 12px;
    }}
    h1 {{ margin: 0; font-size: 1.45rem; font-weight: 700; letter-spacing: -0.01em; }}
    .subtitle {{ margin: 4px 0 0; color: #cbd5e1; font-size: 0.9rem; }}
    .scope-pill {{
      background: rgba(255, 255, 255, 0.14);
      border: 1px solid rgba(255, 255, 255, 0.28);
      padding: 6px 12px;
      border-radius: 999px;
      font-size: 0.78rem;
      color: #f8fafc;
      white-space: nowrap;
    }}
    nav.tabs {{
      max-width: 1320px;
      margin: 14px auto 0;
      display: flex;
      gap: 8px;
      flex-wrap: wrap;
    }}
    .tab-btn {{
      background: rgba(255, 255, 255, 0.12);
      color: #e2e8f0;
      border: 1px solid rgba(255, 255, 255, 0.2);
      padding: 9px 18px;
      border-radius: 8px;
      cursor: pointer;
      font-size: 0.9rem;
      font-weight: 600;
      transition: all 0.15s ease;
    }}
    .tab-btn:hover {{ background: rgba(255, 255, 255, 0.22); color: #ffffff; }}
    .tab-btn.active {{
      background: #ffffff;
      color: #0f172a;
      border-color: #ffffff;
      box-shadow: 0 2px 6px rgba(0, 0, 0, 0.18);
    }}
    main {{
      max-width: 1320px;
      margin: 20px auto 36px;
      padding: 0 24px;
    }}
    .page {{ display: none; }}
    .page.active {{ display: block; }}
    .kpi-grid {{
      display: grid;
      grid-template-columns: repeat(4, minmax(0, 1fr));
      gap: 16px;
      margin-bottom: 20px;
    }}
    .kpi-card {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 16px 18px;
      box-shadow: var(--shadow);
      border-top: 4px solid var(--primary);
    }}
    .kpi-card.danger {{ border-top-color: var(--danger); }}
    .kpi-card.amber {{ border-top-color: var(--amber); }}
    .kpi-label {{
      font-size: 0.78rem;
      text-transform: uppercase;
      letter-spacing: 0.04em;
      color: var(--muted);
      font-weight: 700;
    }}
    .kpi-value {{
      font-size: 1.65rem;
      font-weight: 800;
      margin: 6px 0 4px;
      color: var(--text);
    }}
    .kpi-sub {{ font-size: 0.82rem; color: var(--muted); }}
    .grid-2 {{
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 18px;
      margin-bottom: 18px;
    }}
    .card {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 18px 20px;
      box-shadow: var(--shadow);
      margin-bottom: 18px;
    }}
    .card h2 {{ margin: 0 0 4px; font-size: 1.05rem; color: var(--text); }}
    .card .card-note {{ margin: 0 0 10px; font-size: 0.83rem; color: var(--muted); }}
    .stat-plain {{
      background: var(--surface-alt);
      border: 1px solid var(--border);
      border-radius: 6px;
      padding: 7px 10px;
      font-size: 0.8rem;
      color: #334155;
      margin-bottom: 10px;
    }}
    .chart-box {{ width: 100%; height: 350px; }}
    .chart-box-tall {{ width: 100%; height: 390px; }}
    .takeaway {{
      background: var(--primary-soft);
      border-left: 4px solid var(--primary);
      border-radius: 8px;
      padding: 14px 18px;
      font-size: 0.92rem;
      color: #1e293b;
    }}
    .highlight-banner {{
      background: var(--danger-soft);
      border: 1px solid #fecaca;
      border-left: 5px solid var(--danger);
      border-radius: var(--radius);
      padding: 16px 20px;
      margin-bottom: 18px;
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 16px;
    }}
    .highlight-banner h3 {{ margin: 0 0 4px; color: #991b1b; font-size: 1.05rem; }}
    .highlight-stats {{ display: flex; gap: 16px; flex-wrap: wrap; }}
    .highlight-stat {{
      background: #ffffff;
      border: 1px solid #fecaca;
      border-radius: 8px;
      padding: 8px 14px;
      text-align: center;
    }}
    .highlight-stat .v {{ font-size: 1.12rem; font-weight: 800; color: #991b1b; }}
    .highlight-stat .k {{ font-size: 0.74rem; color: var(--muted); text-transform: uppercase; }}
    table {{ width: 100%; border-collapse: collapse; font-size: 0.77rem; }}
    th, td {{
      padding: 8px 6px;
      border-bottom: 1px solid var(--border);
      text-align: left;
      white-space: nowrap;
    }}
    th {{
      background: var(--surface-alt);
      font-weight: 700;
      color: var(--muted);
      font-size: 0.71rem;
      text-transform: uppercase;
      letter-spacing: 0.02em;
    }}
    td.num, th.num {{ text-align: right; }}
    tr.selected-row {{ background: #fef2f2; font-weight: 600; }}
    tr.clickable-row {{ cursor: pointer; }}
    tr.clickable-row:hover {{ background: #f1f5f9; }}
    .badge {{
      display: inline-block;
      padding: 2px 8px;
      border-radius: 999px;
      font-size: 0.74rem;
      font-weight: 700;
    }}
    .badge-priority {{ background: #fee2e2; color: #991b1b; }}
    .exp-grid {{
      display: grid;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 14px;
      margin-top: 10px;
    }}
    .exp-item {{
      background: var(--surface-alt);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 12px 14px;
    }}
    .exp-item .lbl {{
      font-size: 0.75rem;
      font-weight: 700;
      text-transform: uppercase;
      color: var(--primary);
      margin-bottom: 4px;
    }}
    .exp-item .txt {{ font-size: 0.85rem; color: var(--text); }}
    .toolbar {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      flex-wrap: wrap;
      gap: 10px;
      margin-bottom: 12px;
    }}
    select {{
      padding: 6px 10px;
      border-radius: 6px;
      border: 1px solid #cbd5e1;
      font-size: 0.88rem;
      background: #ffffff;
    }}
    footer {{
      max-width: 1320px;
      margin: 0 auto 28px;
      padding: 0 24px;
      font-size: 0.8rem;
      color: var(--muted);
    }}
    @media (max-width: 960px) {{
      .kpi-grid, .grid-2, .exp-grid {{ grid-template-columns: 1fr; }}
    }}
  </style>
</head>
<body>
  <header>
    <div class="header-top">
      <div>
        <h1>Telecom Customer Retention &amp; Monthly Charge Exposure</h1>
        <p class="subtitle">IBM Telco Customer Churn Snapshot (n = 7,043) &bull; Interactive Offline Analytics Dashboard</p>
      </div>
      <div class="scope-pill">Static Snapshot &bull; Associations Only &bull; Illustrative ₹ (₹{rate}/dollar)</div>
    </div>
    <nav class="tabs" role="tablist">
      <button class="tab-btn active" id="tab-page1" onclick="showPage('page1', this)" role="tab">Page 1: Executive Overview</button>
      <button class="tab-btn" id="tab-page2" onclick="showPage('page2', this)" role="tab">Page 2: Customer Behaviour</button>
      <button class="tab-btn" id="tab-page3" onclick="showPage('page3', this)" role="tab">Page 3: Exposure &amp; Action</button>
    </nav>
  </header>

  <main>
    <!-- PAGE 1: EXECUTIVE OVERVIEW -->
    <section id="page1" class="page active">
      <div class="kpi-grid" id="kpi-cards"></div>
      <div class="grid-2">
        <div class="card">
          <h2>Churn Rate by Contract Type</h2>
          <p class="card-note">Snapshot churn proportion with customer counts and 95% Wilson intervals (&chi;&sup2; = 1184.60, p &lt; 0.0001, Cram&eacute;r's V = 0.4101).</p>
          <div class="stat-plain">Plain English: A tiny p-value means this gap is unlikely to be chance; Cram&eacute;r's V (0 to 1) shows a strong link.</div>
          <div id="chart-p1-contract" class="chart-box"></div>
        </div>
        <div class="card">
          <h2>Snapshot Churn Proportion vs. Churned Monthly-Charge Share</h2>
          <p class="card-note">Churned accounts are 26.54% of customers but 30.50% of monthly charges ({payload["baseline"]["mean_churned_exact"]} vs. {payload["baseline"]["mean_retained_exact"]} avg).</p>
          <div class="stat-plain">Plain English: Customers who left tended to carry higher monthly bills than customers who stayed.</div>
          <div id="chart-p1-share" class="chart-box"></div>
        </div>
      </div>
      <div class="card">
        <h2>Executive Takeaway</h2>
        <div class="takeaway" id="p1-takeaway"></div>
      </div>
    </section>

    <!-- PAGE 2: CUSTOMER BEHAVIOUR -->
    <section id="page2" class="page">
      <div class="grid-2">
        <div class="card">
          <h2>Churn Rate by Tenure Group</h2>
          <p class="card-note">First-year customers (0&ndash;12 months) show 47.44% churn vs. 14.04% at 25+ months (&chi;&sup2; = 799.61, p &lt; 0.0001, Cram&eacute;r's V = 0.3369).</p>
          <div class="stat-plain">Plain English: Unlikely to be just chance (p &lt; 0.0001); strong link with how long a customer has stayed (V = 0.34).</div>
          <div id="chart-p2-tenure" class="chart-box"></div>
        </div>
        <div class="card">
          <h2>Contract &times; Tenure Matrix (Churn Rate &amp; Counts)</h2>
          <p class="card-note">Month-to-month contracts stay high-churn in every tenure band; 0&ndash;12m Month-to-month reaches 51.35% (n = 1,994).</p>
          <div class="stat-plain">Plain English: Checking both together confirms short contracts matter across both new and older accounts.</div>
          <div id="chart-p2-heatmap" class="chart-box"></div>
        </div>
      </div>
      <div class="grid-2">
        <div class="card">
          <h2>TechSupport &times; Contract (Internet Customers Only, n = 5,517)</h2>
          <p class="card-note">Excludes 'No internet service' (n = 1,526, 7.40% churn). Largest pp gap is in Month-to-month (19.67 pp; 39.05% lower / 1.64&times;), vs. One-year (1.13 pp; 7.71% / 1.08&times;) and Two-year (2.40 pp; 40.46% / 1.68&times;, n.s.).</p>
          <div class="stat-plain">Plain English: The percentage-point gap is clear on Month-to-month plans (p &lt; 0.0001); annual plans could just be chance.</div>
          <div id="chart-p2-techsupport" class="chart-box"></div>
        </div>
        <div class="card">
          <h2>Analyst-Defined High-Charge Group (&ge; 75th Percentile)</h2>
          <p class="card-note">Exploratory cut at {payload["baseline"]["q75_exact"]}/month (not an official plan tier): 32.75% churn vs. 24.45% (p &lt; 0.0001, Cram&eacute;r's V = 0.0812).</p>
          <div class="stat-plain">Plain English: Unlikely to be chance due to large sample size, but Cram&eacute;r's V (0.08) shows a weak link overall.</div>
          <div id="chart-p2-highcharge" class="chart-box"></div>
        </div>
      </div>
    </section>

    <!-- PAGE 3: EXPOSURE AND ACTION -->
    <section id="page3" class="page">
      <div class="highlight-banner" id="selected-segment-banner"></div>

      <div class="grid-2">
        <div class="card">
          <div class="toolbar">
            <div>
              <h2>Ranked Segment Table (Contract &times; Tenure)</h2>
              <p class="card-note" style="margin-bottom:0;">Priority rule: largest churned monthly charges among groups with &ge; 30 customers. Click any row.</p>
            </div>
            <select id="segment-select" aria-label="Select highlighted segment"></select>
          </div>
          <div style="overflow-x:auto;">
            <table id="segment-table"></table>
          </div>
        </div>
        <div class="card">
          <h2>Churned Monthly-Charge Exposure by Segment (₹)</h2>
          <p class="card-note">Top segment accounts for ₹64,88,638 (₹64.89 lakh), or 49.09% of all churned monthly charges.</p>
          <div id="chart-p3-exposure" class="chart-box-tall"></div>
        </div>
      </div>

      <div class="card">
        <h2>Proposed Controlled Retention Experiment (Future Test)</h2>
        <p class="card-note">One intervention tested against business-as-usual control among active Month-to-month (0&ndash;12m) customers; snapshot rate (51.35%) is not a 60&ndash;90 day baseline rate.</p>
        <div class="exp-grid">
          <div class="exp-item">
            <div class="lbl">Target Group</div>
            <div class="txt">Active <strong>Month-to-month</strong> customers with <strong>0&ndash;12 months</strong> tenure. <em>Note:</em> <strong>51.35%</strong> (1,024 / 1,994) is a <strong>snapshot churn proportion</strong>, not an expected 60&ndash;90 day churn rate for active customers.</div>
          </div>
          <div class="exp-item">
            <div class="lbl">One Intervention vs. Control</div>
            <div class="txt"><strong>Treatment:</strong> Proactive 30-day onboarding check-in paired with a complimentary 90-day TechSupport / priority support bundle.<br><strong>Control:</strong> Business-as-usual experience (random assignment).</div>
          </div>
          <div class="exp-item">
            <div class="lbl">Outcome &amp; Guardrails</div>
            <div class="txt"><strong>Outcome:</strong> 60- or 90-day cancellation proportion (intention-to-treat).<br><strong>Guardrails:</strong> Incremental contribution margin, bundle/support cost, complaints, and plan downgrades.</div>
          </div>
          <div class="exp-item">
            <div class="lbl">Pilot Sizing Data Needed</div>
            <div class="txt">Sample-size calculation requires: historical <strong>60-/90-day baseline churn rate</strong> for active Month-to-month (0&ndash;12m) customers, <strong>monthly eligible volume</strong>, target <strong>MDE</strong>, and power/&alpha; (e.g., 80% / 0.05).</div>
          </div>
          <div class="exp-item">
            <div class="lbl">Required Margin Inputs</div>
            <div class="txt">Finance must supply customer contribution margin (%) and expected retained duration; monthly charges alone are not profit.</div>
          </div>
          <div class="exp-item">
            <div class="lbl">Break-Even Formula</div>
            <div class="txt"><code>Max offer cost &le; (&Delta; retention prob) &times; (expected contribution margin) &minus; (other incremental costs)</code>. Cannot be computed from snapshot data alone.</div>
          </div>
        </div>
      </div>
    </section>
  </main>

  <footer>
    Notes: Original data is in US dollars, converted at an assumed rate of ₹{rate} per dollar for illustration (not real Indian telecom prices; percentages and rankings do not change with the rate). Snapshot churn proportion reflects customer status in this single-point-in-time file (n = 7,043; 11 zero-tenure rows have blank TotalCharges retained as NaN). Findings are associations, not causal proof, and monthly-charge exposure is not realised profit.
  </footer>

  <script>
    const DATA = {data_json};
    let currentSelectedSegment = DATA.contract_tenure_ranked[0].segment_label;

    const fmtInt = (v) => Number(v).toLocaleString("en-IN");

    function renderPage1() {{
      const b = DATA.baseline;
      document.getElementById("kpi-cards").innerHTML = `
        <div class="kpi-card">
          <div class="kpi-label">Total Customers</div>
          <div class="kpi-value">${{fmtInt(b.total_customers)}}</div>
          <div class="kpi-sub">${{fmtInt(b.churned_customers)}} churned &bull; ${{fmtInt(b.retained_customers)}} retained</div>
        </div>
        <div class="kpi-card danger">
          <div class="kpi-label">Snapshot Churn Proportion</div>
          <div class="kpi-value">${{b.snapshot_churn_pct.toFixed(2)}}%</div>
          <div class="kpi-sub">95% Wilson CI: ${{b.ci_low_pct.toFixed(2)}}%&ndash;${{b.ci_high_pct.toFixed(2)}}% (likely true range)</div>
        </div>
        <div class="kpi-card danger">
          <div class="kpi-label">Churned Monthly Exposure</div>
          <div class="kpi-value">${{b.churned_mc_short}}</div>
          <div class="kpi-sub">${{b.churned_mc_exact}} of ${{b.total_mc_short}} total/mo</div>
        </div>
        <div class="kpi-card amber">
          <div class="kpi-label">Churned Charge Share</div>
          <div class="kpi-value">${{b.churned_charge_share_pct.toFixed(2)}}%</div>
          <div class="kpi-sub">+${{(b.churned_charge_share_pct - b.snapshot_churn_pct).toFixed(2)}} pp above headcount share</div>
        </div>
      `;

      const mtm = DATA.contract.find(d => d.Contract === "Month-to-month");
      document.getElementById("p1-takeaway").innerHTML =
        `In this snapshot of <strong>${{fmtInt(b.total_customers)}}</strong> customers, <strong>${{fmtInt(b.churned_customers)}} (${{b.snapshot_churn_pct.toFixed(2)}}%)</strong> are marked churned, representing <strong>${{b.churned_mc_exact}} (${{b.churned_mc_short}})</strong> in monthly charges (<strong>${{b.churned_charge_share_pct.toFixed(2)}}%</strong> of all monthly charges). Month-to-month contracts show a <strong>${{mtm.churn_rate_pct.toFixed(2)}}%</strong> churn rate and account for <strong>${{mtm.share_of_churned_exposure_pct.toFixed(2)}}% (${{mtm.churned_inr_short}})</strong> of churned monthly charges, making short-term contract retention the clearest priority for investigation.`;

      const cData = DATA.contract;
      Plotly.newPlot("chart-p1-contract", [{{
        type: "bar",
        x: cData.map(d => d.Contract),
        y: cData.map(d => d.churn_rate_pct),
        text: cData.map(d => `${{d.churn_rate_pct.toFixed(2)}}%<br>(${{fmtInt(d.churned_customers)}}/${{fmtInt(d.customers)}})`),
        textposition: "outside",
        marker: {{ color: ["#dc2626", "#f59e0b", "#16a34a"] }},
        customdata: cData.map(d => [d.customers, d.churned_customers, d.ci_low_pct, d.ci_high_pct, d.churned_inr_exact, d.share_of_churned_exposure_pct]),
        hovertemplate:
          "<b>%{{x}}</b><br>" +
          "Churn rate: %{{y:.2f}}% (95% CI: %{{customdata[2]:.2f}}%–%{{customdata[3]:.2f}}%)<br>" +
          "Churned / Total: %{{customdata[1]:,}} / %{{customdata[0]:,}}<br>" +
          "Churned exposure: %{{customdata[4]}} (%{{customdata[5]:.2f}}% of total)<extra></extra>"
      }}], {{
        margin: {{ t: 25, r: 20, b: 45, l: 55 }},
        yaxis: {{ title: "Snapshot Churn Proportion (%)", range: [0, 54] }},
        xaxis: {{ title: "Contract Type" }},
        plot_bgcolor: "#ffffff",
        paper_bgcolor: "#ffffff"
      }}, {{ responsive: true, displayModeBar: false }});

      Plotly.newPlot("chart-p1-share", [{{
        type: "bar",
        x: ["Snapshot Churn Proportion<br>(% of Customers)", "Churned Monthly-Charge Share<br>(% of ₹ Charges)"],
        y: [b.snapshot_churn_pct, b.churned_charge_share_pct],
        text: [
          `${{b.snapshot_churn_pct.toFixed(2)}}%<br>(${{fmtInt(b.churned_customers)}} / ${{fmtInt(b.total_customers)}})`,
          `${{b.churned_charge_share_pct.toFixed(2)}}%<br>(${{b.churned_mc_short}})`
        ],
        textposition: "outside",
        width: [0.45, 0.45],
        marker: {{ color: ["#2563eb", "#dc2626"] }},
        hovertemplate: "<b>%{{x}}</b><br>%{{y:.2f}}%<extra></extra>"
      }}], {{
        margin: {{ t: 25, r: 20, b: 60, l: 55 }},
        yaxis: {{ title: "Percentage (%)", range: [0, 39] }},
        plot_bgcolor: "#ffffff",
        paper_bgcolor: "#ffffff"
      }}, {{ responsive: true, displayModeBar: false }});
    }}

    function renderPage2() {{
      const tData = DATA.tenure;
      Plotly.newPlot("chart-p2-tenure", [{{
        type: "bar",
        x: tData.map(d => d.tenure_group),
        y: tData.map(d => d.churn_rate_pct),
        text: tData.map(d => `${{d.churn_rate_pct.toFixed(2)}}%<br>(${{fmtInt(d.churned_customers)}}/${{fmtInt(d.customers)}})`),
        textposition: "outside",
        marker: {{ color: ["#dc2626", "#f59e0b", "#2563eb"] }},
        customdata: tData.map(d => [d.customers, d.churned_customers, d.ci_low_pct, d.ci_high_pct, d.churned_inr_exact]),
        hovertemplate:
          "<b>%{{x}}</b><br>" +
          "Churn rate: %{{y:.2f}}% (95% CI: %{{customdata[2]:.2f}}%–%{{customdata[3]:.2f}}%)<br>" +
          "Churned / Total: %{{customdata[1]:,}} / %{{customdata[0]:,}}<br>" +
          "Churned exposure: %{{customdata[4]}}<extra></extra>"
      }}], {{
        margin: {{ t: 25, r: 20, b: 45, l: 55 }},
        yaxis: {{ title: "Snapshot Churn Proportion (%)", range: [0, 58] }},
        xaxis: {{ title: "Tenure Group" }},
        plot_bgcolor: "#ffffff",
        paper_bgcolor: "#ffffff"
      }}, {{ responsive: true, displayModeBar: false }});

      const contracts = ["Two year", "One year", "Month-to-month"];
      const tenures = ["0-12 months", "13-24 months", "25+ months"];
      const lookup = {{}};
      DATA.contract_tenure_ranked.forEach(r => {{ lookup[r.Contract + "|" + r.tenure_group] = r; }});
      const zVals = contracts.map(c => tenures.map(t => lookup[c + "|" + t].churn_rate_pct));
      const textVals = contracts.map(c => tenures.map(t => {{
        const r = lookup[c + "|" + t];
        return `${{r.churn_rate_pct.toFixed(1)}}%<br>n=${{fmtInt(r.customers)}}`;
      }}));
      const customVals = contracts.map(c => tenures.map(t => {{
        const r = lookup[c + "|" + t];
        return [r.customers, r.churned_customers, r.churned_inr_exact, r.share_of_churned_exposure_pct];
      }}));

      Plotly.newPlot("chart-p2-heatmap", [{{
        type: "heatmap",
        x: tenures,
        y: contracts,
        z: zVals,
        text: textVals,
        texttemplate: "%{{text}}",
        textfont: {{ size: 12 }},
        colorscale: "YlOrRd",
        reversescale: true,
        zmin: 0,
        zmax: 55,
        customdata: customVals,
        hovertemplate:
          "<b>%{{y}} &times; %{{x}}</b><br>" +
          "Churn rate: %{{z:.2f}}%<br>" +
          "Churned / Total: %{{customdata[1]:,}} / %{{customdata[0]:,}}<br>" +
          "Churned exposure: %{{customdata[2]}} (%{{customdata[3]:.2f}}% of total)<extra></extra>"
      }}], {{
        margin: {{ t: 25, r: 20, b: 45, l: 115 }},
        xaxis: {{ title: "Tenure Group" }},
        plot_bgcolor: "#ffffff",
        paper_bgcolor: "#ffffff"
      }}, {{ responsive: true, displayModeBar: false }});

      const cOrder = ["Month-to-month", "One year", "Two year"];
      const tsNo = cOrder.map(c => DATA.tech_contract.find(r => r.Contract === c && r.TechSupport === "No"));
      const tsYes = cOrder.map(c => DATA.tech_contract.find(r => r.Contract === c && r.TechSupport === "Yes"));

      Plotly.newPlot("chart-p2-techsupport", [
        {{
          type: "bar",
          name: "TechSupport: No",
          x: cOrder,
          y: tsNo.map(d => d.churn_rate_pct),
          text: tsNo.map(d => `${{d.churn_rate_pct.toFixed(1)}}%<br>(n=${{fmtInt(d.customers)}})`),
          textposition: "outside",
          marker: {{ color: "#dc2626" }},
          customdata: tsNo.map(d => [d.customers, d.churned_customers, d.churned_inr_exact]),
          hovertemplate: "<b>%{{x}} | No TechSupport</b><br>Churn: %{{y:.2f}}% (%{{customdata[1]:,}}/%{{customdata[0]:,}})<br>Exposure: %{{customdata[2]}}<extra></extra>"
        }},
        {{
          type: "bar",
          name: "TechSupport: Yes",
          x: cOrder,
          y: tsYes.map(d => d.churn_rate_pct),
          text: tsYes.map(d => `${{d.churn_rate_pct.toFixed(1)}}%<br>(n=${{fmtInt(d.customers)}})`),
          textposition: "outside",
          marker: {{ color: "#0ea5e9" }},
          customdata: tsYes.map(d => [d.customers, d.churned_customers, d.churned_inr_exact]),
          hovertemplate: "<b>%{{x}} | TechSupport Yes</b><br>Churn: %{{y:.2f}}% (%{{customdata[1]:,}}/%{{customdata[0]:,}})<br>Exposure: %{{customdata[2]}}<extra></extra>"
        }}
      ], {{
        barmode: "group",
        margin: {{ t: 25, r: 20, b: 45, l: 55 }},
        yaxis: {{ title: "Snapshot Churn Proportion (%)", range: [0, 62] }},
        legend: {{ orientation: "h", y: 1.12, x: 0 }},
        plot_bgcolor: "#ffffff",
        paper_bgcolor: "#ffffff"
      }}, {{ responsive: true, displayModeBar: false }});

      const hc = DATA.high_charge;
      Plotly.newPlot("chart-p2-highcharge", [{{
        type: "bar",
        x: hc.map(d => d.HighChargeGroup),
        y: hc.map(d => d.churn_rate_pct),
        text: hc.map(d => `${{d.churn_rate_pct.toFixed(2)}}%<br>(${{fmtInt(d.churned_customers)}}/${{fmtInt(d.customers)}})`),
        textposition: "outside",
        width: [0.45, 0.45],
        marker: {{ color: ["#d97706", "#64748b"] }},
        customdata: hc.map(d => [d.customers, d.churned_customers, d.churned_inr_exact, d.share_of_churned_exposure_pct]),
        hovertemplate: "<b>%{{x}}</b><br>Churn: %{{y:.2f}}% (%{{customdata[1]:,}}/%{{customdata[0]:,}})<br>Exposure: %{{customdata[2]}} (%{{customdata[3]:.2f}}% of total)<extra></extra>"
      }}], {{
        margin: {{ t: 25, r: 20, b: 45, l: 55 }},
        yaxis: {{ title: "Snapshot Churn Proportion (%)", range: [0, 42] }},
        plot_bgcolor: "#ffffff",
        paper_bgcolor: "#ffffff"
      }}, {{ responsive: true, displayModeBar: false }});
    }}

    function renderPage3() {{
      const ranked = DATA.contract_tenure_ranked;
      const sel = document.getElementById("segment-select");
      if (sel.options.length === 0) {{
        ranked.forEach(r => {{
          const opt = document.createElement("option");
          opt.value = r.segment_label;
          opt.textContent = `#${{r.exposure_rank}} ${{r.segment_label}}`;
          sel.appendChild(opt);
        }});
        sel.addEventListener("change", (e) => {{
          currentSelectedSegment = e.target.value;
          updatePage3Selection();
        }});
      }}
      sel.value = currentSelectedSegment;
      updatePage3Selection();
    }}

    function updatePage3Selection() {{
      const ranked = DATA.contract_tenure_ranked;
      const chosen = ranked.find(r => r.segment_label === currentSelectedSegment) || ranked[0];
      const isTop = chosen.exposure_rank === 1;

      document.getElementById("selected-segment-banner").innerHTML = `
        <div>
          <h3>${{isTop ? "Recommended #1 Priority Segment" : "Selected Segment Inspection"}}: ${{chosen.Contract}} &times; ${{chosen.tenure_group}}</h3>
          <div style="font-size:0.88rem;color:#334155;">
            ${{isTop
              ? "Largest churned monthly charges among groups with at least 30 customers — combining scale, churn rate, and nearly half of all churned exposure."
              : "Rank #" + chosen.exposure_rank + " by churned monthly charges. Select #1 (Month-to-month | 0-12 months) for the primary recommendation."}}
          </div>
        </div>
        <div class="highlight-stats">
          <div class="highlight-stat"><div class="v">${{fmtInt(chosen.customers)}}</div><div class="k">Customers</div></div>
          <div class="highlight-stat"><div class="v">${{chosen.churn_rate_pct.toFixed(2)}}%</div><div class="k">Churn (${{fmtInt(chosen.churned_customers)}})</div></div>
          <div class="highlight-stat"><div class="v">${{chosen.churned_inr_short}}</div><div class="k">${{chosen.churned_inr_exact}}</div></div>
          <div class="highlight-stat"><div class="v">${{chosen.share_of_churned_exposure_pct.toFixed(2)}}%</div><div class="k">Share of Total</div></div>
        </div>
      `;

      let html = `<thead><tr>
        <th>Rank</th><th>Contract</th><th>Tenure</th><th class="num">Size</th>
        <th class="num">Churned</th><th class="num">Rate</th><th class="num">Monthly ₹</th><th class="num">Share</th>
      </tr></thead><tbody>`;
      ranked.forEach(r => {{
        const active = r.segment_label === currentSelectedSegment ? "selected-row" : "";
        const badge = r.exposure_rank === 1 ? '<span class="badge badge-priority">#1</span>' : `#${{r.exposure_rank}}`;
        html += `<tr class="clickable-row ${{active}}" onclick="selectSegment('${{r.segment_label}}')">
          <td>${{badge}}</td>
          <td>${{r.Contract}}</td>
          <td>${{r.tenure_group}}</td>
          <td class="num">${{fmtInt(r.customers)}}</td>
          <td class="num">${{fmtInt(r.churned_customers)}}</td>
          <td class="num">${{r.churn_rate_pct.toFixed(2)}}%</td>
          <td class="num">${{r.churned_inr_exact}}</td>
          <td class="num">${{r.share_of_churned_exposure_pct.toFixed(2)}}%</td>
        </tr>`;
      }});
      html += "</tbody>";
      document.getElementById("segment-table").innerHTML = html;

      const sortedAsc = [...ranked].reverse();
      const colors = sortedAsc.map(r => r.segment_label === currentSelectedSegment ? "#dc2626" : "#94a3b8");

      Plotly.newPlot("chart-p3-exposure", [{{
        type: "bar",
        orientation: "h",
        y: sortedAsc.map(r => `${{r.Contract}} (${{r.tenure_group.replace(" months", "m")}})`),
        x: sortedAsc.map(r => r.churned_monthly_charges_inr),
        text: sortedAsc.map(r => `${{r.churned_inr_short}} (${{r.share_of_churned_exposure_pct.toFixed(1)}}%)`),
        textposition: "outside",
        cliponaxis: false,
        marker: {{ color: colors }},
        customdata: sortedAsc.map(r => [r.customers, r.churned_customers, r.churn_rate_pct, r.share_of_churned_exposure_pct, r.churned_inr_exact]),
        hovertemplate:
          "<b>%{{y}}</b><br>" +
          "Churned exposure: %{{customdata[4]}} (%{{customdata[3]:.2f}}% of total)<br>" +
          "Churn rate: %{{customdata[2]:.2f}}% (%{{customdata[1]:,}}/%{{customdata[0]:,}})<extra></extra>"
      }}], {{
        margin: {{ t: 15, r: 140, b: 45, l: 175 }},
        xaxis: {{ title: "Churned Monthly-Charge Exposure (₹)", range: [0, 9200000] }},
        plot_bgcolor: "#ffffff",
        paper_bgcolor: "#ffffff"
      }}, {{ responsive: true, displayModeBar: false }});
    }}

    window.selectSegment = function(label) {{
      currentSelectedSegment = label;
      document.getElementById("segment-select").value = label;
      updatePage3Selection();
    }};

    const renderedPages = {{ page1: false, page2: false, page3: false }};
    window.showPage = function(pageId, btn) {{
      document.querySelectorAll(".page").forEach(el => el.classList.remove("active"));
      document.querySelectorAll(".tab-btn").forEach(el => el.classList.remove("active"));
      document.getElementById(pageId).classList.add("active");
      btn.classList.add("active");

      if (pageId === "page1" && !renderedPages.page1) {{ renderPage1(); renderedPages.page1 = true; }}
      if (pageId === "page2" && !renderedPages.page2) {{ renderPage2(); renderedPages.page2 = true; }}
      if (pageId === "page3" && !renderedPages.page3) {{ renderPage3(); renderedPages.page3 = true; }}

      setTimeout(() => {{
        document.querySelectorAll(`#${{pageId}} .js-plotly-plot`).forEach(p => Plotly.Plots.resize(p));
      }}, 30);
    }};

    renderPage1();
    renderedPages.page1 = true;
  </script>
</body>
</html>
"""


def main() -> None:
    payload = compute_dashboard_payload()
    html = build_html(payload)
    OUT_HTML.write_text(html, encoding="utf-8")
    size_mb = OUT_HTML.stat().st_size / (1024 * 1024)
    print(f"Wrote offline INR dashboard: {OUT_HTML} ({size_mb:.2f} MB)")


if __name__ == "__main__":
    main()
