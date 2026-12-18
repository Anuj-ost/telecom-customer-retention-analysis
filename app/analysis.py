"""Reusable, UI-independent data validation, INR conversion, metrics, statistics, and reporting logic."""

from __future__ import annotations

from dataclasses import dataclass, field
from io import BytesIO, StringIO
from typing import Any

import numpy as np
import pandas as pd
from scipy.stats import chi2_contingency, fisher_exact
from statsmodels.stats.proportion import proportion_confint

from app.config import USD_TO_INR, format_inr, format_inr_short, format_inr_with_scale

REQUIRED_COLUMNS: list[str] = [
    "customerID",
    "tenure",
    "InternetService",
    "TechSupport",
    "Contract",
    "MonthlyCharges",
    "TotalCharges",
    "Churn",
]

TENURE_ORDER: list[str] = ["0-12 months", "13-24 months", "25+ months"]
CONTRACT_ORDER: list[str] = ["Month-to-month", "One year", "Two year"]
MIN_PRIORITY_SEGMENT_SIZE: int = 30
SMALL_GROUP_THRESHOLD: int = 30
MAX_UPLOAD_BYTES: int = 25 * 1024 * 1024


@dataclass
class ValidationReport:
    """Result of validating and preparing an uploaded or sample telecom CSV."""

    is_valid: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    quality_rows: list[dict[str, str]] = field(default_factory=list)
    df: pd.DataFrame | None = None


def build_blank_template_csv() -> str:
    """Return a header-only CSV template containing all required columns."""
    return ",".join(REQUIRED_COLUMNS) + "\n"


def wilson_ci_pct(churned: int, total: int, alpha: float = 0.05) -> tuple[float, float]:
    """Compute a 95% Wilson confidence interval in percentage points."""
    if total <= 0:
        return (0.0, 0.0)
    lo, hi = proportion_confint(churned, total, alpha=alpha, method="wilson")
    return round(float(lo) * 100.0, 2), round(float(hi) * 100.0, 2)


def _describe_cramers_v(v: float) -> str:
    """Return a plain-English strength description for Cramér's V (0 to 1)."""
    if v >= 0.30:
        return "strong link"
    if v >= 0.15:
        return "moderate link"
    if v >= 0.05:
        return "weak link"
    return "very weak link"


def validate_and_prepare(
    source: bytes | BytesIO | StringIO | str,
    usd_to_inr: float = USD_TO_INR,
) -> ValidationReport:
    """Load CSV in memory, validate fields, and add MonthlyCharges_INR / TotalCharges_INR.

    Never edits the source CSV, never drops or imputes blank TotalCharges, and keeps
    'No internet service' separate from 'No'.
    """
    report = ValidationReport(is_valid=False)

    if usd_to_inr <= 0:
        report.errors.append("Conversion rate must be greater than zero.")
        return report

    try:
        if isinstance(source, (bytes, bytearray)):
            if len(source) > MAX_UPLOAD_BYTES:
                report.errors.append(
                    f"The uploaded file exceeds the {MAX_UPLOAD_BYTES // (1024 * 1024)} MB limit."
                )
                return report
            if len(source.strip()) == 0:
                report.errors.append("The uploaded file is empty.")
                return report
            raw_df = pd.read_csv(BytesIO(source))
        else:
            raw_df = pd.read_csv(source)
    except pd.errors.EmptyDataError:
        report.errors.append("The uploaded CSV file contains no columns or rows.")
        return report
    except UnicodeDecodeError:
        report.errors.append(
            "Could not read the file as UTF-8 text. Please export the CSV with UTF-8 encoding."
        )
        return report
    except Exception as exc:  # noqa: BLE001
        report.errors.append(f"Could not parse the CSV file ({exc}).")
        return report

    raw_df.columns = [str(c).strip() for c in raw_df.columns]

    if raw_df.empty:
        report.errors.append("The CSV has column headers but zero customer rows.")
        return report

    missing_cols = [c for c in REQUIRED_COLUMNS if c not in raw_df.columns]
    if missing_cols:
        report.errors.append(
            "Missing required column(s): " + ", ".join(missing_cols) + "."
        )
        return report

    df = raw_df.copy()

    for col in ["customerID", "InternetService", "TechSupport", "Contract", "Churn"]:
        df[col] = df[col].where(df[col].isna(), df[col].astype(str).str.strip())

    tenure_num = pd.to_numeric(df["tenure"], errors="coerce")
    bad_tenure = int(tenure_num.isna().sum())
    neg_tenure = int((tenure_num < 0).sum())

    mc_num = pd.to_numeric(df["MonthlyCharges"], errors="coerce")
    bad_mc = int(mc_num.isna().sum())
    neg_mc = int((mc_num < 0).sum())

    tc_num = pd.to_numeric(df["TotalCharges"], errors="coerce")
    blank_tc = int(tc_num.isna().sum())
    zero_tenure_blank_tc = int((tc_num.isna() & (tenure_num == 0)).sum())

    if bad_tenure == len(df) or bad_mc == len(df):
        report.errors.append(
            "Numeric columns 'tenure' or 'MonthlyCharges' contain no valid numbers."
        )
        return report

    if bad_tenure > 0 or neg_tenure > 0:
        report.errors.append(
            f"'tenure' has {bad_tenure} non-numeric/missing value(s) and {neg_tenure} negative value(s). "
            "Please provide non-negative numeric tenure months."
        )
    if bad_mc > 0 or neg_mc > 0:
        report.errors.append(
            f"'MonthlyCharges' has {bad_mc} non-numeric/missing value(s) and {neg_mc} negative value(s). "
            "Please provide non-negative numeric charge amounts."
        )

    valid_churn = df["Churn"].isin(["Yes", "No"])
    invalid_churn_count = int((~valid_churn).sum())
    if invalid_churn_count == len(df):
        found_vals = sorted(df["Churn"].dropna().unique().tolist())[:5]
        report.errors.append(
            f"'Churn' must contain 'Yes' or 'No'. Found unexpected values: {found_vals}."
        )
        return report
    if invalid_churn_count > 0:
        bad_vals = sorted(df.loc[~valid_churn, "Churn"].dropna().unique().tolist())[:5]
        report.errors.append(
            f"'Churn' has {invalid_churn_count} row(s) not equal to 'Yes' or 'No' (found: {bad_vals})."
        )

    for cat_col in ["Contract", "InternetService", "TechSupport"]:
        missing_cat = int(df[cat_col].isna().sum() + (df[cat_col] == "").sum())
        if missing_cat > 0:
            report.errors.append(
                f"'{cat_col}' has {missing_cat} missing/blank value(s)."
            )

    if report.errors:
        return report

    df["tenure"] = tenure_num
    df["MonthlyCharges"] = mc_num
    df["TotalCharges"] = tc_num
    df["MonthlyCharges_INR"] = df["MonthlyCharges"] * float(usd_to_inr)
    df["TotalCharges_INR"] = df["TotalCharges"] * float(usd_to_inr)

    dup_ids = int(df["customerID"].duplicated().sum())
    if dup_ids > 0:
        report.warnings.append(
            f"Found {dup_ids:,} duplicate customerID value(s). Rows were kept as supplied."
        )

    if blank_tc > 0:
        report.warnings.append(
            f"Found {blank_tc:,} blank or non-numeric TotalCharges value(s) coerced to NaN "
            f"({zero_tenure_blank_tc:,} with tenure = 0). Rows were retained without dropping or filling in values."
        )

    expected_cats = {
        "Contract": {"Month-to-month", "One year", "Two year"},
        "InternetService": {"DSL", "Fiber optic", "No"},
        "TechSupport": {"Yes", "No", "No internet service"},
    }
    for col, allowed in expected_cats.items():
        extra = sorted(set(df[col].dropna().unique()) - allowed)
        if extra:
            report.warnings.append(
                f"Column '{col}' contains non-standard category value(s): {', '.join(extra)}."
            )

    df["tenure_group"] = np.select(
        [df["tenure"] <= 12, df["tenure"] <= 24],
        ["0-12 months", "13-24 months"],
        default="25+ months",
    )
    if "SeniorCitizen" in df.columns:
        df["SeniorCitizenLabel"] = df["SeniorCitizen"].map({0: "Not senior", 1: "Senior"}).fillna("Unknown")

    no_inet_count = int((df["InternetService"] == "No").sum())
    ts_no_inet_count = int((df["TechSupport"] == "No internet service").sum())

    report.quality_rows = [
        {"Check": "Customer rows", "Result": f"{len(df):,}", "Handling": "All valid rows loaded in memory"},
        {"Check": "Required columns", "Result": "All 8 present", "Handling": "Validated schema before analysis"},
        {"Check": "Duplicate customerID", "Result": f"{dup_ids:,}", "Handling": "Reported transparently; rows retained"},
        {
            "Check": "Blank TotalCharges",
            "Result": f"{blank_tc:,} ({zero_tenure_blank_tc:,} at tenure = 0)",
            "Handling": "Coerced to NaN; not silently dropped or imputed",
        },
        {
            "Check": "No internet service",
            "Result": f"{no_inet_count:,} InternetService='No' / {ts_no_inet_count:,} TechSupport='No internet service'",
            "Handling": "Kept separate from 'No'; excluded from internet-only TechSupport cuts",
        },
        {
            "Check": "Rupee conversion",
            "Result": f"₹{usd_to_inr:g} per US$1 (illustrative)",
            "Handling": "Added MonthlyCharges_INR & TotalCharges_INR; not real Indian telecom prices",
        },
    ]

    report.df = df
    report.is_valid = True
    return report


def compute_baseline(df: pd.DataFrame) -> dict[str, Any]:
    """Calculate executive snapshot metrics in Indian Rupees from the supplied DataFrame."""
    total_customers = int(len(df))
    churned_customers = int((df["Churn"] == "Yes").sum())
    retained_customers = total_customers - churned_customers

    snapshot_churn_pct = round(100.0 * churned_customers / total_customers, 2) if total_customers else 0.0
    ci_low, ci_high = wilson_ci_pct(churned_customers, total_customers)

    total_mc_inr = round(float(df["MonthlyCharges_INR"].sum()), 2) if total_customers else 0.0
    churned_mc_inr = round(float(df.loc[df["Churn"] == "Yes", "MonthlyCharges_INR"].sum()), 2) if total_customers else 0.0
    charge_share_pct = round(100.0 * churned_mc_inr / total_mc_inr, 2) if total_mc_inr > 0 else 0.0

    mean_churned_inr = (
        round(float(df.loc[df["Churn"] == "Yes", "MonthlyCharges_INR"].mean()), 2)
        if churned_customers > 0
        else 0.0
    )
    mean_retained_inr = (
        round(float(df.loc[df["Churn"] == "No", "MonthlyCharges_INR"].mean()), 2)
        if retained_customers > 0
        else 0.0
    )

    return {
        "total_customers": total_customers,
        "churned_customers": churned_customers,
        "retained_customers": retained_customers,
        "snapshot_churn_pct": snapshot_churn_pct,
        "ci_low_pct": ci_low,
        "ci_high_pct": ci_high,
        "total_monthly_charges_inr": total_mc_inr,
        "churned_monthly_charges_inr": churned_mc_inr,
        "churned_charge_share_pct": charge_share_pct,
        "mean_mc_churned_inr": mean_churned_inr,
        "mean_mc_retained_inr": mean_retained_inr,
    }


def summarize_by_group(
    df: pd.DataFrame,
    group_cols: list[str],
    total_churned_exposure_inr: float | None = None,
    small_threshold: int = SMALL_GROUP_THRESHOLD,
) -> pd.DataFrame:
    """Aggregate customer counts, churn rates, 95% Wilson CIs, and INR charge exposure."""
    cols_out = group_cols + [
        "customers",
        "churned_customers",
        "churn_rate_pct",
        "ci_low_pct",
        "ci_high_pct",
        "total_monthly_charges_inr",
        "churned_monthly_charges_inr",
        "churned_exposure_inr_display",
        "share_of_churned_exposure_pct",
        "small_group_flag",
    ]
    if df.empty:
        return pd.DataFrame(columns=cols_out)

    d = df.copy()
    d["_churned"] = (d["Churn"] == "Yes").astype(int)
    d["_churned_mc_inr"] = np.where(d["Churn"] == "Yes", d["MonthlyCharges_INR"], 0.0)

    if total_churned_exposure_inr is None:
        total_churned_exposure_inr = float(d["_churned_mc_inr"].sum())

    grouped = (
        d.groupby(group_cols, as_index=False, dropna=False)
        .agg(
            customers=("customerID", "count"),
            churned_customers=("_churned", "sum"),
            total_monthly_charges_inr=("MonthlyCharges_INR", "sum"),
            churned_monthly_charges_inr=("_churned_mc_inr", "sum"),
        )
    )
    grouped["churn_rate_pct"] = (
        100.0 * grouped["churned_customers"] / grouped["customers"]
    ).round(2)

    cis = [
        wilson_ci_pct(int(c), int(n))
        for c, n in zip(grouped["churned_customers"], grouped["customers"])
    ]
    grouped["ci_low_pct"] = [x[0] for x in cis]
    grouped["ci_high_pct"] = [x[1] for x in cis]
    grouped["total_monthly_charges_inr"] = grouped["total_monthly_charges_inr"].round(2)
    grouped["churned_monthly_charges_inr"] = grouped["churned_monthly_charges_inr"].round(2)
    grouped["churned_exposure_inr_display"] = grouped["churned_monthly_charges_inr"].apply(
        lambda v: format_inr_with_scale(v, decimals=0)
    )

    if total_churned_exposure_inr > 0:
        grouped["share_of_churned_exposure_pct"] = (
            100.0 * grouped["churned_monthly_charges_inr"] / total_churned_exposure_inr
        ).round(2)
    else:
        grouped["share_of_churned_exposure_pct"] = 0.0

    grouped["small_group_flag"] = grouped["customers"] < small_threshold
    return grouped[cols_out]


def run_association_test(df: pd.DataFrame, col: str, label: str) -> dict[str, Any]:
    """Run chi-square (or Fisher's exact for 2x2 with small expected counts) and compute Cramér's V."""
    base = {
        "comparison": label,
        "n": int(len(df)),
        "test_used": "Not applicable",
        "statistic": None,
        "dof": None,
        "p_value": None,
        "cramers_v": None,
        "min_expected": None,
        "plain_english_meaning": "Needs at least 2 categories in both groups to compare.",
        "note": "",
    }
    if df.empty:
        base["note"] = "No rows available in current selection."
        return base

    ct = pd.crosstab(df[col], df["Churn"])
    r, c = ct.shape
    if r < 2 or c < 2:
        base["note"] = (
            f"Requires at least 2 categories in both '{col}' and 'Churn' "
            f"(found {r} x {c} table)."
        )
        return base

    chi2, p_val, dof, expected = chi2_contingency(ct)
    min_exp = float(expected.min())
    denom = len(df) * min(r - 1, c - 1)
    v = float(np.sqrt(chi2 / denom)) if denom > 0 else 0.0
    strength = _describe_cramers_v(v)

    if ct.shape == (2, 2) and min_exp < 5:
        _, fisher_p = fisher_exact(ct)
        meaning = (
            f"Unlikely to be just chance ({strength}, V = {v:.2f}); does not prove cause."
            if fisher_p < 0.05
            else "Difference could plausibly be just chance; does not prove a link."
        )
        return {
            "comparison": label,
            "n": int(len(df)),
            "test_used": "Fisher's exact (2x2, min expected < 5)",
            "statistic": round(float(chi2), 4),
            "dof": int(dof),
            "p_value": float(fisher_p),
            "cramers_v": round(v, 4),
            "min_expected": round(min_exp, 2),
            "plain_english_meaning": meaning,
            "note": "Small expected count (< 5); Fisher's exact p-value reported.",
        }

    note = (
        "Chi-square assumptions met (min expected >= 5)."
        if min_exp >= 5
        else "Warning: min expected cell count < 5; interpret chi-square p-value cautiously."
    )
    meaning = (
        f"Unlikely to be just chance ({strength}, V = {v:.2f}); association only, not cause."
        if p_val < 0.05
        else f"Difference could plausibly be just chance ({strength}, V = {v:.2f})."
    )
    return {
        "comparison": label,
        "n": int(len(df)),
        "test_used": "Pearson chi-square",
        "statistic": round(float(chi2), 4),
        "dof": int(dof),
        "p_value": float(p_val),
        "cramers_v": round(v, 4),
        "min_expected": round(min_exp, 2),
        "plain_english_meaning": meaning,
        "note": note,
    }


def compute_techsupport_comparison(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, int]:
    """Compare TechSupport vs. Churn within each Contract among internet customers only."""
    excluded_no_inet = int((df["InternetService"] == "No").sum())
    inet = df[(df["InternetService"] != "No") & (df["TechSupport"].isin(["Yes", "No"]))].copy()

    total_churned_exp = float(df.loc[df["Churn"] == "Yes", "MonthlyCharges_INR"].sum())
    long_df = summarize_by_group(inet, ["Contract", "TechSupport"], total_churned_exposure_inr=total_churned_exp)

    gap_rows: list[dict[str, Any]] = []
    if not inet.empty:
        for contract, sub in inet.groupby("Contract"):
            no_sub = sub[sub["TechSupport"] == "No"]
            yes_sub = sub[sub["TechSupport"] == "Yes"]
            n_no, n_yes = int(len(no_sub)), int(len(yes_sub))
            ch_no = int((no_sub["Churn"] == "Yes").sum()) if n_no else 0
            ch_yes = int((yes_sub["Churn"] == "Yes").sum()) if n_yes else 0
            r_no = round(100.0 * ch_no / n_no, 2) if n_no else None
            r_yes = round(100.0 * ch_yes / n_yes, 2) if n_yes else None

            pp_gap = round(r_no - r_yes, 2) if (r_no is not None and r_yes is not None) else None
            rel_lower = (
                round((r_no - r_yes) / r_no * 100.0, 2)
                if (r_no is not None and r_yes is not None and r_no > 0)
                else None
            )
            ratio = (
                round(r_no / r_yes, 2)
                if (r_no is not None and r_yes is not None and r_yes > 0)
                else None
            )

            stat = run_association_test(sub, "TechSupport", f"TechSupport x Churn ({contract})")
            gap_rows.append(
                {
                    "Contract": contract,
                    "No_TechSupport": f"{r_no:.2f}% ({ch_no:,}/{n_no:,})" if r_no is not None else "N/A",
                    "Yes_TechSupport": f"{r_yes:.2f}% ({ch_yes:,}/{n_yes:,})" if r_yes is not None else "N/A",
                    "pp_gap": pp_gap,
                    "rel_reduction_pct": rel_lower,
                    "relative_ratio": ratio,
                    "p_value": stat["p_value"],
                    "cramers_v": stat["cramers_v"],
                    "plain_english": stat["plain_english_meaning"],
                    "small_group_flag": (n_no < SMALL_GROUP_THRESHOLD) or (n_yes < SMALL_GROUP_THRESHOLD),
                }
            )

    gap_df = pd.DataFrame(gap_rows)
    if not gap_df.empty and gap_df["pp_gap"].notna().any():
        gap_df = gap_df.sort_values("pp_gap", ascending=False, na_position="last").reset_index(drop=True)
    return long_df, gap_df, excluded_no_inet


def rank_segments_and_select_priority(
    df: pd.DataFrame,
    min_segment_size: int = MIN_PRIORITY_SEGMENT_SIZE,
) -> tuple[pd.DataFrame, dict[str, Any] | None, str]:
    """Rank Contract x tenure_group segments by churned monthly charges (INR) and pick priority segment."""
    ranked = summarize_by_group(df, ["Contract", "tenure_group"])
    if ranked.empty:
        return ranked, None, "No customer records match the current filters."

    ranked["eligible_priority"] = (ranked["customers"] >= min_segment_size) & (
        ranked["churned_monthly_charges_inr"] > 0
    )
    ranked = ranked.sort_values(
        ["churned_monthly_charges_inr", "churn_rate_pct", "customers"],
        ascending=[False, False, False],
    ).reset_index(drop=True)
    ranked["exposure_rank"] = ranked.index + 1

    eligible = ranked[ranked["eligible_priority"]]
    if eligible.empty:
        if ranked["churned_monthly_charges_inr"].sum() == 0:
            reason = (
                "No priority segment can be selected because there are 0 churned customers "
                "(₹0 churned monthly-charge exposure) in the current selection."
            )
        else:
            reason = (
                f"No priority segment qualifies because no Contract × tenure segment has at least "
                f"{min_segment_size} customers with churned monthly-charge exposure."
            )
        return ranked, None, reason

    top = eligible.iloc[0].to_dict()
    top_exp_str = format_inr_with_scale(top["churned_monthly_charges_inr"], decimals=0)
    reason = (
        f"Selected '{top['Contract']} × {top['tenure_group']}' because it has the largest churned "
        f"monthly charges ({top_exp_str}, {top['share_of_churned_exposure_pct']:.2f}% of all churned monthly charges) "
        f"among groups with at least {min_segment_size} customers ({int(top['customers']):,} customers; "
        f"{int(top['churned_customers']):,} churned; {top['churn_rate_pct']:.2f}% snapshot churn proportion)."
    )
    return ranked, top, reason


def compute_retention_scenario(
    churned_customers: int,
    churned_monthly_charges_inr: float,
    retain_pct: int,
) -> dict[str, Any]:
    """Compute an illustrative retention scenario in INR (NOT a forecast or causal effect)."""
    frac = retain_pct / 100.0
    retained_accounts = round(churned_customers * frac, 1)
    monthly_charges_protected = round(churned_monthly_charges_inr * frac, 2)
    annualized_charges_protected = round(monthly_charges_protected * 12.0, 2)
    return {
        "retain_pct": retain_pct,
        "retained_accounts": retained_accounts,
        "monthly_charges_protected_inr": monthly_charges_protected,
        "annualized_charges_protected_inr": annualized_charges_protected,
    }


def generate_manager_summary(
    baseline: dict[str, Any],
    priority: dict[str, Any] | None,
    priority_reason: str,
    tech_gap: pd.DataFrame,
    scenario: dict[str, Any],
    usd_to_inr: float = USD_TO_INR,
    filter_description: str = "All records",
) -> str:
    """Build a plain-language manager summary with no jargon or formulas, in Indian Rupees."""
    total_str = format_inr_with_scale(baseline["total_monthly_charges_inr"], decimals=0)
    churned_str = format_inr_with_scale(baseline["churned_monthly_charges_inr"], decimals=0)

    lines = [
        "# Customer Retention — Manager Summary",
        "",
        f"**View analysed:** {filter_description}",
        "",
        "## What is happening right now",
        f"Out of **{baseline['total_customers']:,} customers** in this snapshot, **{baseline['churned_customers']:,} ({baseline['snapshot_churn_pct']:.2f}%)** left.",
        f"Those customers who left represent **{churned_str}** out of **{total_str}** in total monthly charges — that is **{baseline['churned_charge_share_pct']:.2f}%** of monthly charges, meaning customers who left tended to have higher monthly bills on average ({format_inr(baseline['mean_mc_churned_inr'])} vs. {format_inr(baseline['mean_mc_retained_inr'])}).",
        "",
        f"*Currency note: Original charges are in US dollars, converted at an assumed rate of ₹{usd_to_inr:g} per dollar for illustration. These are not real Indian telecom prices, and percentages and rankings do not change with the rate.*",
        "",
        "## Who we should focus on first",
        priority_reason,
    ]

    if priority is not None:
        lines.extend([
            "",
            "## What we recommend testing next",
            f"Run one small, fair pilot test among active **{priority['Contract']}** customers in their **{priority['tenure_group']}** window: give half of them a friendly 30-day onboarding check-in plus a complimentary 90-day tech-support bundle, and leave the other half on the normal experience.",
            f"Important: **{priority['churn_rate_pct']:.2f}%** is a snapshot share from this file, not what we expect over the next 60–90 days. Before setting the pilot size and offer budget, we need the actual 60- or 90-day drop-off rate among active accounts in this group, how many new customers join each month, and profit-margin numbers from finance.",
        ])

    if not tech_gap.empty and tech_gap["pp_gap"].notna().any():
        top_pp = tech_gap[tech_gap["pp_gap"].notna()].iloc[0]
        lines.extend([
            "",
            "## Tech support observation (internet customers only)",
            f"In percentage points, the gap between customers without TechSupport and those with TechSupport is largest on **{top_pp['Contract']}** plans (**{top_pp['pp_gap']:.2f} percentage points**, or **{top_pp['rel_reduction_pct']:.2f}% lower** with TechSupport). This pattern is an observation, not proof that adding TechSupport alone stops cancellations.",
        ])

    scen_mo = format_inr_with_scale(scenario["monthly_charges_protected_inr"], decimals=0)
    scen_yr = format_inr_with_scale(scenario["annualized_charges_protected_inr"], decimals=0)
    lines.extend([
        "",
        f"## What-if illustration ({scenario['retain_pct']}% kept — not a forecast)",
        f"If we kept **{scenario['retain_pct']}%** of the churn-associated customers in this view (**{scenario['retained_accounts']:,.1f} accounts**), their monthly bills add up to **{scen_mo}** per month (about **{scen_yr}** over 12 months). This shows bill exposure only, not profit.",
        "",
        "## What this snapshot does not tell us",
        "- Why individual customers left, or whether an offer will definitely keep them.",
        "- Monthly trends over time (this is a single point-in-time snapshot).",
        "- Realised profit margins or support delivery costs.",
    ])
    return "\n".join(lines) + "\n"


def generate_markdown_summary(
    df: pd.DataFrame,
    baseline: dict[str, Any],
    ranked: pd.DataFrame,
    priority: dict[str, Any] | None,
    priority_reason: str,
    tech_gap: pd.DataFrame,
    scenario: dict[str, Any],
    filter_description: str,
    usd_to_inr: float = USD_TO_INR,
) -> str:
    """Build a detailed downloadable Markdown report computed strictly from the active dataset in INR."""
    lines = [
        "# Telecom Customer Retention Analysis — Generated Summary",
        "",
        f"**Scope / Filters:** {filter_description}",
        f"**Currency Note:** Source data is in US dollars, converted at an assumed rate of **₹{usd_to_inr:g} per dollar** for illustration (not real Indian telecom prices). Percentages, counts, and rankings do not change with the rate.",
        "**Scope Caution:** Static customer-level snapshot; figures reflect associations and monthly-charge exposure, not causal effects or realized profit.",
        "",
        "## Executive Baseline",
        f"- **Customers:** {baseline['total_customers']:,}",
        f"- **Churned customers:** {baseline['churned_customers']:,}",
        f"- **Snapshot churn proportion:** {baseline['snapshot_churn_pct']:.2f}% (95% Wilson CI: {baseline['ci_low_pct']:.2f}%–{baseline['ci_high_pct']:.2f}% — true churn rate is likely in this range)",
        f"- **Total monthly charges:** {format_inr_with_scale(baseline['total_monthly_charges_inr'])}",
        f"- **Churned monthly-charge exposure:** {format_inr_with_scale(baseline['churned_monthly_charges_inr'])}",
        f"- **Churned monthly-charge share:** {baseline['churned_charge_share_pct']:.2f}%",
        "",
        "## Priority Segment & Proposed Experiment",
        f"- **Selection outcome:** {priority_reason}",
    ]
    if priority is not None:
        lines.extend([
            f"- **Experiment design:** Test one intervention (proactive 30-day onboarding check-in + complimentary 90-day TechSupport / priority support bundle) against a business-as-usual control group among active `{priority['Contract']}` customers in the `{priority['tenure_group']}` tenure band over a 60–90 day follow-up window.",
            f"- **Snapshot caution:** The observed {priority['churn_rate_pct']:.2f}% rate is a snapshot proportion, not an expected 60–90 day baseline churn rate for active customers.",
            "- **Pilot sizing inputs required:** Historical 60-/90-day baseline churn rate for active customers in this segment, monthly eligible customer volume, target minimum detectable effect (MDE), statistical power/alpha, and contribution margin inputs from finance.",
        ])
    lines.extend([
        "",
        f"## Illustrative Scenario ({scenario['retain_pct']}% Retention Assumption — Not a Prediction)",
        f"- Hypothetical churn-associated accounts retained: **{scenario['retained_accounts']:,.1f}**",
        f"- Associated monthly charges protected: **{format_inr_with_scale(scenario['monthly_charges_protected_inr'])}/month** ({format_inr_with_scale(scenario['annualized_charges_protected_inr'])} annualized gross charges; not profit).",
        "",
    ])

    if not tech_gap.empty:
        lines.append("## TechSupport × Contract (Internet Customers Only)")
        for row in tech_gap.itertuples():
            pp = f"{row.pp_gap:.2f} pp" if pd.notna(row.pp_gap) else "N/A"
            rel = f"{row.rel_reduction_pct:.2f}% lower ({row.relative_ratio:.2f}x)" if pd.notna(row.rel_reduction_pct) and pd.notna(row.relative_ratio) else "N/A"
            lines.append(f"- **{row.Contract}:** No={row.No_TechSupport} vs. Yes={row.Yes_TechSupport} | Gap: {pp} | Relative: {rel}")
        lines.append("")

    if not ranked.empty:
        lines.append("## Segment Exposure Ranking (Contract × Tenure)")
        lines.append("| Rank | Contract | Tenure | Customers | Churned | Churn % | Churned Monthly Charges (₹) | Share % |")
        lines.append("|---:|---|---|---:|---:|---:|---:|---:|")
        for row in ranked.itertuples():
            lines.append(
                f"| {row.exposure_rank} | {row.Contract} | {row.tenure_group} | {int(row.customers):,} | "
                f"{int(row.churned_customers):,} | {row.churn_rate_pct:.2f}% | "
                f"{format_inr_with_scale(row.churned_monthly_charges_inr)} | {row.share_of_churned_exposure_pct:.2f}% |"
            )

    return "\n".join(lines) + "\n"
