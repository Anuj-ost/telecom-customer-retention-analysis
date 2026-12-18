-- 02_tech_support_by_contract.sql
-- TechSupport adoption vs. churn within each contract type,
-- restricted to customers with internet service (InternetService <> 'No').
-- Preserves 'No internet service' exclusion explicitly so non-internet customers
-- are never conflated with internet customers lacking TechSupport.

SELECT
    Contract,
    TechSupport,
    COUNT(*) AS customers,
    SUM(CASE WHEN Churn = 'Yes' THEN 1 ELSE 0 END) AS churned_customers,
    ROUND(
        100.0 * SUM(CASE WHEN Churn = 'Yes' THEN 1 ELSE 0 END)
        / NULLIF(COUNT(*), 0),
        2
    ) AS churn_rate_pct,
    ROUND(SUM(CASE WHEN Churn = 'Yes' THEN MonthlyCharges_INR ELSE 0 END), 2) AS churned_monthly_charges_inr
FROM customers
WHERE InternetService <> 'No'
  AND TechSupport IN ('Yes', 'No')
GROUP BY Contract, TechSupport
ORDER BY Contract, churn_rate_pct DESC;
