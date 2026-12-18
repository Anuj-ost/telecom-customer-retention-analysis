-- 03_segment_exposure_ranking.sql
-- CTE + window function query ranking Contract x tenure_group segments
-- by churned monthly-charge exposure (INR) and share of total churned exposure.

WITH segment_exposure AS (
    SELECT
        Contract,
        CASE
            WHEN tenure <= 12 THEN '0-12 months'
            WHEN tenure <= 24 THEN '13-24 months'
            ELSE '25+ months'
        END AS tenure_group,
        COUNT(*) AS customers,
        SUM(CASE WHEN Churn = 'Yes' THEN 1 ELSE 0 END) AS churned_customers,
        ROUND(SUM(CASE WHEN Churn = 'Yes' THEN MonthlyCharges_INR ELSE 0 END), 2) AS churned_monthly_charges_inr,
        ROUND(SUM(MonthlyCharges_INR), 2) AS total_monthly_charges_inr
    FROM customers
    GROUP BY
        Contract,
        CASE
            WHEN tenure <= 12 THEN '0-12 months'
            WHEN tenure <= 24 THEN '13-24 months'
            ELSE '25+ months'
        END
),
ranked AS (
    SELECT
        Contract,
        tenure_group,
        customers,
        churned_customers,
        ROUND(100.0 * churned_customers / NULLIF(customers, 0), 2) AS churn_rate_pct,
        churned_monthly_charges_inr,
        total_monthly_charges_inr,
        ROUND(100.0 * churned_monthly_charges_inr / NULLIF(total_monthly_charges_inr, 0), 2) AS within_segment_charge_share_pct,
        ROUND(
            100.0 * churned_monthly_charges_inr
            / NULLIF(SUM(churned_monthly_charges_inr) OVER (), 0),
            2
        ) AS share_of_total_churned_exposure_pct,
        RANK() OVER (ORDER BY churned_monthly_charges_inr DESC) AS exposure_rank
    FROM segment_exposure
)
SELECT *
FROM ranked
ORDER BY exposure_rank, churn_rate_pct DESC;
