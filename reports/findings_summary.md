# Findings Summary & Retention Experiment Proposal

**Project:** Telecom Customer Retention & Monthly Charge Exposure Analysis  
**Primary Business Question:** *Which customer segment should the company investigate first to reduce churn and protect recurring monthly charges?*

---

## 1. Executive Baseline (Snapshot of 7,043 Customers)

- **Snapshot churn proportion:** **26.54%** (1,869 of 7,043 customers; 95% Wilson CI: **25.52%–27.58%** — meaning the true churn rate is likely in this range).
- **Total monthly charges:** **₹4,33,31,077 (₹4.33 crore)** per month.
- **Churned monthly-charge exposure:** **₹1,32,17,431 (₹1.32 crore)** per month.
- **Churned monthly-charge share:** **30.50%** — **3.96 percentage points higher** than the 26.54% customer churn proportion, reflecting higher average monthly charges among churned records (**₹7,072** vs. **₹5,820**).

> **Currency & scope note:** Original data is in US dollars, converted at one fixed assumed rate of **₹95 per US dollar** (`USD_TO_INR = 95` in `app/config.py`) for illustration. These rupee figures are not real Indian telecom prices, and percentages, counts, and rankings do not change with the rate. Findings describe snapshot associations, not causal proof or realized profit loss.

---

## 2. Data-Quality Findings

- **Duplicate IDs:** 0 duplicate `customerID` records across 7,043 rows.
- **`TotalCharges` blanks:** Converting `TotalCharges` with `pd.to_numeric(..., errors="coerce")` produced **11 missing values**, all belonging to `tenure = 0` accounts with `Churn = No`. They were retained for analyses not requiring `TotalCharges` rather than silently dropped or imputed.
- **`SeniorCitizen` coding:** Stored as `0` (`5,901`) and `1` (`1,142`); preserved with an explicit `SeniorCitizenLabel`.
- **Service add-on categories:** `No internet service` (`1,526` customers, 7.40% churn) was kept distinct from `No`. TechSupport and OnlineSecurity comparisons were restricted to customers with internet service (`n = 5,517`).

---

## 3. Key Analytical Findings

### Single-Variable Associations
- **Contract type** shows the strongest overall link with churn ($\chi^2 = 1184.60, df = 2, p = 5.86 \times 10^{-258}$, Cramér's $V = 0.4101$ — strong link, unlikely to be chance):
  - **Month-to-month:** 42.71% (1,655 / 3,875; 95% Wilson CI: 41.16%–44.27%; **₹1,14,80,475 [₹1.15 crore]** or **86.86%** of all churned exposure).
  - **One year:** 11.27% (166 / 1,473; ₹13,41,253 [₹13.41 lakh]).
  - **Two year:** 2.83% (48 / 1,695; ₹3,95,704 [₹3.96 lakh]).
- **Tenure group** ($\chi^2 = 799.61, df = 2, p = 2.33 \times 10^{-174}$, Cramér's $V = 0.3369$ — strong link):
  - **0–12 months:** 47.44% (1,037 / 2,186; ₹65,50,654 [₹65.51 lakh], 49.56% of exposure).
  - **13–24 months:** 28.71% (294 / 1,024; ₹21,92,757 [₹21.93 lakh]).
  - **25+ months:** 14.04% (538 / 3,833; ₹44,74,020 [₹44.74 lakh]).
- **Internet service** ($\chi^2 = 732.31, df = 2, p = 9.57 \times 10^{-160}$, Cramér's $V = 0.3225$): Fiber optic accounts show 41.89% churn (1,297 / 3,096; ₹1,08,58,505 [₹1.09 crore] or 82.15% of exposure) vs. DSL at 18.96% (459 / 2,421) and No internet at 7.40% (113 / 1,526).
- **Analyst-defined high-charge group** (top quartile $\ge$ ₹8,535.75/month): 32.75% churn (580 / 1,771; ₹54,79,928 [₹54.80 lakh]) vs. 24.45% (1,289 / 5,272) below threshold ($\chi^2 = 46.42, p = 9.54 \times 10^{-12}$, Cramér's $V = 0.0812$ — unlikely to be chance due to sample size, but a weak link overall).

### Combined Cross-Tab Insights
1. **Contract × Tenure:** Month-to-month contracts remain high-churn within every tenure band (stratified $\chi^2$: $V = 0.2545$ in 0–12m, $0.3222$ in 13–24m, $0.3327$ in 25+m; all $p < 10^{-23}$). A 5-band tenure sensitivity check (`0-6m`, `7-12m`, `13-24m`, `25-48m`, `49+m`) confirms the same monotonic contract pattern while flagging small cells (`< 30` threshold: Two-year 0–6m $n=29$).
2. **TechSupport × Contract (Internet customers only, $n = 5,517$):** In **percentage points**, the TechSupport gap is largest in **Month-to-month** accounts (**19.67 pp**: **50.37%** without TechSupport [1,350 / 2,680] vs. **30.70%** with TechSupport [206 / 671]; $\chi^2 = 82.71, p = 9.50 \times 10^{-20}, V = 0.1571$), compared with **1.13 pp** in One-year (**14.72%** [82 / 557] vs. **13.59%** [75 / 552], $p = 0.6485$) and **2.40 pp** in Two-year (**5.93%** [14 / 236] vs. **3.53%** [29 / 821], $p = 0.1449$). On a **relative** basis, churn with TechSupport is **39.05% lower** (1.64× higher without TechSupport) for Month-to-month, **7.71% lower** (1.08×) for One-year, and **40.46% lower** (1.68×) for Two-year—where the Two-year relative figure reflects small churn counts (14 vs. 29) on a non-significant 2.40 pp gap.

---

## 4. Segment Ranking & Final Recommendation

| Rank | Contract | Tenure Group | Customers | Churned | Churn Rate | 95% Wilson CI | Churned Monthly Charges (₹) | Share of Churned Exposure |
|---:|---|---|---:|---:|---:|---|---:|---:|
| **1** | **Month-to-month** | **0–12 months** | **1,994** | **1,024** | **51.35%** | **49.16%–53.54%** | **₹64,88,638 (₹64.89 lakh)** | **49.09%** |
| 2 | Month-to-month | 25+ months | 1,144 | 353 | 30.86% | 28.25%–33.59% | ₹29,03,708 (₹29.04 lakh) | 21.97% |
| 3 | Month-to-month | 13–24 months | 737 | 278 | 37.72% | 34.29%–41.27% | ₹20,88,129 (₹20.88 lakh) | 15.80% |
| 4 | One year | 25+ months | 1,152 | 137 | 11.89% | 10.15%–13.89% | ₹11,74,609 (₹11.75 lakh) | 8.89% |
| 5 | Two year | 25+ months | 1,537 | 48 | 3.12% | 2.36%–4.12% | ₹3,95,704 (₹3.96 lakh) | 2.99% |
| 6 | One year | 13–24 months | 197 | 16 | 8.12% | 5.06%–12.78% | ₹1,04,628 (₹1.05 lakh) | 0.79% |
| 7 | One year | 0–12 months | 124 | 13 | 10.48% | 6.23%–17.11% | ₹62,016 | 0.47% |
| 8 | Two year | 13–24 months | 90 | 0 | 0.00% | 0.00%–4.09% | ₹0 | 0.00% |
| 8 | Two year | 0–12 months | 68 | 0 | 0.00% | 0.00%–5.35% | ₹0 | 0.00% |

> **Recommendation:** Following the priority rule (largest churned monthly charges among groups with at least 30 customers), the first segment to investigate is **Month-to-month customers in their first 0–12 months of tenure**. It contains **1,994 customers**, has a snapshot churn proportion of **51.35%** (1,024 churned), and accounts for **₹64,88,638 (₹64.89 lakh)** in monthly-charge exposure (**49.09%** of all churned monthly charges). *(Within this segment, Fiber optic accounts represent 916 customers with 70.20% churn and ₹50,51,939 [₹50.52 lakh] exposure.)*

---

## 5. Proposed Retention Experiment (Future Test)

Because the snapshot contains no past intervention history, contribution margins, or offer costs, the next step is a controlled pilot rather than an immediate rollout:

1. **Eligible population:** Active `Month-to-month` customers with `0–12 months` tenure. *(Note: the observed **51.35%** figure is a **snapshot churn proportion**, not an expected 60–90 day churn rate for active customers.)*
2. **Random assignment (one intervention vs. control):**
   - **Treatment:** One intervention — a proactive 30-day onboarding check-in paired with a complimentary 90-day TechSupport / priority support bundle.
   - **Control:** Business-as-usual customer experience.
3. **Follow-up window & analysis:** Predefined **60-day or 90-day** observation window, analyzed on an **intention-to-treat** basis.
4. **Primary success metric:** Customer cancellation / churn proportion during the follow-up period.
5. **Guardrail metrics:** Incremental gross contribution margin, support/bundle delivery cost, customer complaint volume, and plan downgrade rate.
6. **Data needed to size the pilot:** Calculating the required sample size needs: (a) the historical **60- or 90-day baseline churn rate** for active Month-to-month customers in 0–12 months tenure, (b) the **monthly eligible active customer volume**, (c) the commercially meaningful **minimum detectable effect (MDE)**, and (d) target statistical power (e.g., 80%) and significance level ($\alpha = 0.05$).
7. **Offer-cost break-even logic & missing inputs:** Monthly charges are not profit. The maximum offer cost per targeted customer satisfies:
   $$\text{Max offer cost} \le (\text{incremental retention probability}) \times (\text{expected contribution margin over horizon}) - (\text{other incremental costs})$$
   Because contribution margin, expected retained-customer duration, and support delivery costs are absent from this dataset, a defensible offer budget **cannot be calculated from this dataset alone** and requires finance inputs before launch.
