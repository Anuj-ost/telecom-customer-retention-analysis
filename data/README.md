# Dataset Documentation

## File & Source Attribution

- **Dataset name:** IBM Telco Customer Churn (`Telco-Customer-Churn.csv`, originally distributed as `WA_Fn-UseC_-Telco-Customer-Churn.csv`).
- **Original source link:** [IBM/telco-customer-churn-on-icp4d](https://github.com/IBM/telco-customer-churn-on-icp4d/blob/master/data/Telco-Customer-Churn.csv)
- **License / terms:** Provided in IBM's `telco-customer-churn-on-icp4d` repository under the **Apache License 2.0**, which permits redistribution and educational/analytical use with attribution. The file is kept unmodified in `data/Telco-Customer-Churn.csv` so the app's **Try sample data** button works directly from the repository.
- **Dimensions:** 7,043 customer records × 21 columns.

## Scope & Currency Interpretation

- **Static snapshot:** Each row is one customer's status at a single point in time, not a multi-month event timeline. `Churn` (`Yes`/`No`) indicates customers marked as having left within the last month in the snapshot.
- **Original currency & rupee conversion:** In the source CSV, `MonthlyCharges` and `TotalCharges` are recorded in **US dollars**. Across all code, SQL, charts, and reports, charges are converted into **Indian Rupees (₹)** using one fixed assumed rate of **₹95 per US dollar** (`USD_TO_INR = 95` in `app/config.py`). Because this is a fixed multiplier, **all rupee figures are illustrative and are not real Indian telecom prices**. Customer counts, churn percentages, and segment rankings do not change with the conversion rate.
- **Blank `TotalCharges`:** 11 rows with `tenure = 0` (`Churn = No`) have blank strings in `TotalCharges`. Code coerces these safely to `NaN` with `errors="coerce"` and retains all 11 rows without silent dropping or filling in.
- **`No internet service`:** Add-on columns (`TechSupport`, `OnlineSecurity`, etc.) contain `No internet service` (`1,526` rows) separately from `No`, so non-internet accounts are never mixed into internet add-on churn rates.
- **`SeniorCitizen`:** Encoded as `0` (`5,901`) and `1` (`1,142`), preserved numerically alongside a readable display label.

## Columns (21 Fields)

| Column | Description |
|---|---|
| `customerID` | Unique customer identifier |
| `gender` | `Female` / `Male` |
| `SeniorCitizen` | `1` if senior citizen, `0` otherwise |
| `Partner` | Has a partner (`Yes` / `No`) |
| `Dependents` | Has dependents (`Yes` / `No`) |
| `tenure` | Months the customer has stayed (`0`–`72`) |
| `PhoneService` | Has phone service (`Yes` / `No`) |
| `MultipleLines` | `Yes`, `No`, or `No phone service` |
| `InternetService` | `DSL`, `Fiber optic`, or `No` |
| `OnlineSecurity`, `OnlineBackup`, `DeviceProtection`, `TechSupport`, `StreamingTV`, `StreamingMovies` | `Yes`, `No`, or `No internet service` |
| `Contract` | `Month-to-month`, `One year`, or `Two year` |
| `PaperlessBilling` | `Yes` / `No` |
| `PaymentMethod` | `Electronic check`, `Mailed check`, `Bank transfer (automatic)`, `Credit card (automatic)` |
| `MonthlyCharges` | Source monthly charge (converted to `MonthlyCharges_INR` at ₹95/dollar) |
| `TotalCharges` | Source cumulative charge; blank for 11 `tenure = 0` rows (converted to `TotalCharges_INR`) |
| `Churn` | `Yes` or `No` |
