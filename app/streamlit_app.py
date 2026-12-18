"""Streamlit upload-and-analyse web application for telecom customer retention (in INR)."""

from __future__ import annotations

from pathlib import Path
import sys

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.analysis import (  # noqa: E402
    CONTRACT_ORDER,
    MIN_PRIORITY_SEGMENT_SIZE,
    REQUIRED_COLUMNS,
    TENURE_ORDER,
    build_blank_template_csv,
    compute_baseline,
    compute_retention_scenario,
    compute_techsupport_comparison,
    generate_manager_summary,
    generate_markdown_summary,
    rank_segments_and_select_priority,
    run_association_test,
    summarize_by_group,
    validate_and_prepare,
)
from app.config import USD_TO_INR, format_inr, format_inr_short, format_inr_with_scale  # noqa: E402

SAMPLE_CSV_PATH = ROOT / "data" / "Telco-Customer-Churn.csv"

PALETTE = {
    "primary": "#1d4ed8",
    "danger": "#dc2626",
    "amber": "#d97706",
    "success": "#059669",
    "slate": "#64748b",
    "sky": "#0ea5e9",
}

st.set_page_config(
    page_title="Telecom Customer Retention Analyser",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
      .block-container { padding-top: 1.5rem; padding-bottom: 2.5rem; }
      div[data-testid="stMetric"] {
        background-color: #f8fafc;
        border: 1px solid #e2e8f0;
        border-top: 4px solid #1d4ed8;
        padding: 12px 16px;
        border-radius: 10px;
      }
      .scope-banner {
        background: #eff6ff;
        border-left: 4px solid #1d4ed8;
        padding: 10px 14px;
        border-radius: 6px;
        margin-bottom: 14px;
        font-size: 0.92rem;
      }
      .priority-box {
        background: #fef2f2;
        border: 1px solid #fecaca;
        border-left: 5px solid #dc2626;
        padding: 14px 18px;
        border-radius: 10px;
        margin-bottom: 16px;
      }
      .scenario-box {
        background: #fffbeb;
        border: 1px solid #fde68a;
        border-left: 5px solid #d97706;
        padding: 14px 18px;
        border-radius: 10px;
        margin-top: 8px;
      }
      .stat-explain {
        background: #f8fafc;
        border: 1px solid #e2e8f0;
        border-radius: 8px;
        padding: 10px 14px;
        margin: 6px 0 12px;
        font-size: 0.88rem;
      }
    </style>
    """,
    unsafe_allow_html=True,
)


def _ordered_categories(series: pd.Series, preferred: list[str]) -> list[str]:
    present = list(series.dropna().unique())
    ordered = [x for x in preferred if x in present]
    extras = sorted([x for x in present if x not in ordered])
    return ordered + extras


def _init_state() -> None:
    if "data_source_mode" not in st.session_state:
        st.session_state["data_source_mode"] = None
    if "data_source_label" not in st.session_state:
        st.session_state["data_source_label"] = ""
    if "raw_bytes" not in st.session_state:
        st.session_state["raw_bytes"] = None
    if "upload_token" not in st.session_state:
        st.session_state["upload_token"] = None
    if "uploader_nonce" not in st.session_state:
        st.session_state["uploader_nonce"] = 0


def _reset_to_start() -> None:
    st.session_state["data_source_mode"] = None
    st.session_state["data_source_label"] = ""
    st.session_state["raw_bytes"] = None
    st.session_state["upload_token"] = None
    st.session_state["uploader_nonce"] = st.session_state.get("uploader_nonce", 0) + 1


def render_start_screen() -> None:
    st.title("Telecom Customer Retention & Monthly Charge Analyser")
    st.markdown(
        f"""
        Upload a customer-level telecom CSV snapshot (or load the built-in sample dataset) to measure
        **snapshot churn proportions**, view **monthly-charge exposure in Indian Rupees (₹)**, run plain-English
        statistical checks, and pick one priority segment to test next.

        - **Privacy & memory:** Uploaded files (up to 25 MB) are processed **in memory only** and are never saved to disk or sent anywhere.
        - **Currency assumption:** The source dataset records charges in US dollars and is converted to **₹** at an assumed rate of **₹{USD_TO_INR:g} per dollar** (adjustable in the sidebar after loading) for illustration.
        - **Analytical scope:** Results describe snapshot associations and charge exposure — not causal proof, time trends, or real profit.
        """
    )

    col1, col2 = st.columns([2, 1], gap="large")
    with col1:
        uploaded = st.file_uploader(
            "Upload your telecom customer CSV",
            type=["csv"],
            key=f"start_uploader_{st.session_state['uploader_nonce']}",
            help="Must contain all required columns. Processed strictly in memory.",
        )
        if uploaded is not None:
            raw = uploaded.getvalue()
            st.session_state["data_source_mode"] = "upload"
            st.session_state["data_source_label"] = uploaded.name
            st.session_state["raw_bytes"] = raw
            st.session_state["upload_token"] = f"upload:{uploaded.name}:{len(raw)}"
            st.rerun()

    with col2:
        st.subheader("Quick Start")
        if st.button("Try sample data", type="primary", use_container_width=True):
            if SAMPLE_CSV_PATH.exists():
                raw = SAMPLE_CSV_PATH.read_bytes()
                st.session_state["data_source_mode"] = "sample"
                st.session_state["data_source_label"] = "Sample: Telco-Customer-Churn.csv"
                st.session_state["raw_bytes"] = raw
                st.session_state["upload_token"] = "sample"
                st.rerun()
            else:
                st.error(f"Sample file not found at {SAMPLE_CSV_PATH}.")

        st.download_button(
            label="Download blank CSV template",
            data=build_blank_template_csv(),
            file_name="telco_churn_template.csv",
            mime="text/csv",
            use_container_width=True,
        )

    with st.expander("Required CSV columns and expected values"):
        st.markdown(
            "Your CSV must include these **"
            + str(len(REQUIRED_COLUMNS))
            + " required columns** (extra Telco columns such as `gender` or `OnlineSecurity` are supported automatically):"
        )
        st.code(", ".join(REQUIRED_COLUMNS), language="text")
        st.markdown(
            f"""
            - `tenure`: Non-negative numeric months with the company (`0`+ months).
            - `MonthlyCharges`: Non-negative numeric monthly charge (converted to ₹ at ₹{USD_TO_INR:g} per dollar by default).
            - `TotalCharges`: Cumulative charge (blank values are coerced safely and reported without silent dropping or filling in).
            - `Churn`: `Yes` or `No`.
            - `InternetService`: e.g. `DSL`, `Fiber optic`, `No`.
            - `TechSupport`: e.g. `Yes`, `No`, `No internet service` (kept separate from `No`).
            - `Contract`: e.g. `Month-to-month`, `One year`, `Two year`.
            """
        )


def render_bar_chart(
    df_sum: pd.DataFrame,
    x_col: str,
    title: str,
    x_title: str,
    color_seq: list[str] | None = None,
) -> go.Figure:
    labels = [
        f"{r.churn_rate_pct:.2f}%<br>({int(r.churned_customers):,}/{int(r.customers):,})"
        for r in df_sum.itertuples()
    ]
    fig = px.bar(
        df_sum,
        x=x_col,
        y="churn_rate_pct",
        text=labels,
        title=title,
        color=x_col,
        color_discrete_sequence=color_seq or [PALETTE["danger"], PALETTE["amber"], PALETTE["primary"], PALETTE["success"]],
        custom_data=["customers", "churned_customers", "ci_low_pct", "ci_high_pct", "churned_exposure_inr_display"],
    )
    fig.update_traces(
        textposition="outside",
        cliponaxis=False,
        hovertemplate=(
            "<b>%{x}</b><br>"
            "Snapshot churn: %{y:.2f}% (95% Wilson CI: %{customdata[2]:.2f}%–%{customdata[3]:.2f}%)<br>"
            "Churned / Total: %{customdata[1]:,} / %{customdata[0]:,}<br>"
            "Churned monthly charges: %{customdata[4]}<extra></extra>"
        ),
    )
    max_y = max(float(df_sum["churn_rate_pct"].max()) if not df_sum.empty else 10.0, 5.0)
    fig.update_layout(
        showlegend=False,
        yaxis_title="Snapshot Churn Proportion (%)",
        xaxis_title=x_title,
        yaxis_range=[0, max(max_y * 1.25, 12.0)],
        margin=dict(t=45, b=40, l=50, r=20),
        height=360,
    )
    return fig


def main() -> None:
    _init_state()

    if st.session_state["raw_bytes"] is None:
        render_start_screen()
        return

    with st.sidebar:
        st.header("Dataset, Currency & Filters")
        st.caption(f"Active source: **{st.session_state['data_source_label']}**")
        if st.button("Upload another file / Start over", use_container_width=True):
            _reset_to_start()
            st.rerun()

        uploaded_replace = st.file_uploader(
            "Or replace with a new CSV",
            type=["csv"],
            key=f"sidebar_uploader_{st.session_state['uploader_nonce']}",
        )
        if uploaded_replace is not None:
            new_raw = uploaded_replace.getvalue()
            new_token = f"upload:{uploaded_replace.name}:{len(new_raw)}"
            if new_token != st.session_state["upload_token"]:
                st.session_state["data_source_mode"] = "upload"
                st.session_state["data_source_label"] = uploaded_replace.name
                st.session_state["raw_bytes"] = new_raw
                st.session_state["upload_token"] = new_token
                st.rerun()

        st.divider()
        usd_to_inr = float(
            st.number_input(
                "USD → INR rate",
                min_value=1.0,
                max_value=1000.0,
                value=float(USD_TO_INR),
                step=1.0,
            )
        )
        st.caption("Source data is in USD, converted at this rate for illustration.")

    report = validate_and_prepare(st.session_state["raw_bytes"], usd_to_inr=usd_to_inr)

    if not report.is_valid or report.df is None:
        st.title("Telecom Customer Retention & Monthly Charge Analyser")
        st.error("The selected file could not be analysed due to data validation errors:")
        for err in report.errors:
            st.markdown(f"- {err}")
        if st.button("Return to Start Screen", type="primary"):
            _reset_to_start()
            st.rerun()
        return

    full_df = report.df

    with st.sidebar:
        st.divider()
        contract_opts = _ordered_categories(full_df["Contract"], CONTRACT_ORDER)
        tenure_opts = _ordered_categories(full_df["tenure_group"], TENURE_ORDER)
        inet_opts = _ordered_categories(full_df["InternetService"], ["Fiber optic", "DSL", "No"])

        sel_contracts = st.multiselect("Contract", options=contract_opts, default=contract_opts)
        sel_tenures = st.multiselect("Tenure group", options=tenure_opts, default=tenure_opts)
        sel_inets = st.multiselect("Internet service", options=inet_opts, default=inet_opts)

    filtered_df = full_df[
        full_df["Contract"].isin(sel_contracts)
        & full_df["tenure_group"].isin(sel_tenures)
        & full_df["InternetService"].isin(sel_inets)
    ].copy()

    st.title("Telecom Customer Retention & Monthly Charge Exposure")
    st.markdown(
        f"""
        <div class="scope-banner">
          <strong>Source:</strong> {st.session_state['data_source_label']} &bull;
          <strong>Showing:</strong> {len(filtered_df):,} of {len(full_df):,} customer records &bull;
          <strong>Rate:</strong> ₹{usd_to_inr:g} per dollar (illustrative; percentages &amp; rankings unchanged) &bull;
          <strong>Scope:</strong> Snapshot associations only, not causal proof or a forecast.
        </div>
        """,
        unsafe_allow_html=True,
    )

    if report.warnings:
        with st.expander(f"Data-quality notices ({len(report.warnings)})", expanded=True):
            for w in report.warnings:
                st.warning(w)

    if filtered_df.empty:
        st.warning("No customer records match the selected sidebar filters. Please broaden at least one filter.")
        return

    filter_desc = (
        f"Contract={sel_contracts}; Tenure={sel_tenures}; InternetService={sel_inets} "
        f"({len(filtered_df):,} of {len(full_df):,} rows)"
    )

    baseline = compute_baseline(filtered_df)
    tab_overview, tab_behaviour, tab_action = st.tabs(
        ["Overview", "Customer Behaviour", "Action Plan & Scenarios"]
    )

    # ------------------------------------------------------------------
    # TAB 1: OVERVIEW
    # ------------------------------------------------------------------
    with tab_overview:
        k1, k2, k3, k4, k5 = st.columns(5)
        k1.metric("Customers", f"{baseline['total_customers']:,}")
        k2.metric("Churned Customers", f"{baseline['churned_customers']:,}")
        k3.metric(
            "Snapshot Churn Proportion",
            f"{baseline['snapshot_churn_pct']:.2f}%",
            help=f"95% Wilson CI: {baseline['ci_low_pct']:.2f}%–{baseline['ci_high_pct']:.2f}%",
        )
        k4.metric(
            "Churned Monthly Charges",
            format_inr_short(baseline["churned_monthly_charges_inr"]),
            help=format_inr(baseline["churned_monthly_charges_inr"]),
        )
        k5.metric("Share of Monthly Charges", f"{baseline['churned_charge_share_pct']:.2f}%")

        st.markdown(
            f"""
            <div class="stat-explain">
              <strong>95% Wilson confidence interval:</strong> {baseline['ci_low_pct']:.2f}%–{baseline['ci_high_pct']:.2f}%
              &rarr; <em>Plain English: the true churn rate is likely somewhere in this range.</em><br>
              <strong>Monthly charges in view:</strong> {format_inr_with_scale(baseline['churned_monthly_charges_inr'])} churned out of {format_inr_with_scale(baseline['total_monthly_charges_inr'])} total per month.
            </div>
            """,
            unsafe_allow_html=True,
        )

        c_left, c_right = st.columns([1.2, 1], gap="large")
        with c_left:
            comp_df = pd.DataFrame(
                {
                    "Metric": [
                        "Snapshot Churn Proportion (% of customers)",
                        "Churned Monthly-Charge Share (% of ₹ charges)",
                    ],
                    "Percentage": [
                        baseline["snapshot_churn_pct"],
                        baseline["churned_charge_share_pct"],
                    ],
                    "Label": [
                        f"{baseline['snapshot_churn_pct']:.2f}% ({baseline['churned_customers']:,}/{baseline['total_customers']:,})",
                        f"{baseline['churned_charge_share_pct']:.2f}% ({format_inr_short(baseline['churned_monthly_charges_inr'])})",
                    ],
                }
            )
            fig_comp = px.bar(
                comp_df,
                x="Metric",
                y="Percentage",
                text="Label",
                color="Metric",
                color_discrete_sequence=[PALETTE["primary"], PALETTE["danger"]],
                title="Snapshot Churn Proportion vs. Churned Monthly-Charge Share",
            )
            fig_comp.update_traces(textposition="outside", cliponaxis=False)
            max_comp = max(baseline["snapshot_churn_pct"], baseline["churned_charge_share_pct"], 10.0)
            fig_comp.update_layout(
                showlegend=False,
                yaxis_title="Percentage (%)",
                xaxis_title="",
                yaxis_range=[0, max_comp * 1.28],
                height=360,
                margin=dict(t=45, b=40, l=50, r=20),
            )
            st.plotly_chart(fig_comp, use_container_width=True)

        with c_right:
            st.subheader("Data Quality Checks")
            st.dataframe(pd.DataFrame(report.quality_rows), use_container_width=True, hide_index=True)

            if baseline["churned_customers"] == 0:
                st.info(
                    f"None of the {baseline['total_customers']:,} customers in the current view are marked as churned "
                    "(0.00% snapshot churn proportion; ₹0 churned monthly-charge exposure)."
                )
            else:
                diff_pp = round(baseline["churned_charge_share_pct"] - baseline["snapshot_churn_pct"], 2)
                st.info(
                    f"In this snapshot of **{baseline['total_customers']:,}** customers, "
                    f"**{baseline['churned_customers']:,} ({baseline['snapshot_churn_pct']:.2f}%)** are marked churned, "
                    f"accounting for **{format_inr_with_scale(baseline['churned_monthly_charges_inr'])}** per month "
                    f"(**{baseline['churned_charge_share_pct']:.2f}%** of total monthly charges, "
                    f"**{diff_pp:+.2f} percentage points** relative to headcount share; "
                    f"churned mean **{format_inr(baseline['mean_mc_churned_inr'])}** vs. retained **{format_inr(baseline['mean_mc_retained_inr'])}**)."
                )

    # ------------------------------------------------------------------
    # TAB 2: CUSTOMER BEHAVIOUR
    # ------------------------------------------------------------------
    with tab_behaviour:
        st.subheader("Single-Variable Breakdown (Counts, Proportions & 95% Wilson CIs)")
        st.caption(
            "Plain-English note: each 95% Wilson interval (`ci_low_pct`–`ci_high_pct`) shows the range where the true churn rate likely sits. Groups with `< 30` customers are flagged (`small_group_flag = True`) because small groups have wider uncertainty."
        )

        contract_sum = summarize_by_group(filtered_df, ["Contract"], baseline["churned_monthly_charges_inr"])
        contract_sum["_ord"] = contract_sum["Contract"].map({k: i for i, k in enumerate(_ordered_categories(filtered_df["Contract"], CONTRACT_ORDER))})
        contract_sum = contract_sum.sort_values("_ord").drop(columns="_ord")

        tenure_sum = summarize_by_group(filtered_df, ["tenure_group"], baseline["churned_monthly_charges_inr"])
        tenure_sum["_ord"] = tenure_sum["tenure_group"].map({k: i for i, k in enumerate(_ordered_categories(filtered_df["tenure_group"], TENURE_ORDER))})
        tenure_sum = tenure_sum.sort_values("_ord").drop(columns="_ord")

        inet_sum = summarize_by_group(filtered_df, ["InternetService"], baseline["churned_monthly_charges_inr"]).sort_values("churn_rate_pct", ascending=False)

        col_a, col_b, col_c = st.columns(3)
        with col_a:
            st.plotly_chart(
                render_bar_chart(contract_sum, "Contract", "Churn by Contract Type", "Contract"),
                use_container_width=True,
            )
            st.dataframe(contract_sum, use_container_width=True, hide_index=True)
        with col_b:
            st.plotly_chart(
                render_bar_chart(tenure_sum, "tenure_group", "Churn by Tenure Group", "Tenure Group"),
                use_container_width=True,
            )
            st.dataframe(tenure_sum, use_container_width=True, hide_index=True)
        with col_c:
            st.plotly_chart(
                render_bar_chart(inet_sum, "InternetService", "Churn by Internet Service", "Internet Service"),
                use_container_width=True,
            )
            st.dataframe(inet_sum, use_container_width=True, hide_index=True)

        st.divider()
        st.subheader("Contract × Tenure Matrix")
        ct_sum = summarize_by_group(filtered_df, ["Contract", "tenure_group"], baseline["churned_monthly_charges_inr"])
        c_ord = _ordered_categories(filtered_df["Contract"], CONTRACT_ORDER)
        t_ord = _ordered_categories(filtered_df["tenure_group"], TENURE_ORDER)

        rate_piv = ct_sum.pivot(index="Contract", columns="tenure_group", values="churn_rate_pct").reindex(index=c_ord, columns=t_ord)
        cnt_piv = ct_sum.pivot(index="Contract", columns="tenure_group", values="customers").reindex(index=c_ord, columns=t_ord)
        ch_piv = ct_sum.pivot(index="Contract", columns="tenure_group", values="churned_customers").reindex(index=c_ord, columns=t_ord)

        text_matrix = []
        for c_name in rate_piv.index:
            row_txt = []
            for t_name in rate_piv.columns:
                r_val = rate_piv.loc[c_name, t_name]
                n_val = cnt_piv.loc[c_name, t_name]
                ch_val = ch_piv.loc[c_name, t_name]
                if pd.isna(r_val) or pd.isna(n_val):
                    row_txt.append("No data")
                else:
                    row_txt.append(f"{r_val:.1f}%<br>({int(ch_val):,}/{int(n_val):,})")
            text_matrix.append(row_txt)

        fig_hm = go.Figure(
            data=go.Heatmap(
                z=rate_piv.values,
                x=list(rate_piv.columns),
                y=list(rate_piv.index),
                text=text_matrix,
                texttemplate="%{text}",
                colorscale="YlOrRd",
                reversescale=True,
                zmin=0,
                zmax=max(float(ct_sum["churn_rate_pct"].max()) if not ct_sum.empty else 50.0, 10.0),
                hovertemplate="<b>%{y} × %{x}</b><br>Churn rate: %{z:.2f}%<extra></extra>",
            )
        )
        fig_hm.update_layout(
            title="Contract × Tenure Churn Rate (%) and Churned / Total Counts",
            xaxis_title="Tenure Group",
            yaxis_title="Contract Type",
            height=340,
            margin=dict(t=45, b=40, l=120, r=20),
        )
        st.plotly_chart(fig_hm, use_container_width=True)

        st.divider()
        st.subheader("TechSupport × Contract (Internet Customers Only)")
        tech_long, tech_gap, excluded_no_inet = compute_techsupport_comparison(filtered_df)
        st.caption(
            f"Restricted to customers with internet service (`InternetService != 'No'`, keeping `No internet service` separate from `No`). "
            f"Excluded **{excluded_no_inet:,}** non-internet record(s) from this comparison."
        )

        if tech_long.empty:
            st.info("No internet customer records with TechSupport ('Yes'/'No') exist in the current filtered view.")
        else:
            t_left, t_right = st.columns([1.1, 1], gap="large")
            with t_left:
                ts_labels = [
                    f"{r.churn_rate_pct:.1f}%<br>({int(r.churned_customers):,}/{int(r.customers):,})"
                    for r in tech_long.itertuples()
                ]
                fig_ts = px.bar(
                    tech_long,
                    x="Contract",
                    y="churn_rate_pct",
                    color="TechSupport",
                    barmode="group",
                    text=ts_labels,
                    category_orders={"Contract": c_ord, "TechSupport": ["No", "Yes"]},
                    color_discrete_map={"No": PALETTE["danger"], "Yes": PALETTE["sky"]},
                    title="Churn Rate by TechSupport Within Contract Type",
                )
                fig_ts.update_traces(textposition="outside", cliponaxis=False)
                max_ts = max(float(tech_long["churn_rate_pct"].max()), 10.0)
                fig_ts.update_layout(
                    yaxis_title="Snapshot Churn Proportion (%)",
                    yaxis_range=[0, max_ts * 1.28],
                    height=360,
                    margin=dict(t=45, b=40, l=50, r=20),
                )
                st.plotly_chart(fig_ts, use_container_width=True)

            with t_right:
                st.markdown("**Percentage-Point Gap & Relative Difference by Contract**")
                st.dataframe(tech_gap, use_container_width=True, hide_index=True)
                valid_gaps = tech_gap[tech_gap["pp_gap"].notna()]
                if not valid_gaps.empty:
                    top_pp_row = valid_gaps.iloc[0]
                    st.info(
                        f"In percentage points, the TechSupport gap is largest for **{top_pp_row['Contract']}** "
                        f"(**{top_pp_row['pp_gap']:.2f} pp**). Relative reductions (`rel_reduction_pct`) and ratios (`relative_ratio`) are shown for every contract above."
                    )

        st.divider()
        st.subheader("Statistical Association Checks (Explained in Plain Language)")
        st.markdown(
            """
            <div class="stat-explain">
              <strong>p-value (chi-square / Fisher's exact):</strong> A very small p-value (&lt; 0.05) means the difference is unlikely to be just chance — it still does <em>not</em> prove cause and effect.<br>
              <strong>Minimum expected cell count:</strong> Checks whether every cell has at least 5 expected customers so chi-square is reliable; small 2&times;2 tables automatically switch to Fisher's exact test.<br>
              <strong>Cram&eacute;r's V (0 to 1):</strong> Shows how strong the link is, from 0 (no link) to 1 (very strong).
            </div>
            """,
            unsafe_allow_html=True,
        )
        inet_only = filtered_df[(filtered_df["InternetService"] != "No") & (filtered_df["TechSupport"].isin(["Yes", "No"]))]
        stat_tests = [
            run_association_test(filtered_df, "Contract", "Contract × Churn"),
            run_association_test(filtered_df, "tenure_group", "Tenure Group × Churn"),
            run_association_test(filtered_df, "InternetService", "InternetService × Churn"),
            run_association_test(inet_only, "TechSupport", "TechSupport × Churn (Internet customers only)"),
        ]
        for c_name in c_ord:
            sub_c = inet_only[inet_only["Contract"] == c_name]
            stat_tests.append(
                run_association_test(sub_c, "TechSupport", f"TechSupport × Churn (Internet, Contract={c_name})")
            )
        st.dataframe(pd.DataFrame(stat_tests), use_container_width=True, hide_index=True)

    # ------------------------------------------------------------------
    # TAB 3: ACTION PLAN & SCENARIOS
    # ------------------------------------------------------------------
    with tab_action:
        ranked, priority, priority_reason = rank_segments_and_select_priority(
            filtered_df, min_segment_size=MIN_PRIORITY_SEGMENT_SIZE
        )

        st.subheader("Priority Segment Selection")
        st.caption(
            f"Selection rule: segment with the **largest churned monthly charges (₹)** among "
            f"`Contract × tenure_group` groups with at least **{MIN_PRIORITY_SEGMENT_SIZE} customers**."
        )

        if priority is None:
            st.warning(priority_reason)
        else:
            st.markdown(
                f"""
                <div class="priority-box">
                  <h4 style="margin:0 0 6px 0; color:#991b1b;">
                    Priority Segment: {priority['Contract']} &times; {priority['tenure_group']}
                  </h4>
                  <p style="margin:0;">{priority_reason}</p>
                </div>
                """,
                unsafe_allow_html=True,
            )

        a_left, a_right = st.columns([1.15, 1], gap="large")
        with a_left:
            st.subheader("Ranked Segments (Contract × Tenure)")
            st.dataframe(ranked, use_container_width=True, hide_index=True)
        with a_right:
            if not ranked.empty:
                plot_ranked = ranked.copy()
                plot_ranked["Segment"] = plot_ranked["Contract"] + " (" + plot_ranked["tenure_group"] + ")"
                plot_ranked = plot_ranked.sort_values("churned_monthly_charges_inr", ascending=True)
                bar_colors = [
                    PALETTE["danger"]
                    if priority is not None
                    and r.Contract == priority["Contract"]
                    and r.tenure_group == priority["tenure_group"]
                    else PALETTE["slate"]
                    for r in plot_ranked.itertuples()
                ]
                fig_exp = go.Figure(
                    go.Bar(
                        x=plot_ranked["churned_monthly_charges_inr"],
                        y=plot_ranked["Segment"],
                        orientation="h",
                        marker_color=bar_colors,
                        text=[
                            f"{format_inr_short(v)} ({s:.1f}%)"
                            for v, s in zip(
                                plot_ranked["churned_monthly_charges_inr"],
                                plot_ranked["share_of_churned_exposure_pct"],
                            )
                        ],
                        textposition="outside",
                        cliponaxis=False,
                    )
                )
                max_x = max(float(plot_ranked["churned_monthly_charges_inr"].max()), 1000.0)
                fig_exp.update_layout(
                    title="Churned Monthly-Charge Exposure by Segment (₹)",
                    xaxis_title="Churned Monthly Charges (₹)",
                    xaxis_range=[0, max_x * 1.35],
                    height=380,
                    margin=dict(t=45, b=40, l=180, r=40),
                )
                st.plotly_chart(fig_exp, use_container_width=True)

        st.divider()
        st.subheader("Proposed Controlled Retention Experiment")
        if priority is None:
            st.info("Select a filter subset with at least one qualifying segment (>= 30 customers and > ₹0 churned exposure) to populate a target segment for the pilot.")
        else:
            e1, e2, e3 = st.columns(3)
            with e1:
                st.markdown(
                    f"""
                    **Target group (active customers)**  
                    Active `{priority['Contract']}` customers in `{priority['tenure_group']}` tenure.  
                    *Important:* **{priority['churn_rate_pct']:.2f}%** is a **snapshot churn proportion**, not an expected 60–90 day churn rate for active customers.
                    """
                )
            with e2:
                st.markdown(
                    """
                    **One intervention vs. control**  
                    - **Treatment:** Proactive 30-day onboarding check-in paired with a complimentary 90-day TechSupport / priority support bundle.  
                    - **Control:** Business-as-usual experience (random assignment).
                    """
                )
            with e3:
                st.markdown(
                    """
                    **Pilot sizing & guardrails**  
                    Sizing requires the historical **60-/90-day baseline churn rate** for active accounts in this segment, **monthly eligible volume**, target **MDE**, power/α, and finance contribution-margin inputs (gross charges ≠ profit).
                    """
                )

        st.divider()
        st.subheader("Illustrative Retention Scenario (Not a Prediction)")
        retain_pct = st.select_slider(
            "What if we retain 5%, 10%, or 20% of churn-associated customers?",
            options=[5, 10, 20],
            value=10,
        )

        overall_scen = compute_retention_scenario(
            baseline["churned_customers"], baseline["churned_monthly_charges_inr"], retain_pct
        )
        st.markdown(
            """
            <div class="scenario-box">
              <strong>Scenario Disclaimer:</strong> This arithmetic sensitivity check is an <em>illustrative scenario, not a forecast or causal guarantee</em>.
              It scales observed snapshot monthly-charge exposure (₹) rather than net profit or contribution margin.
            </div>
            """,
            unsafe_allow_html=True,
        )

        sc_cols = st.columns(2)
        with sc_cols[0]:
            st.markdown("**Across Current Filtered View**")
            st.metric("Hypothetical Retained Accounts", f"{overall_scen['retained_accounts']:,.1f}")
            st.metric(
                "Associated Monthly Charges (₹/month)",
                format_inr_short(overall_scen["monthly_charges_protected_inr"]),
                help=f"Exact: {format_inr(overall_scen['monthly_charges_protected_inr'])}/mo | 12-month gross charges: {format_inr_with_scale(overall_scen['annualized_charges_protected_inr'])}",
            )
        with sc_cols[1]:
            if priority is not None:
                prio_scen = compute_retention_scenario(
                    int(priority["churned_customers"]),
                    float(priority["churned_monthly_charges_inr"]),
                    retain_pct,
                )
                st.markdown(f"**Within Priority Segment ({priority['Contract']} × {priority['tenure_group']})**")
                st.metric("Hypothetical Retained Accounts", f"{prio_scen['retained_accounts']:,.1f}")
                st.metric(
                    "Associated Monthly Charges (₹/month)",
                    format_inr_short(prio_scen["monthly_charges_protected_inr"]),
                    help=f"Exact: {format_inr(prio_scen['monthly_charges_protected_inr'])}/mo | 12-month gross charges: {format_inr_with_scale(prio_scen['annualized_charges_protected_inr'])}",
                )
            else:
                st.info("No priority segment qualifies under the >= 30 customer rule in this selection.")

        st.divider()
        st.subheader("Manager Summary (Plain Language, No Jargon)")
        manager_md = generate_manager_summary(
            baseline=baseline,
            priority=priority,
            priority_reason=priority_reason,
            tech_gap=tech_gap,
            scenario=overall_scen,
            usd_to_inr=usd_to_inr,
            filter_description=filter_desc,
        )
        with st.container(border=True):
            st.markdown(manager_md)

        st.divider()
        st.subheader("Download Results & Reports")
        d1, d2, d3 = st.columns(3)
        with d1:
            st.download_button(
                label="Download ranked segment results (CSV)",
                data=ranked.to_csv(index=False),
                file_name="segment_exposure_results.csv",
                mime="text/csv",
                use_container_width=True,
            )
        with d2:
            st.download_button(
                label="Download manager summary (Markdown)",
                data=manager_md,
                file_name="manager_summary.md",
                mime="text/markdown",
                use_container_width=True,
            )
        with d3:
            md_report = generate_markdown_summary(
                df=filtered_df,
                baseline=baseline,
                ranked=ranked,
                priority=priority,
                priority_reason=priority_reason,
                tech_gap=tech_gap,
                scenario=overall_scen,
                filter_description=filter_desc,
                usd_to_inr=usd_to_inr,
            )
            st.download_button(
                label="Download full summary report (Markdown)",
                data=md_report,
                file_name="retention_analysis_summary.md",
                mime="text/markdown",
                use_container_width=True,
            )


if __name__ == "__main__":
    main()
