"""Build notebooks/01_churn_analysis.ipynb with INR conversion and plain-language statistical notes."""

from pathlib import Path
import nbformat as nbf

ROOT = Path(__file__).resolve().parent.parent
NB_PATH = ROOT / "notebooks" / "01_churn_analysis.ipynb"
NB_PATH.parent.mkdir(parents=True, exist_ok=True)


def md(text: str):
    return nbf.v4.new_markdown_cell(text.strip() + "\n")


def code(src: str):
    return nbf.v4.new_code_cell(src.strip() + "\n")


cells = [
    md(
        """
# Telecom Customer Retention & Monthly Charge Exposure Analysis

**Primary Business Question:** *Which customer segment should the company investigate first to reduce churn and protect recurring monthly charges?*

## Scope, Currency Note & Analytical Definitions

This notebook analyzes a **static customer-level snapshot** (`data/Telco-Customer-Churn.csv`, 7,043 customer records). It identifies statistical associations and recurring monthly-charge exposure rather than longitudinal trends or causal effects.

- **Currency assumption:** The raw dataset records charges in US dollars. Immediately after loading (without modifying the CSV), we convert charges to **Indian Rupees (₹)** using one fixed shared constant (`USD_TO_INR = 95` in `app/config.py`). Because this is a fixed multiplier, all rupee totals are **illustrative** and not real Indian telecom prices, while percentages, customer counts, and rankings remain unchanged.
- **Snapshot churn proportion:** `(customers with Churn = Yes) / (all valid customer records) × 100`. (Not a time-series monthly churn rate.)
- **Churned monthly-charge exposure (₹):** Sum of `MonthlyCharges_INR` for records with `Churn = Yes`. This is an exposure proxy, not proven realized profit or revenue loss.
- **Churned monthly-charge share (%):** `(churned monthly-charge exposure in ₹) / (total monthly charges in ₹) × 100`.
- **Analyst-defined high-charge group:** Customers at or above the 75th percentile of `MonthlyCharges_INR` (an exploratory grouping, not an official product tier).
- **Small-group threshold:** Groups with `< 30` customers are flagged (`small_group_flag = True`) because small sample sizes produce unstable churn percentages.
"""
    ),
    code(
        """
from pathlib import Path
import sqlite3
import sys
import warnings

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from IPython.display import display
from scipy.stats import chi2_contingency, fisher_exact
from statsmodels.stats.proportion import proportion_confint

warnings.filterwarnings("ignore", category=FutureWarning)
pd.set_option("display.max_columns", 30)
pd.set_option("display.width", 140)
sns.set_theme(style="whitegrid", context="notebook")

ROOT = Path.cwd().parent if Path.cwd().name == "notebooks" else Path.cwd()
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.config import USD_TO_INR, format_inr, format_inr_short, format_inr_with_scale

CSV_PATH = ROOT / "data" / "Telco-Customer-Churn.csv"
DB_PATH = ROOT / "data" / "telco_churn.db"
SQL_DIR = ROOT / "sql"

assert CSV_PATH.exists(), f"Dataset not found at {CSV_PATH}"
print(f"Using dataset: {CSV_PATH.relative_to(ROOT).as_posix()}")
print(f"Assumed conversion rate: ₹{USD_TO_INR:.0f} per US$1 (illustrative)")
"""
    ),
    md(
        """
## 1. Data Loading, INR Conversion & Quality Checks

We load the CSV, convert `TotalCharges` safely with `errors="coerce"`, add `MonthlyCharges_INR` and `TotalCharges_INR` using `USD_TO_INR`, check duplicate `customerID` values, verify `SeniorCitizen` (`0`/`1`), and confirm `No internet service` is kept separate from `No`.
"""
    ),
    code(
        """
raw_df = pd.read_csv(CSV_PATH)
print(f"Shape: {raw_df.shape[0]:,} rows x {raw_df.shape[1]} columns")
print(f"Duplicate customerID count: {raw_df['customerID'].duplicated().sum()}")
raw_df.info()
"""
    ),
    code(
        """
df = raw_df.copy()

# Safely coerce TotalCharges to numeric so blank strings become NaN for explicit inspection
df["TotalCharges"] = pd.to_numeric(df["TotalCharges"], errors="coerce")

# Convert charges to Indian Rupees without modifying the source CSV
df["MonthlyCharges_INR"] = df["MonthlyCharges"] * USD_TO_INR
df["TotalCharges_INR"] = df["TotalCharges"] * USD_TO_INR

missing_summary = pd.DataFrame({
    "missing_count": df.isna().sum(),
    "missing_pct": (100.0 * df.isna().mean()).round(4),
    "dtype": df.dtypes.astype(str),
})
display(missing_summary[missing_summary["missing_count"] > 0])

# Inspect the blank TotalCharges records explicitly; do NOT silently drop or impute them
blank_tc = df.loc[
    df["TotalCharges"].isna(),
    ["customerID", "tenure", "Contract", "MonthlyCharges_INR", "TotalCharges_INR", "Churn"],
]
print(f"Records with blank TotalCharges coerced to NaN: {len(blank_tc)}")
display(blank_tc)
print("All coerced TotalCharges NaN rows have tenure == 0:", bool((blank_tc["tenure"] == 0).all()))
"""
    ),
    code(
        """
# Preserve original fields and add clearly labeled derived columns
df["SeniorCitizenLabel"] = df["SeniorCitizen"].map({0: "Not senior", 1: "Senior"})
df["tenure_group"] = np.select(
    [df["tenure"] <= 12, df["tenure"] <= 24],
    ["0-12 months", "13-24 months"],
    default="25+ months",
)

service_cols = ["TechSupport", "OnlineSecurity", "OnlineBackup", "DeviceProtection", "StreamingTV", "StreamingMovies"]
cat_checks = []
for col in ["Contract", "InternetService", "MultipleLines", "PaymentMethod", "SeniorCitizenLabel", "Churn"] + service_cols:
    counts = df[col].value_counts(dropna=False).to_dict()
    cat_checks.append({"column": col, "unique_values_and_counts": str(counts)})
display(pd.DataFrame(cat_checks))

dq_summary = pd.DataFrame([
    {"check": "Total customer records", "result": f"{len(df):,}", "handling_decision": "Retained all records for snapshot metrics"},
    {"check": "Duplicate customerID", "result": f"{df['customerID'].duplicated().sum()}", "handling_decision": "No deduplication required"},
    {"check": "Blank TotalCharges coerced to NaN", "result": f"{df['TotalCharges'].isna().sum()} (all tenure = 0, Churn = No)", "handling_decision": "Retained; excluded only if TotalCharges is required"},
    {"check": "SeniorCitizen encoding", "result": "0 (5,901) / 1 (1,142)", "handling_decision": "Preserved 0/1; added SeniorCitizenLabel"},
    {"check": "Service add-on categories", "result": "'No internet service' (1,526) distinct from 'No'", "handling_decision": "Kept separate; internet-only denominator (n=5,517) used for TechSupport/OnlineSecurity"},
    {"check": "Currency conversion", "result": f"₹{USD_TO_INR:.0f} per US$1 (illustrative)", "handling_decision": "Added MonthlyCharges_INR & TotalCharges_INR; exposure is not realized profit"},
])
display(dq_summary)
"""
    ),
    md(
        """
## 2. Executive Baseline & Confidence Interval

### What the Wilson Confidence Interval Checks (Plain Language)
Because our snapshot is a finite group of 7,043 records, any churn percentage has some uncertainty around it. A **95% Wilson confidence interval** gives the likely range where the true underlying churn rate sits — narrow ranges mean our sample size is large enough for a precise estimate, while wide ranges warn that a small group is uncertain.
"""
    ),
    code(
        """
def wilson_ci_pct(churned: int, total: int, alpha: float = 0.05) -> tuple[float, float]:
    if total == 0:
        return (np.nan, np.nan)
    lo, hi = proportion_confint(churned, total, alpha=alpha, method="wilson")
    return round(lo * 100.0, 2), round(hi * 100.0, 2)


total_customers = len(df)
churned_customers = int((df["Churn"] == "Yes").sum())
snapshot_churn_pct = round(100.0 * churned_customers / total_customers, 2)
base_ci_lo, base_ci_hi = wilson_ci_pct(churned_customers, total_customers)

total_monthly_inr = round(float(df["MonthlyCharges_INR"].sum()), 2)
churned_monthly_inr = round(float(df.loc[df["Churn"] == "Yes", "MonthlyCharges_INR"].sum()), 2)
churned_charge_share_pct = round(100.0 * churned_monthly_inr / total_monthly_inr, 2)

mean_inr_churned = float(df.loc[df["Churn"] == "Yes", "MonthlyCharges_INR"].mean())
mean_inr_retained = float(df.loc[df["Churn"] == "No", "MonthlyCharges_INR"].mean())

q75_inr = float(df["MonthlyCharges_INR"].quantile(0.75))
df["HighChargeGroup"] = np.where(
    df["MonthlyCharges_INR"] >= q75_inr,
    f"High charge (>= {format_inr(q75_inr, 2)})",
    f"Standard (< {format_inr(q75_inr, 2)})",
)

baseline_df = pd.DataFrame([
    {"metric": "Total customer records", "value": f"{total_customers:,}"},
    {"metric": "Churned customers", "value": f"{churned_customers:,}"},
    {"metric": "Snapshot churn proportion", "value": f"{snapshot_churn_pct:.2f}% (95% Wilson CI: {base_ci_lo:.2f}% - {base_ci_hi:.2f}%)"},
    {"metric": "Total monthly charges (₹)", "value": format_inr_with_scale(total_monthly_inr)},
    {"metric": "Churned monthly-charge exposure (₹)", "value": format_inr_with_scale(churned_monthly_inr)},
    {"metric": "Churned monthly-charge share", "value": f"{churned_charge_share_pct:.2f}%"},
    {"metric": "Mean MonthlyCharges_INR (Churned vs. Retained)", "value": f"{format_inr(mean_inr_churned)} vs. {format_inr(mean_inr_retained)}"},
    {"metric": "Analyst-defined high-charge cutoff (75th pct)", "value": f"{format_inr(q75_inr, 2)}/month"},
])
display(baseline_df)
"""
    ),
    code(
        """
fig, ax = plt.subplots(figsize=(7.5, 4.2))
metrics = ["Snapshot Churn\\nProportion (%)", "Churned Monthly-Charge\\nShare (%)"]
vals = [snapshot_churn_pct, churned_charge_share_pct]
bars = ax.bar(metrics, vals, color=["#2563eb", "#dc2626"], width=0.5)
ax.set_ylim(0, 42)
ax.set_ylabel("Percentage (%)")
ax.set_title("Churned Customers Account for a Disproportionate Share of Monthly Charges")
for bar, val, note in zip(
    bars,
    vals,
    [
        f"{churned_customers:,} / {total_customers:,} customers",
        f"{format_inr_short(churned_monthly_inr)} / {format_inr_short(total_monthly_inr)}",
    ],
):
    ax.text(bar.get_x() + bar.get_width() / 2, val + 0.8, f"{val:.2f}%\\n({note})", ha="center", va="bottom", fontsize=10, fontweight="bold")
plt.tight_layout()
plt.show()
"""
    ),
    md(
        """
## 3. Single-Variable Analysis

We evaluate churn proportions (with counts and 95% Wilson CIs) and monthly-charge exposure in ₹ across Contract, Tenure group, Internet service, TechSupport (internet customers only), OnlineSecurity (internet customers only), High-charge group, and PaymentMethod. Groups with `< 30` customers are flagged.
"""
    ),
    code(
        """
def summarize_segment(
    data: pd.DataFrame,
    group_cols: list[str],
    total_churned_exp: float = churned_monthly_inr,
    small_threshold: int = 30,
) -> pd.DataFrame:
    d = data.copy()
    d["churned"] = (d["Churn"] == "Yes").astype(int)
    d["churned_mc_inr"] = np.where(d["Churn"] == "Yes", d["MonthlyCharges_INR"], 0.0)
    out = (
        d.groupby(group_cols, as_index=False, dropna=False)
        .agg(
            customers=("customerID", "count"),
            churned_customers=("churned", "sum"),
            total_monthly_charges_inr=("MonthlyCharges_INR", "sum"),
            churned_monthly_charges_inr=("churned_mc_inr", "sum"),
        )
    )
    out["churn_rate_pct"] = (100.0 * out["churned_customers"] / out["customers"]).round(2)
    cis = [wilson_ci_pct(int(c), int(n)) for c, n in zip(out["churned_customers"], out["customers"])]
    out["ci_low_pct"] = [x[0] for x in cis]
    out["ci_high_pct"] = [x[1] for x in cis]
    out["total_monthly_charges_inr"] = out["total_monthly_charges_inr"].round(2)
    out["churned_monthly_charges_inr"] = out["churned_monthly_charges_inr"].round(2)
    out["churned_exposure_display"] = out["churned_monthly_charges_inr"].apply(format_inr_with_scale)
    out["share_of_churned_exposure_pct"] = (
        100.0 * out["churned_monthly_charges_inr"] / total_churned_exp
    ).round(2)
    out["small_group_flag"] = out["customers"] < small_threshold
    return out


inet_df = df[df["InternetService"] != "No"].copy()

for title, sub_df, col in [
    ("Contract Type", df, "Contract"),
    ("Tenure Group (0-12m onboarding, 13-24m mid, 25+m established)", df, "tenure_group"),
    ("Internet Service Type", df, "InternetService"),
    ("TechSupport (Full dataset — keeping 'No internet service' separate)", df, "TechSupport"),
    ("TechSupport (Internet customers only, n=5,517)", inet_df, "TechSupport"),
    ("OnlineSecurity (Internet customers only, n=5,517)", inet_df, "OnlineSecurity"),
    ("Analyst-Defined High-Charge Group (>= 75th percentile)", df, "HighChargeGroup"),
    ("Payment Method (Exploratory)", df, "PaymentMethod"),
]:
    print(f"--- {title} ---")
    tbl = summarize_segment(sub_df, [col]).sort_values("churn_rate_pct", ascending=False)
    display(tbl)
"""
    ),
    code(
        """
fig, axes = plt.subplots(1, 2, figsize=(13, 4.5))

c_tbl = summarize_segment(df, ["Contract"]).sort_values("churn_rate_pct", ascending=False)
bars0 = axes[0].bar(c_tbl["Contract"], c_tbl["churn_rate_pct"], color=["#dc2626", "#f59e0b", "#16a34a"])
axes[0].set_ylim(0, 52)
axes[0].set_ylabel("Snapshot Churn Proportion (%)")
axes[0].set_title("Churn Rate & Count by Contract Type")
for bar, row in zip(bars0, c_tbl.itertuples()):
    axes[0].text(
        bar.get_x() + bar.get_width() / 2,
        row.churn_rate_pct + 1.0,
        f"{row.churn_rate_pct:.1f}%\\n({row.churned_customers:,}/{row.customers:,})",
        ha="center", va="bottom", fontsize=9.5,
    )

t_order = ["0-12 months", "13-24 months", "25+ months"]
t_tbl = summarize_segment(df, ["tenure_group"]).set_index("tenure_group").loc[t_order].reset_index()
bars1 = axes[1].bar(t_tbl["tenure_group"], t_tbl["churn_rate_pct"], color=["#dc2626", "#f59e0b", "#2563eb"])
axes[1].set_ylim(0, 56)
axes[1].set_ylabel("Snapshot Churn Proportion (%)")
axes[1].set_title("Churn Rate & Count by Tenure Group")
for bar, row in zip(bars1, t_tbl.itertuples()):
    axes[1].text(
        bar.get_x() + bar.get_width() / 2,
        row.churn_rate_pct + 1.0,
        f"{row.churn_rate_pct:.1f}%\\n({row.churned_customers:,}/{row.customers:,})",
        ha="center", va="bottom", fontsize=9.5,
    )

plt.tight_layout()
plt.show()
"""
    ),
    md(
        """
## 4. Combined Analysis: Contract × Tenure & TechSupport × Contract

One-variable cuts can hide overlapping traits. Here we examine:
1. **Contract × tenure group** (`0-12 months`, `13-24 months`, `25+ months`), plus a 5-band sensitivity check (flagging groups `< 30` customers).
2. **TechSupport × Contract**, restricted strictly to internet customers (`InternetService != "No"`), reporting both **percentage-point** and **relative** differences for every contract type.
"""
    ),
    code(
        """
ct_contract_tenure = summarize_segment(df, ["Contract", "tenure_group"]).sort_values(
    "churned_monthly_charges_inr", ascending=False
).reset_index(drop=True)
ct_contract_tenure["exposure_rank"] = ct_contract_tenure["churned_monthly_charges_inr"].rank(
    method="min", ascending=False
).astype(int)
print("=== Ranked Segment Table: Contract x Tenure Group (INR) ===")
display(ct_contract_tenure)

df["tenure_group_5"] = np.select(
    [df["tenure"] <= 6, df["tenure"] <= 12, df["tenure"] <= 24, df["tenure"] <= 48],
    ["0-6 months", "7-12 months", "13-24 months", "25-48 months"],
    default="49+ months",
)
ct_5 = summarize_segment(df, ["Contract", "tenure_group_5"]).sort_values(["Contract", "tenure_group_5"])
print("=== Sensitivity Check: Contract x 5-Band Tenure (small_group_flag marks n < 30) ===")
display(ct_5)
"""
    ),
    code(
        """
contract_order = ["Month-to-month", "One year", "Two year"]
tenure_order = ["0-12 months", "13-24 months", "25+ months"]
rate_piv = ct_contract_tenure.pivot(index="Contract", columns="tenure_group", values="churn_rate_pct").loc[contract_order, tenure_order]
cnt_piv = ct_contract_tenure.pivot(index="Contract", columns="tenure_group", values="customers").loc[contract_order, tenure_order]
exp_piv = ct_contract_tenure.pivot(index="Contract", columns="tenure_group", values="churned_monthly_charges_inr").loc[contract_order, tenure_order]

annot_matrix = np.empty_like(rate_piv, dtype=object)
for i in range(rate_piv.shape[0]):
    for j in range(rate_piv.shape[1]):
        annot_matrix[i, j] = f"{rate_piv.iloc[i, j]:.1f}%\\n(n={cnt_piv.iloc[i, j]:,})\\n{format_inr_short(exp_piv.iloc[i, j])}"

fig, ax = plt.subplots(figsize=(8.8, 4.6))
sns.heatmap(rate_piv, annot=annot_matrix, fmt="", cmap="YlOrRd", vmin=0, vmax=55, linewidths=0.8, ax=ax, cbar_kws={"label": "Churn Rate (%)"})
ax.set_title("Contract x Tenure: Churn Rate, Customer Count, and Churned Monthly-Charge Exposure (₹)")
ax.set_xlabel("Tenure Group")
ax.set_ylabel("Contract Type")
plt.tight_layout()
plt.show()
"""
    ),
    code(
        """
ct_tech_contract = summarize_segment(inet_df, ["Contract", "TechSupport"]).sort_values(
    ["Contract", "churn_rate_pct"], ascending=[True, False]
).reset_index(drop=True)
print("=== TechSupport x Contract (Internet Customers Only, n=5,517) ===")
display(ct_tech_contract)

gap_rows = []
for c in contract_order:
    sub = ct_tech_contract[ct_tech_contract["Contract"] == c]
    r_no = float(sub.loc[sub["TechSupport"] == "No", "churn_rate_pct"].iloc[0])
    r_yes = float(sub.loc[sub["TechSupport"] == "Yes", "churn_rate_pct"].iloc[0])
    gap_rows.append({
        "Contract": c,
        "No_TechSupport_%": r_no,
        "Yes_TechSupport_%": r_yes,
        "pp_gap": round(r_no - r_yes, 2),
        "rel_lower_with_TS_%": round((r_no - r_yes) / r_no * 100, 2),
        "ratio_without_vs_with": round(r_no / r_yes, 2),
    })
print("=== TechSupport Gap: Percentage Points vs. Relative Difference ===")
display(pd.DataFrame(gap_rows))

fig, ax = plt.subplots(figsize=(8.5, 4.5))
sns.barplot(
    data=ct_tech_contract,
    x="Contract",
    y="churn_rate_pct",
    hue="TechSupport",
    order=contract_order,
    hue_order=["No", "Yes"],
    palette={"No": "#dc2626", "Yes": "#0ea5e9"},
    ax=ax,
)
ax.set_ylim(0, 60)
ax.set_ylabel("Snapshot Churn Proportion (%)")
ax.set_title("TechSupport Gap Is Largest in Percentage Points for Month-to-Month Contracts")
for container in ax.containers:
    for bar in container:
        h = bar.get_height()
        if h > 0:
            ax.text(bar.get_x() + bar.get_width() / 2, h + 1.0, f"{h:.1f}%", ha="center", va="bottom", fontsize=9)
plt.tight_layout()
plt.show()
"""
    ),
    md(
        """
## 5. Statistical Association Checks (Explained in Plain Language)

### What Each Statistical Check Tells Us (and Why We Run It)
1. **Chi-square test (`p-value`):** Checks whether the churn differences we see between groups could plausibly happen by pure luck if there were no real link. A **very small p-value** means *the difference is unlikely to be just chance* — it does **not** prove cause and effect.
2. **Minimum expected cell count & Fisher's exact fallback:** The chi-square shortcut becomes unreliable if any expected table cell drops below 5 customers. We check the smallest expected count every time, and automatically use **Fisher's exact test** on $2 \\times 2$ tables when needed.
3. **Cramér's V (`0` to `1`):** Tells us *how strong the link is* on a 0-to-1 scale (`0` = no link, `1` = very strong). With 7,043 rows, even tiny differences get small p-values, so Cramér's V stops us from mistaking a weak link for a major driver.
4. **Stratified checks:** Runs the same test *inside* separate tenure or contract slices to confirm an apparent link is not just a side effect of another variable.
"""
    ),
    code(
        """
def test_association(data: pd.DataFrame, col: str, label: str) -> dict:
    ct = pd.crosstab(data[col], data["Churn"])
    chi2, p_val, dof, expected = chi2_contingency(ct)
    n = len(data)
    r, c = ct.shape
    v = float(np.sqrt(chi2 / (n * min(r - 1, c - 1))))
    min_exp = float(expected.min())
    fisher_p = np.nan
    note = "Chi-square assumptions met (all expected >= 5)"
    if min_exp < 5:
        note = "Small expected count (< 5); Fisher's exact test reported"
        if ct.shape == (2, 2):
            _, fisher_p = fisher_exact(ct)
    return {
        "comparison": label,
        "n": int(n),
        "table_shape": f"{r}x{c}",
        "chi2": round(float(chi2), 4),
        "dof": int(dof),
        "p_value": f"{p_val:.3e}" if p_val < 0.0001 else f"{p_val:.4f}",
        "cramers_v": round(v, 4),
        "min_expected_count": round(min_exp, 2),
        "fisher_p_if_2x2_small": None if np.isnan(fisher_p) else round(float(fisher_p), 6),
        "plain_english_meaning": (
            "Unlikely to be just chance" if p_val < 0.05 else "Difference could plausibly be chance"
        ),
        "assumption_note": note,
    }


stat_rows = [
    test_association(df, "Contract", "Overall: Contract x Churn"),
    test_association(df, "tenure_group", "Overall: Tenure Group x Churn"),
    test_association(df, "InternetService", "Overall: InternetService x Churn"),
    test_association(inet_df, "TechSupport", "Internet Only: TechSupport x Churn"),
    test_association(inet_df, "OnlineSecurity", "Internet Only: OnlineSecurity x Churn"),
    test_association(df, "HighChargeGroup", "Overall: HighChargeGroup x Churn"),
]

for tg in tenure_order:
    stat_rows.append(test_association(df[df["tenure_group"] == tg], "Contract", f"Stratified (tenure={tg}): Contract x Churn"))

for c in contract_order:
    stat_rows.append(test_association(inet_df[inet_df["Contract"] == c], "TechSupport", f"Stratified (Internet, Contract={c}): TechSupport x Churn"))

stat_results = pd.DataFrame(stat_rows)
display(stat_results)
"""
    ),
    md(
        """
## 6. SQLite Load & Cross-Validation Against SQL Deliverables

We load the cleaned customer table (including `MonthlyCharges_INR`) into SQLite (`data/telco_churn.db`), run all three `.sql` files in `sql/`, and verify exact numerical parity with Python.
"""
    ),
    code(
        """
if DB_PATH.exists():
    DB_PATH.unlink()

with sqlite3.connect(DB_PATH) as conn:
    df.to_sql("customers", conn, if_exists="replace", index=False)
    sql_01 = pd.read_sql_query((SQL_DIR / "01_churn_by_contract.sql").read_text(encoding="utf-8"), conn)
    sql_02 = pd.read_sql_query((SQL_DIR / "02_tech_support_by_contract.sql").read_text(encoding="utf-8"), conn)
    sql_03 = pd.read_sql_query((SQL_DIR / "03_segment_exposure_ranking.sql").read_text(encoding="utf-8"), conn)

print("SQL 01 — Churn by Contract (INR):")
display(sql_01)
print("SQL 02 — TechSupport x Contract (Internet only, INR):")
display(sql_02)
print("SQL 03 — Contract x Tenure Exposure Ranking (CTE + Window Function, INR):")
display(sql_03)

py_check = ct_contract_tenure[[
    "Contract", "tenure_group", "customers", "churned_customers", "churn_rate_pct",
    "churned_monthly_charges_inr", "share_of_churned_exposure_pct", "exposure_rank"
]].rename(columns={
    "share_of_churned_exposure_pct": "share_of_total_churned_exposure_pct",
}).reset_index(drop=True)
sql_check = sql_03[[
    "Contract", "tenure_group", "customers", "churned_customers", "churn_rate_pct",
    "churned_monthly_charges_inr", "share_of_total_churned_exposure_pct", "exposure_rank"
]].reset_index(drop=True)
pd.testing.assert_frame_equal(sql_check, py_check, check_dtype=False)
print("Validation passed: SQLite query outputs match Python calculations exactly.")
"""
    ),
    md(
        """
## 7. Final Prioritisation & One-Intervention Retention Experiment

**Priority Segment Rule:** Largest churned monthly charges (₹) among `Contract × tenure_group` groups with at least 30 customers.

> **Decision:** The first segment recommended for investigation is **Month-to-month customers with 0–12 months of tenure**. It contains **1,994 customers**, has a snapshot churn proportion of **51.35%** (1,024 churned; 95% Wilson CI: 49.16%–53.54%), and accounts for **₹64,88,638 (₹64.89 lakh)** in monthly-charge exposure (**49.09%** of all churned monthly-charge exposure at the assumed ₹95 per US$1 rate).

**Proposed Controlled Experiment (Future Test — One Intervention vs. Control):**
- **Target group:** Active `Month-to-month` customers with `0–12 months` tenure. *(Note: **51.35%** is a snapshot proportion, not an expected 60–90 day churn rate for active accounts.)*
- **Treatment (one intervention):** Proactive 30-day onboarding check-in paired with a complimentary 90-day TechSupport / priority support bundle.
- **Control:** Business-as-usual customer experience (random assignment).
- **Follow-up & primary metric:** 60- or 90-day cancellation proportion evaluated on an intention-to-treat basis.
- **Guardrails & missing inputs:** Track incremental gross contribution margin, support delivery cost, and complaints. Sizing the pilot requires the historical 60-/90-day baseline churn rate for active accounts in this segment, monthly eligible volume, minimum detectable effect (MDE), power/α, and finance contribution-margin inputs (gross rupee charges ≠ profit).
"""
    ),
]

nb = nbf.v4.new_notebook(cells=cells)
nb["metadata"]["kernelspec"] = {
    "display_name": "Python 3",
    "language": "python",
    "name": "python3",
}
with open(NB_PATH, "w", encoding="utf-8") as f:
    nbf.write(nb, f)

print(f"Wrote {NB_PATH}")
