"""Automated unit and edge-case tests for app/config.py and app/analysis.py."""

from pathlib import Path

from app.analysis import (
    REQUIRED_COLUMNS,
    build_blank_template_csv,
    compute_baseline,
    compute_retention_scenario,
    compute_techsupport_comparison,
    generate_manager_summary,
    generate_markdown_summary,
    rank_segments_and_select_priority,
    run_association_test,
    validate_and_prepare,
)
from app.config import USD_TO_INR, format_inr, format_inr_short, format_inr_with_scale

ROOT = Path(__file__).resolve().parent.parent
SAMPLE_CSV = ROOT / "data" / "Telco-Customer-Churn.csv"


def test_inr_formatting_helpers():
    assert USD_TO_INR == 95.0
    assert format_inr(13217430.75) == "₹1,32,17,431"
    assert format_inr_short(13217430.75) == "₹1.32 crore"
    assert format_inr_short(6488637.75) == "₹64.89 lakh"
    assert format_inr_with_scale(6488637.75) == "₹64,88,638 (₹64.89 lakh)"
    assert format_inr(62016) == "₹62,016"


def test_sample_dataset_exact_metrics_in_inr():
    report = validate_and_prepare(SAMPLE_CSV.read_bytes())
    assert report.is_valid, f"Expected valid sample data, got errors: {report.errors}"
    assert report.df is not None
    assert len(report.df) == 7043
    assert int(report.df["TotalCharges"].isna().sum()) == 11
    assert "MonthlyCharges_INR" in report.df.columns
    assert "TotalCharges_INR" in report.df.columns

    baseline = compute_baseline(report.df)
    assert baseline["total_customers"] == 7043
    assert baseline["churned_customers"] == 1869
    assert baseline["snapshot_churn_pct"] == 26.54
    assert baseline["churned_monthly_charges_inr"] == 13217430.75
    assert baseline["total_monthly_charges_inr"] == 43331077.00
    assert baseline["churned_charge_share_pct"] == 30.50

    long_df, gap_df, excluded = compute_techsupport_comparison(report.df)
    assert excluded == 1526
    assert len(long_df) == 6
    assert gap_df.iloc[0]["Contract"] == "Month-to-month"
    assert gap_df.iloc[0]["pp_gap"] == 19.67
    assert gap_df.iloc[0]["rel_reduction_pct"] == 39.05
    assert gap_df.iloc[0]["relative_ratio"] == 1.64

    ranked, priority, reason = rank_segments_and_select_priority(report.df)
    assert not ranked.empty
    assert priority is not None
    assert priority["Contract"] == "Month-to-month"
    assert priority["tenure_group"] == "0-12 months"
    assert int(priority["customers"]) == 1994
    assert priority["churn_rate_pct"] == 51.35
    assert priority["churned_monthly_charges_inr"] == 6488637.75
    assert "₹64,88,638" in reason
    assert "at least 30 customers" in reason


def test_custom_conversion_rate_preserves_percentages_and_rankings():
    r95 = validate_and_prepare(SAMPLE_CSV.read_bytes(), usd_to_inr=95.0)
    r80 = validate_and_prepare(SAMPLE_CSV.read_bytes(), usd_to_inr=80.0)
    b95 = compute_baseline(r95.df)
    b80 = compute_baseline(r80.df)
    assert b95["snapshot_churn_pct"] == b80["snapshot_churn_pct"]
    assert b95["churned_charge_share_pct"] == b80["churned_charge_share_pct"]
    assert b80["churned_monthly_charges_inr"] < b95["churned_monthly_charges_inr"]


def test_blank_template_has_all_required_columns():
    tpl = build_blank_template_csv()
    cols = tpl.strip().split(",")
    assert cols == REQUIRED_COLUMNS
    report = validate_and_prepare(tpl.encode("utf-8"))
    assert not report.is_valid
    assert any("zero customer rows" in e.lower() for e in report.errors)


def test_bad_files_handled_gracefully():
    r_empty = validate_and_prepare(b"")
    assert not r_empty.is_valid
    assert r_empty.errors

    r_missing = validate_and_prepare(b"customerID,Churn\n001,Yes\n")
    assert not r_missing.is_valid
    assert any("missing required column" in e.lower() for e in r_missing.errors)

    bad_num_csv = (
        "customerID,tenure,InternetService,TechSupport,Contract,MonthlyCharges,TotalCharges,Churn\n"
        "C1,5,DSL,No,Month-to-month,abc,100,Yes\n"
    ).encode("utf-8")
    r_num = validate_and_prepare(bad_num_csv)
    assert not r_num.is_valid
    assert any("monthlycharges" in e.lower() for e in r_num.errors)

    bad_churn_csv = (
        "customerID,tenure,InternetService,TechSupport,Contract,MonthlyCharges,TotalCharges,Churn\n"
        "C1,5,DSL,No,Month-to-month,50,100,Maybe\n"
    ).encode("utf-8")
    r_churn = validate_and_prepare(bad_churn_csv)
    assert not r_churn.is_valid
    assert any("churn" in e.lower() for e in r_churn.errors)

    r_enc = validate_and_prepare(b"\xff\xfe\x00\x00")
    assert not r_enc.is_valid
    assert r_enc.errors


def test_edge_cases_no_churn_single_category_and_few_rows():
    csv_bytes = (
        "customerID,tenure,InternetService,TechSupport,Contract,MonthlyCharges,TotalCharges,Churn\n"
        "C1,0,DSL,No,Month-to-month,40,,No\n"
        "C2,3,DSL,Yes,Month-to-month,45,135,No\n"
        "C3,6,DSL,No,Month-to-month,50,300,No\n"
        "C4,10,DSL,Yes,Month-to-month,55,550,No\n"
        "C5,15,DSL,No,Month-to-month,60,900,No\n"
        "C6,20,DSL,Yes,Month-to-month,65,1300,No\n"
        "C7,30,DSL,No,Month-to-month,70,2100,No\n"
        "C8,40,DSL,Yes,Month-to-month,75,3000,No\n"
    ).encode("utf-8")

    report = validate_and_prepare(csv_bytes)
    assert report.is_valid
    assert len(report.df) == 8
    assert any("TotalCharges" in w for w in report.warnings)

    baseline = compute_baseline(report.df)
    assert baseline["churned_customers"] == 0
    assert baseline["snapshot_churn_pct"] == 0.0
    assert baseline["churned_monthly_charges_inr"] == 0.0

    stat = run_association_test(report.df, "Contract", "Contract x Churn")
    assert stat["test_used"] == "Not applicable"

    ranked, priority, reason = rank_segments_and_select_priority(report.df)
    assert not ranked.empty
    assert priority is None
    assert "0 churned" in reason.lower()


def test_few_rows_with_churn_no_qualifying_priority_segment():
    csv_bytes = (
        "customerID,tenure,InternetService,TechSupport,Contract,MonthlyCharges,TotalCharges,Churn\n"
        "C1,2,Fiber optic,No,Month-to-month,80,160,Yes\n"
        "C2,4,Fiber optic,No,Month-to-month,85,340,Yes\n"
        "C3,5,Fiber optic,Yes,Month-to-month,90,450,No\n"
        "C4,8,DSL,Yes,One year,50,400,No\n"
        "C5,10,No,No internet service,Two year,20,200,No\n"
        "C6,11,No,No internet service,Two year,22,242,No\n"
    ).encode("utf-8")

    report = validate_and_prepare(csv_bytes)
    assert report.is_valid
    _, priority, reason = rank_segments_and_select_priority(report.df, min_segment_size=30)
    assert priority is None
    assert "at least 30 customers" in reason

    inet_mtm = report.df[(report.df["InternetService"] != "No") & (report.df["Contract"] == "Month-to-month")]
    stat = run_association_test(inet_mtm, "TechSupport", "Small 2x2")
    assert "Fisher" in stat["test_used"]


def test_scenario_and_reports_have_inr_and_no_dollar_signs():
    scen = compute_retention_scenario(churned_customers=100, churned_monthly_charges_inr=95000.0, retain_pct=10)
    assert scen["retained_accounts"] == 10.0
    assert scen["monthly_charges_protected_inr"] == 9500.0
    assert scen["annualized_charges_protected_inr"] == 114000.0

    report = validate_and_prepare(SAMPLE_CSV.read_bytes())
    baseline = compute_baseline(report.df)
    _, tech_gap, _ = compute_techsupport_comparison(report.df)
    ranked, priority, reason = rank_segments_and_select_priority(report.df)

    md = generate_markdown_summary(
        report.df, baseline, ranked, priority, reason, tech_gap, scen, "All rows"
    )
    mgr = generate_manager_summary(baseline, priority, reason, tech_gap, scen)

    for text in (md, mgr):
        assert "₹" in text
        assert "$" not in text
        assert "USD" not in text
    assert "not an expected 60–90 day baseline churn rate" in md
    assert "₹1.32 crore" in mgr
