"""Load cleaned Telco churn data (with INR columns) into SQLite, run SQL queries, and validate against Python."""

from pathlib import Path
import sqlite3
import sys

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.config import USD_TO_INR  # noqa: E402

CSV_PATH = ROOT / "data" / "Telco-Customer-Churn.csv"
DB_PATH = ROOT / "data" / "telco_churn.db"
SQL_DIR = ROOT / "sql"


def load_and_clean(csv_path: Path = CSV_PATH) -> pd.DataFrame:
    """Load raw CSV, add INR columns at shared rate, and apply documented cleaning rules."""
    df = pd.read_csv(csv_path)
    df["TotalCharges"] = pd.to_numeric(df["TotalCharges"], errors="coerce")
    df["MonthlyCharges_INR"] = df["MonthlyCharges"] * USD_TO_INR
    df["TotalCharges_INR"] = df["TotalCharges"] * USD_TO_INR
    df["SeniorCitizenLabel"] = df["SeniorCitizen"].map({0: "Not senior", 1: "Senior"})
    df["tenure_group"] = np.select(
        [df["tenure"] <= 12, df["tenure"] <= 24],
        ["0-12 months", "13-24 months"],
        default="25+ months",
    )
    q75_inr = df["MonthlyCharges_INR"].quantile(0.75)
    df["HighChargeGroup"] = np.where(
        df["MonthlyCharges_INR"] >= q75_inr,
        "High charge (top 25%)",
        "Standard (<75th pct)",
    )
    return df


def build_sqlite_db(df: pd.DataFrame, db_path: Path = DB_PATH) -> None:
    """Write cleaned customer snapshot table into SQLite."""
    if db_path.exists():
        db_path.unlink()
    with sqlite3.connect(db_path) as conn:
        df.to_sql("customers", conn, if_exists="replace", index=False)


def run_sql_file(conn: sqlite3.Connection, sql_path: Path) -> pd.DataFrame:
    """Execute a .sql file and return results as a DataFrame."""
    query = sql_path.read_text(encoding="utf-8")
    return pd.read_sql_query(query, conn)


def main() -> None:
    df = load_and_clean()
    build_sqlite_db(df)

    with sqlite3.connect(DB_PATH) as conn:
        sql_01 = run_sql_file(conn, SQL_DIR / "01_churn_by_contract.sql")
        sql_02 = run_sql_file(conn, SQL_DIR / "02_tech_support_by_contract.sql")
        sql_03 = run_sql_file(conn, SQL_DIR / "03_segment_exposure_ranking.sql")

    # Python reference 01: Churn by Contract (INR)
    py_01 = (
        df.assign(churned=(df["Churn"] == "Yes").astype(int))
        .assign(
            churned_mc_inr=lambda d: np.where(
                d["Churn"] == "Yes", d["MonthlyCharges_INR"], 0.0
            )
        )
        .groupby("Contract", as_index=False)
        .agg(
            customers=("customerID", "count"),
            churned_customers=("churned", "sum"),
            total_monthly_charges_inr=("MonthlyCharges_INR", "sum"),
            churned_monthly_charges_inr=("churned_mc_inr", "sum"),
        )
    )
    py_01["churn_rate_pct"] = (
        100.0 * py_01["churned_customers"] / py_01["customers"]
    ).round(2)
    py_01["total_monthly_charges_inr"] = py_01["total_monthly_charges_inr"].round(2)
    py_01["churned_monthly_charges_inr"] = py_01["churned_monthly_charges_inr"].round(2)
    py_01 = py_01.sort_values("churn_rate_pct", ascending=False).reset_index(drop=True)

    # Python reference 02: TechSupport x Contract (Internet customers only, INR)
    inet = df[
        (df["InternetService"] != "No") & (df["TechSupport"].isin(["Yes", "No"]))
    ].copy()
    py_02 = (
        inet.assign(churned=(inet["Churn"] == "Yes").astype(int))
        .assign(
            churned_mc_inr=lambda d: np.where(
                d["Churn"] == "Yes", d["MonthlyCharges_INR"], 0.0
            )
        )
        .groupby(["Contract", "TechSupport"], as_index=False)
        .agg(
            customers=("customerID", "count"),
            churned_customers=("churned", "sum"),
            churned_monthly_charges_inr=("churned_mc_inr", "sum"),
        )
    )
    py_02["churn_rate_pct"] = (
        100.0 * py_02["churned_customers"] / py_02["customers"]
    ).round(2)
    py_02["churned_monthly_charges_inr"] = py_02["churned_monthly_charges_inr"].round(2)
    py_02 = py_02.sort_values(
        ["Contract", "churn_rate_pct"], ascending=[True, False]
    ).reset_index(drop=True)

    # Python reference 03: Contract x tenure_group ranked by churned monthly charges (INR)
    py_03 = (
        df.assign(churned=(df["Churn"] == "Yes").astype(int))
        .assign(
            churned_mc_inr=lambda d: np.where(
                d["Churn"] == "Yes", d["MonthlyCharges_INR"], 0.0
            )
        )
        .groupby(["Contract", "tenure_group"], as_index=False)
        .agg(
            customers=("customerID", "count"),
            churned_customers=("churned", "sum"),
            churned_monthly_charges_inr=("churned_mc_inr", "sum"),
            total_monthly_charges_inr=("MonthlyCharges_INR", "sum"),
        )
    )
    py_03["churn_rate_pct"] = (
        100.0 * py_03["churned_customers"] / py_03["customers"]
    ).round(2)
    py_03["churned_monthly_charges_inr"] = py_03["churned_monthly_charges_inr"].round(2)
    py_03["total_monthly_charges_inr"] = py_03["total_monthly_charges_inr"].round(2)
    py_03["within_segment_charge_share_pct"] = (
        100.0 * py_03["churned_monthly_charges_inr"] / py_03["total_monthly_charges_inr"]
    ).round(2)
    total_churned_exp = py_03["churned_monthly_charges_inr"].sum()
    py_03["share_of_total_churned_exposure_pct"] = (
        100.0 * py_03["churned_monthly_charges_inr"] / total_churned_exp
    ).round(2)
    py_03["exposure_rank"] = (
        py_03["churned_monthly_charges_inr"].rank(method="min", ascending=False).astype(int)
    )
    py_03 = py_03.sort_values(
        ["exposure_rank", "churn_rate_pct"], ascending=[True, False]
    ).reset_index(drop=True)

    pd.testing.assert_frame_equal(
        sql_01[["Contract", "customers", "churned_customers", "churn_rate_pct", "total_monthly_charges_inr", "churned_monthly_charges_inr"]],
        py_01[["Contract", "customers", "churned_customers", "churn_rate_pct", "total_monthly_charges_inr", "churned_monthly_charges_inr"]],
        check_dtype=False,
    )
    pd.testing.assert_frame_equal(
        sql_02[["Contract", "TechSupport", "customers", "churned_customers", "churn_rate_pct", "churned_monthly_charges_inr"]],
        py_02[["Contract", "TechSupport", "customers", "churned_customers", "churn_rate_pct", "churned_monthly_charges_inr"]],
        check_dtype=False,
    )
    pd.testing.assert_frame_equal(
        sql_03[["Contract", "tenure_group", "customers", "churned_customers", "churn_rate_pct", "churned_monthly_charges_inr", "total_monthly_charges_inr", "within_segment_charge_share_pct", "share_of_total_churned_exposure_pct", "exposure_rank"]],
        py_03[["Contract", "tenure_group", "customers", "churned_customers", "churn_rate_pct", "churned_monthly_charges_inr", "total_monthly_charges_inr", "within_segment_charge_share_pct", "share_of_total_churned_exposure_pct", "exposure_rank"]],
        check_dtype=False,
    )

    print(f"Conversion rate applied: ₹{USD_TO_INR:.0f} per US$1")
    print("=== SQL 01: Churn by Contract (INR, Validated against Python) ===")
    print(sql_01.to_string(index=False))
    print("\n=== SQL 02: TechSupport x Contract (Internet customers, INR, Validated) ===")
    print(sql_02.to_string(index=False))
    print("\n=== SQL 03: Contract x Tenure Exposure Ranking (INR, Validated) ===")
    print(sql_03.to_string(index=False))
    print("\nALL SQLITE QUERIES MATCH PYTHON EXACTLY.")


if __name__ == "__main__":
    main()
