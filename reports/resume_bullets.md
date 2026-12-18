# Resume Bullets

- Analysed 7,043 telecom customer records in Python (`pandas`, `SciPy`, `statsmodels`), uncovering a 26.54% snapshot churn proportion representing ₹1,32,17,431 (₹1.32 crore) in illustrative monthly-charge exposure (30.50% of total monthly charges at ₹95 per US dollar).
- Identified `Month-to-month × 0–12 months` tenure as the top retention priority (1,994 customers; 51.35% snapshot churn, 95% Wilson CI: 49.16%–53.54%), accounting for ₹64,88,638 (₹64.89 lakh; 49.09%) of all churned monthly charges.
- Isolated contract and service-add-on confounding via chi-square tests, Fisher's exact checks, and Cramér's V, showing TechSupport's percentage-point gap is largest in Month-to-month internet accounts (19.67 pp; 39.05% lower / 1.64×) vs. One-year (1.13 pp) and Two-year (2.40 pp, non-significant).
- Built and cross-validated a SQLite pipeline with CTE and window-function ranking queries against Python outputs, confirming 100% metric parity across all rupee segment-exposure tables.
- Built a self-service Streamlit upload-and-analyse web app (`app/streamlit_app.py`, `app/analysis.py`) and a 3-page offline Plotly HTML dashboard (`dashboard/index.html`) with in-memory CSV validation, plain-English stat explanations, 5%/10%/20% scenario modelling, Manager/Markdown/CSV exports, and automated `pytest` + Playwright browser tests.
