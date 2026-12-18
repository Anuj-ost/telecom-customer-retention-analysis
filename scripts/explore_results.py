"""Compute and print all exact analytical metrics, cross-tabs, and statistical tests from Telco-Customer-Churn.csv."""

from pathlib import Path
import sys
import numpy as np
import pandas as pd
from scipy.stats import chi2_contingency, fisher_exact
from statsmodels.stats.proportion import proportion_confint

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.config import USD_TO_INR, format_inr_with_scale  # noqa: E402

CSV_PATH = ROOT / "data" / "Telco-Customer-Churn.csv"


def wilson_ci(churned: int, total: int) -> tuple[float, float]:
    if total == 0:
        return (np.nan, np.nan)
    lo, hi = proportion_confint(churned, total, alpha=0.05, method="wilson")
    return round(lo * 100, 2), round(hi * 100, 2)


def cramers_v(chi2: float, n: int, r: int, c: int) -> float:
    denom = n * min(r - 1, c - 1)
    return float(np.sqrt(chi2 / denom)) if denom > 0 else np.nan


def summarize(df: pd.DataFrame, group_cols: list[str], total_churned_exposure: float) -> pd.DataFrame:
    d = df.copy()
    d["churned"] = (d["Churn"] == "Yes").astype(int)
    d["churned_mc"] = np.where(d["Churn"] == "Yes", d["MonthlyCharges_INR"], 0.0)
    g = (
        d.groupby(group_cols, as_index=False, dropna=False)
        .agg(
            customers=("customerID", "count"),
            churned_customers=("churned", "sum"),
            total_monthly_charges_inr=("MonthlyCharges_INR", "sum"),
            churned_monthly_charges_inr=("churned_mc", "sum"),
        )
    )
    g["churn_rate_pct"] = (100.0 * g["churned_customers"] / g["customers"]).round(2)
    cis = [wilson_ci(int(c), int(n)) for c, n in zip(g["churned_customers"], g["customers"])]
    g["ci_low_pct"] = [x[0] for x in cis]
    g["ci_high_pct"] = [x[1] for x in cis]
    g["total_monthly_charges_inr"] = g["total_monthly_charges_inr"].round(2)
    g["churned_monthly_charges_inr"] = g["churned_monthly_charges_inr"].round(2)
    g["share_of_churned_exposure_pct"] = (
        100.0 * g["churned_monthly_charges_inr"] / total_churned_exposure
    ).round(2)
    g["small_group_flag"] = g["customers"] < 50
    return g


def chi_sq_report(df: pd.DataFrame, col: str, label: str) -> dict:
    ct = pd.crosstab(df[col], df["Churn"])
    chi2, p, dof, expected = chi2_contingency(ct)
    v = cramers_v(chi2, len(df), ct.shape[0], ct.shape[1])
    min_exp = float(expected.min())
    fisher_p = np.nan
    if ct.shape == (2, 2) and min_exp < 5:
        _, fisher_p = fisher_exact(ct)
    return {
        "comparison": label,
        "n": int(len(df)),
        "shape": f"{ct.shape[0]}x{ct.shape[1]}",
        "chi2": round(float(chi2), 4),
        "dof": int(dof),
        "p_value": float(p),
        "cramers_v": round(v, 4),
        "min_expected": round(min_exp, 2),
        "fisher_p": fisher_p,
    }


def main() -> None:
    df = pd.read_csv(CSV_PATH)
    print("Shape:", df.shape)
    print("Duplicate customerID:", df["customerID"].duplicated().sum())
    df["TotalCharges"] = pd.to_numeric(df["TotalCharges"], errors="coerce")
    df["MonthlyCharges_INR"] = df["MonthlyCharges"] * USD_TO_INR
    df["TotalCharges_INR"] = df["TotalCharges"] * USD_TO_INR
    print("Missing after coercion:\n", df.isna().sum()[df.isna().sum() > 0])
    print("Zero tenure rows:", (df["tenure"] == 0).sum())
    print("Unique categoricals:")
    for col in [
        "gender", "SeniorCitizen", "Partner", "Dependents",
        "PhoneService", "MultipleLines", "InternetService",
        "OnlineSecurity", "OnlineBackup", "DeviceProtection",
        "TechSupport", "StreamingTV", "StreamingMovies",
        "Contract", "PaperlessBilling", "PaymentMethod", "Churn",
    ]:
        print(f"  {col}: {df[col].value_counts(dropna=False).to_dict()}")

    df["SeniorCitizenLabel"] = df["SeniorCitizen"].map({0: "Not senior", 1: "Senior"})
    df["tenure_group"] = np.select(
        [df["tenure"] <= 12, df["tenure"] <= 24],
        ["0-12 months", "13-24 months"],
        default="25+ months",
    )
    df["tenure_group_5"] = np.select(
        [df["tenure"] <= 6, df["tenure"] <= 12, df["tenure"] <= 24, df["tenure"] <= 48],
        ["0-6 months", "7-12 months", "13-24 months", "25-48 months"],
        default="49+ months",
    )
    q75 = float(df["MonthlyCharges_INR"].quantile(0.75))
    df["HighChargeGroup"] = np.where(
        df["MonthlyCharges_INR"] >= q75, "High charge (top 25%)", "Standard (<75th pct)"
    )

    total_n = len(df)
    churned_n = int((df["Churn"] == "Yes").sum())
    churn_pct = round(100.0 * churned_n / total_n, 2)
    ci_lo, ci_hi = wilson_ci(churned_n, total_n)
    total_mc = round(float(df["MonthlyCharges_INR"].sum()), 2)
    churned_mc = round(float(df.loc[df["Churn"] == "Yes", "MonthlyCharges_INR"].sum()), 2)
    charge_share_pct = round(100.0 * churned_mc / total_mc, 2)

    print("\n=== EXECUTIVE BASELINE ===")
    print(f"Total customers: {total_n}")
    print(f"Churned customers: {churned_n}")
    print(f"Snapshot churn proportion: {churn_pct}% (95% Wilson CI: [{ci_lo}%, {ci_hi}%])")
    print(f"Total monthly charges (INR): {format_inr_with_scale(total_mc)}")
    print(f"Churned monthly-charge exposure (INR): {format_inr_with_scale(churned_mc)}")
    print(f"Churned monthly-charge share: {charge_share_pct}%")
    print(f"75th percentile MonthlyCharges_INR threshold: {format_inr_with_scale(q75, 2)}")
    print(f"Mean MonthlyCharges_INR (Churned vs Retained): {format_inr_with_scale(df.loc[df['Churn']=='Yes','MonthlyCharges_INR'].mean())} vs {format_inr_with_scale(df.loc[df['Churn']=='No','MonthlyCharges_INR'].mean())}")

    for col in ["Contract", "tenure_group", "InternetService", "HighChargeGroup", "PaymentMethod"]:
        print(f"\n=== SINGLE VARIABLE: {col} ===")
        print(summarize(df, [col], churned_mc).sort_values("churn_rate_pct", ascending=False).to_string(index=False))

    inet = df[df["InternetService"] != "No"].copy()
    for col in ["TechSupport", "OnlineSecurity"]:
        print(f"\n=== SINGLE VARIABLE (FULL, incl. No internet service): {col} ===")
        print(summarize(df, [col], churned_mc).to_string(index=False))
        print(f"\n=== SINGLE VARIABLE (INTERNET ONLY, n={len(inet)}): {col} ===")
        print(summarize(inet, [col], churned_mc).to_string(index=False))

    print("\n=== CROSS-TAB 1: Contract x tenure_group ===")
    ct1 = summarize(df, ["Contract", "tenure_group"], churned_mc).sort_values(
        "churned_monthly_charges_inr", ascending=False
    )
    print(ct1.to_string(index=False))

    print("\n=== SENSITIVITY: Contract x tenure_group_5 ===")
    ct1_5 = summarize(df, ["Contract", "tenure_group_5"], churned_mc).sort_values(
        ["Contract", "tenure_group_5"]
    )
    print(ct1_5.to_string(index=False))

    print("\n=== CROSS-TAB 2: TechSupport x Contract (Internet customers only) ===")
    ct2 = summarize(inet, ["Contract", "TechSupport"], churned_mc).sort_values(
        ["Contract", "churn_rate_pct"], ascending=[True, False]
    )
    print(ct2.to_string(index=False))

    print("\n=== EXPLORATORY DRILL-DOWN: Contract x tenure_group x InternetService ===")
    ct3 = summarize(df, ["Contract", "tenure_group", "InternetService"], churned_mc).sort_values(
        "churned_monthly_charges_inr", ascending=False
    )
    print(ct3.head(10).to_string(index=False))

    print("\n=== STATISTICAL TESTS ===")
    tests = [
        chi_sq_report(df, "Contract", "Contract x Churn"),
        chi_sq_report(df, "tenure_group", "Tenure Group x Churn"),
        chi_sq_report(df, "InternetService", "InternetService x Churn"),
        chi_sq_report(inet, "TechSupport", "TechSupport x Churn (Internet only)"),
        chi_sq_report(inet, "OnlineSecurity", "OnlineSecurity x Churn (Internet only)"),
        chi_sq_report(df, "HighChargeGroup", "HighChargeGroup x Churn"),
    ]
    for tg in ["0-12 months", "13-24 months", "25+ months"]:
        sub = df[df["tenure_group"] == tg]
        tests.append(chi_sq_report(sub, "Contract", f"Contract x Churn (tenure={tg})"))
    for c in ["Month-to-month", "One year", "Two year"]:
        sub = inet[inet["Contract"] == c]
        tests.append(chi_sq_report(sub, "TechSupport", f"TechSupport x Churn (Internet, Contract={c})"))

    print(pd.DataFrame(tests).to_string(index=False))


if __name__ == "__main__":
    main()
