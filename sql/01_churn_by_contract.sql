-- 01_churn_by_contract.sql
-- Snapshot churn proportion and monthly-charge exposure (INR) by contract type.
-- Note: Source charges were converted to MonthlyCharges_INR at the shared assumed rate (USD_TO_INR = 95).

SELECT
    Contract,
    COUNT(*) AS customers,
    SUM(CASE WHEN Churn = 'Yes' THEN 1 ELSE 0 END) AS churned_customers,
    ROUND(
        100.0 * SUM(CASE WHEN Churn = 'Yes' THEN 1 ELSE 0 END)
        / NULLIF(COUNT(*), 0),
        2
    ) AS churn_rate_pct,
    ROUND(SUM(MonthlyCharges_INR), 2) AS total_monthly_charges_inr,
    ROUND(SUM(CASE WHEN Churn = 'Yes' THEN MonthlyCharges_INR ELSE 0 END), 2) AS churned_monthly_charges_inr
FROM customers
GROUP BY Contract
ORDER BY churn_rate_pct DESC;
