# Telecom Customer Retention & Monthly Charge Exposure Analysis

Live app: [https://telecom-churn-analysisss.streamlit.app/](https://telecom-churn-analysisss.streamlit.app/)

This project identifies which telecom customers are most likely to leave, measures how much monthly billing is tied to churned accounts in Indian Rupees (₹), checks whether group differences are unlikely to be chance, and proposes one controlled pilot test. It ships as an upload-and-analyse Streamlit web app (`app/streamlit_app.py`), an offline 3-page Plotly dashboard (`dashboard/index.html`), SQLite queries, and a Jupyter notebook.  
Read the one-page non-technical overview in [reports/executive_summary.md](reports/executive_summary.md) or the beginner guide in [reports/simple_explanation.md](reports/simple_explanation.md).

---

## Business Problem

Which customer segment should the company investigate first to reduce cancellations and protect recurring monthly charges?

## Data & Currency Note

- **Dataset:** IBM Telco Customer Churn snapshot ([data/Telco-Customer-Churn.csv](data/Telco-Customer-Churn.csv), 7,043 rows × 21 columns). See [data/README.md](data/README.md) for license and schema details.
- **Snapshot scope:** Single point-in-time snapshot, not a time trend or cohort history. Results show **associations, not causal proof**.
- **Rupee conversion:** Source charges are in US dollars and converted at one fixed assumed rate of **₹95 per US dollar** (`USD_TO_INR = 95` in [app/config.py](app/config.py)) without modifying the CSV. Rupee totals are **illustrative** and are **not real Indian telecom prices**; percentages, counts, and rankings stay identical regardless of the rate.

## What Was Done

1. **Data checks:** Verified zero duplicate `customerID` rows, coerced blank `TotalCharges` safely (`11` rows at `tenure = 0`, kept without dropping or imputing), and kept `No internet service` separate from `No`.
2. **Baseline & segments:** Measured snapshot churn and monthly charges (₹) across contract type, tenure (`0–12`, `13–24`, `25+` months), internet type, `Contract × tenure`, and internet-only `TechSupport × Contract`.
3. **Plain-language statistics:**
   - **95% Wilson confidence intervals:** Give the likely range where the true churn rate sits.
   - **Chi-square tests (with Fisher's exact fallback if expected cell count < 5):** Check whether group differences are unlikely to be just chance.
   - **Cramér's V (0 to 1):** Measures how strong a link is, from 0 (none) to 1 (very strong).
4. **SQL cross-check & interactive tools:** Validated all groupings in SQLite ([sql/](sql/)), built an offline Plotly dashboard ([dashboard/index.html](dashboard/index.html)), and built a Streamlit app ([app/streamlit_app.py](app/streamlit_app.py)) with in-memory CSV uploads (up to 25 MB), sample data, filters, scenario slider (`5%`/`10%`/`20%`), Manager summary, and CSV/Markdown exports.

## Main Findings (at ₹95 per US dollar)

- **Overall snapshot:** **1,869 of 7,043** customers left (**26.54%**; 95% Wilson CI: **25.52%–27.58%**).
- **Churned monthly charges:** **₹1,32,17,431 (₹1.32 crore)** out of **₹4,33,31,077 (₹4.33 crore)** total monthly billing — **30.50%** of all monthly charges (+3.96 pp above headcount share; churned accounts average ₹7,072/mo vs. ₹5,820/mo retained).
- **#1 priority segment** *(largest churned monthly charges among groups with ≥ 30 customers)*: **Month-to-month × 0–12 months** — **1,994 customers**, **51.35%** churn (**1,024** churned; 95% Wilson CI: **49.16%–53.54%**), and **₹64,88,638 (₹64.89 lakh)** per month (**49.09%** of all churned monthly charges).
- **Key statistical links:**
  - **Contract × Churn:** Strong link ($p < 0.0001$, Cramér's $V = 0.4101$; Month-to-month 42.71% vs. One-year 11.27% and Two-year 2.83%) that persists inside every tenure band.
  - **TechSupport × Churn (internet only, $n = 5,517$):** Percentage-point gap is largest on **Month-to-month** plans (**19.67 pp**: 50.37% without vs. 30.70% with; $p < 0.0001, V = 0.1571$), vs. **1.13 pp** on One-year ($p = 0.6485$) and **2.40 pp** on Two-year ($p = 0.1449$). Relative reductions are **39.05% lower (1.64×)** for Month-to-month, **7.71% lower (1.08×)** for One-year, and **40.46% lower (1.68×)** for Two-year (14 vs. 29 churned over a non-significant 2.40 pp gap).

## Recommendation

Test **one controlled intervention** among active **Month-to-month (0–12 months)** customers over 60–90 days: randomly assign a proactive 30-day onboarding check-in paired with a complimentary 90-day TechSupport / priority support bundle against a business-as-usual control group.

- **Important:** **51.35%** is a snapshot proportion, not an expected 60–90 day cancellation rate for active accounts. Sizing the pilot requires the historical 60-/90-day baseline churn rate for active accounts in this segment, monthly eligible volume, minimum detectable effect, power/alpha, and finance profit-margin inputs (monthly charges are not profit).

## Dashboard Preview

| Page 1: Executive Overview | Page 2: Customer Behaviour | Page 3: Exposure & Action |
|---|---|---|
| ![Executive Overview](dashboard/dashboard_screenshots/page1_executive_overview.png) | ![Customer Behaviour](dashboard/dashboard_screenshots/page2_customer_behaviour.png) | ![Exposure and Action](dashboard/dashboard_screenshots/page3_exposure_and_action.png) |

## Running Locally & Deploying

- **Run the Streamlit app:**
  ```bash
  pip install -r requirements.txt
  streamlit run app/streamlit_app.py
  ```
  *(On Windows, you can also double-click `run_app.bat`.)*
- **Run tests & SQL validation:**
  ```bash
  pip install -r requirements-dev.txt
  pytest -v
  python scripts/run_sql_validation.py
  ```
- **Deploy on Streamlit Community Cloud:** Point the app to repository `telecom-customer-retention-analysis`, branch `main`, main file path `app/streamlit_app.py`, and Python `3.11`.

## Repository Structure

```text
.
├── .streamlit/config.toml     # Theme and 25 MB upload cap
├── app/
│   ├── config.py              # Shared USD_TO_INR = 95 rate and Indian ₹ formatting
│   ├── analysis.py            # Validation, metrics, stats, priority rule, reports
│   └── streamlit_app.py       # Upload-and-analyse Streamlit web app
├── data/
│   ├── README.md
│   └── Telco-Customer-Churn.csv
├── dashboard/
│   ├── index.html             # Self-contained offline Plotly dashboard
│   └── dashboard_screenshots/
├── notebooks/
│   └── 01_churn_analysis.ipynb
├── sql/                       # SQLite validation queries (Contract, TechSupport, CTE ranking)
├── scripts/                   # Reproducible dashboard, notebook, SQL & Playwright E2E scripts
├── tests/test_analysis.py     # Unit & edge-case tests
├── reports/
│   ├── executive_summary.md   # One-page non-technical manager summary
│   ├── simple_explanation.md  # Beginner guide to the project and files
│   ├── findings_summary.md
│   └── resume_bullets.md
├── LICENSE                    # MIT license + IBM Telco dataset notice
├── requirements.txt           # Slim app deployment dependencies
├── requirements-dev.txt       # Development, notebook, pytest & Playwright dependencies
└── run_app.bat
```
