# Simple Guide to This Project (For Beginners)

If you are new to data analysis, this one-page guide explains what this project is doing and what every file in the folder is for.

---

## 1. What is "Churn" and Why Does It Matter?
- **Churn** simply means a customer leaving or cancelling their service.
- Keeping an existing customer is usually much cheaper than finding a new one.
- In this project, we look at a snapshot table of **7,043 telecom customers** to answer: *Which group of customers is leaving the most, how much monthly billing is at risk in Indian Rupees (₹), and what small test should we run first?*

*(Note: The original data is in US dollars. We multiply every dollar amount by a fixed assumed rate of **₹95 per dollar** so it is easier to read in rupees. Those rupee amounts are for illustration, not real Indian telecom plan prices.)*

---

## 2. What Happened in Plain Words
1. **Clean the data:** Checked for duplicate customers (`0` found) and blank numbers (`11` brand-new customers with `0` months of tenure had blank total bills, so we flagged them instead of deleting them).
2. **Count who left:** **1,869 of 7,043 customers (26.54%)** left, carrying **₹1,32,17,431 (₹1.32 crore)** in monthly bills (**30.50%** of all monthly billing).
3. **Find the biggest hotspot:** Customers on **Month-to-month contracts in their first 0–12 months** had **51.35%** leaving and accounted for **₹64,88,638 (₹64.89 lakh)** — nearly **half (49.09%)** of all lost monthly billing.
4. **Check if it could be luck:** Ran simple statistical checks (confidence intervals, chi-square, and Cramér's V) to make sure these patterns are real and not just random luck in the sample.
5. **Double-check with SQL & build interactive tools:** Confirmed the exact same numbers in an SQL database, built an offline visual dashboard, and built an interactive web app where you can upload any telecom CSV file.

---

## 3. What Each Folder & File Does

| File / Folder | What it does (in plain English) |
|---|---|
| `run_app.bat` | **Double-click this** on Windows to launch the interactive web app in your browser. |
| `app/config.py` | Stores the single conversion rate (`USD_TO_INR = 95`) and formats numbers in Indian ₹ (`₹1,32,17,431` / `₹1.32 crore`). |
| `app/analysis.py` | The "brain" of the web app: checks uploaded CSV files for mistakes, calculates all percentages and rupees, runs statistics, and writes reports. |
| `app/streamlit_app.py` | The web app screen itself (upload box, buttons, tabs, filters, slider, and download buttons). |
| `data/Telco-Customer-Churn.csv` | The raw customer table (7,043 rows). Never edited directly. |
| `notebooks/01_churn_analysis.ipynb` | A step-by-step Jupyter Notebook showing the full code, tables, charts, and plain-English explanations. |
| `sql/*.sql` | Three SQL queries that calculate the main tables directly from a SQLite database (`01` by contract, `02` tech support, `03` ranking segments). |
| `dashboard/index.html` | A self-contained 3-page interactive visual report you can open in any browser without internet. |
| `reports/executive_summary.md` | A one-page summary written for a non-technical manager. |
| `reports/findings_summary.md` | The full analytical findings and proposed pilot test. |
| `reports/interview_guide.md` | Practice pitch, plain-English stats guide, and 12 Q&As for interviews. |
| `tests/test_analysis.py` | Automated tests that verify all calculations and make sure bad CSV files don't crash the app. |

---

## 4. How to Run the Web App Yourself
1. Open the project folder and double-click **`run_app.bat`**.
2. Your browser will open the Start Screen.
3. Click **"Try sample data"** (to see the 7,043 customers) or **upload your own CSV** (use **"Download blank CSV template"** if you want to see the required columns).
4. Use the **sidebar** to adjust the `USD → INR rate` or filter by Contract, Tenure, and Internet Service, and explore the **Overview**, **Customer Behaviour**, and **Action Plan & Scenarios** tabs.
