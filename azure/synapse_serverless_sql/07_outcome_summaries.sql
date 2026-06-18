/* =============================================================================
   07_outcome_summaries.sql
   Azure Synapse Serverless SQL (on-demand)  --  T-SQL
   -----------------------------------------------------------------------------
   Synthetic-data note: ALL data is 100% SYNTHETIC. No PHI, no real EHR.
   -----------------------------------------------------------------------------
   Purpose:
     12-month outcome summaries BY exposure_group:
       - mean HbA1c change at 12m
       - % achieving HbA1c < 7
       - hospitalization rate, ED-visit rate
       - medication discontinuation rate (+ mean time-to-discontinuation)
       - follow-up / censoring context
     Joins the eligible cohort (03) to raw outcomes (02) so only study patients
     are summarized.
   Depends on: 02_create_raw_views.sql, 03_create_cohort_views.sql
   ============================================================================= */

WITH cohort_outcomes AS (
    SELECT
        e.exposure_group,
        o.hba1c_change_12m,
        o.achieved_hba1c_under_7,
        o.ed_visit_12m,
        o.hospitalization_12m,
        o.medication_discontinuation_12m,
        o.time_to_discontinuation_days,
        o.censoring_flag,
        o.lost_to_followup
    FROM dbo.cohort_eligible       AS e
    INNER JOIN dbo.raw_fact_outcome AS o
            ON o.patient_id = e.patient_id
)
SELECT
    exposure_group,
    COUNT(*)                                                          AS n_patients,
    -- glycemic outcomes
    AVG(hba1c_change_12m)                                             AS mean_hba1c_change_12m,
    STDEV(hba1c_change_12m)                                           AS sd_hba1c_change_12m,
    AVG(CAST(achieved_hba1c_under_7 AS FLOAT))                        AS prop_achieved_hba1c_under_7,
    -- utilization outcomes
    AVG(CAST(hospitalization_12m AS FLOAT))                           AS hospitalization_rate_12m,
    AVG(CAST(ed_visit_12m AS FLOAT))                                  AS ed_visit_rate_12m,
    -- treatment persistence
    AVG(CAST(medication_discontinuation_12m AS FLOAT))               AS discontinuation_rate_12m,
    AVG(CASE WHEN medication_discontinuation_12m = 1
             THEN CAST(time_to_discontinuation_days AS FLOAT) END)   AS mean_days_to_discontinuation,
    -- follow-up context
    AVG(CAST(lost_to_followup AS FLOAT))                              AS prop_lost_to_followup,
    AVG(CAST(censoring_flag AS FLOAT))                               AS prop_censored
FROM cohort_outcomes
GROUP BY exposure_group
ORDER BY exposure_group;
