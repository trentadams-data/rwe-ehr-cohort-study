/* =============================================================================
   05_cohort_attrition.sql
   Azure Synapse Serverless SQL (on-demand)  --  T-SQL
   -----------------------------------------------------------------------------
   Synthetic-data note: ALL data is 100% SYNTHETIC. No PHI, no real EHR.
   -----------------------------------------------------------------------------
   Purpose:
     Cohort attrition ("waterfall") -- one row per eligibility step with the
     patient count surviving that step. Mirrors the cohort logic in script 03.
     Use this to populate a CONSORT-style flow for the report / dashboard.
   Depends on: 02_create_raw_views.sql, 03_create_cohort_views.sql
   ============================================================================= */

WITH
-- Step 1: total source population (all distinct synthetic patients)
s1_population AS (
    SELECT COUNT(DISTINCT patient_id) AS n FROM dbo.raw_dim_patient
),
-- Step 2: adults (age_at_index >= 18)
s2_adults AS (
    SELECT COUNT(DISTINCT patient_id) AS n
    FROM dbo.raw_dim_patient
    WHERE age_at_index >= 18
),
-- Step 3: new T2DM diagnosis (has a T2DM dx date), adults only
s3_new_t2dm AS (
    SELECT COUNT(DISTINCT p.patient_id) AS n
    FROM dbo.raw_dim_patient p
    INNER JOIN dbo.cohort_dx_flags f ON f.patient_id = p.patient_id
    WHERE p.age_at_index >= 18
      AND f.t2dm_dx_date IS NOT NULL
),
-- Step 4: exclude Type 1 Diabetes
s4_exclude_t1dm AS (
    SELECT COUNT(DISTINCT p.patient_id) AS n
    FROM dbo.raw_dim_patient p
    INNER JOIN dbo.cohort_dx_flags f ON f.patient_id = p.patient_id
    WHERE p.age_at_index >= 18
      AND f.t2dm_dx_date IS NOT NULL
      AND f.has_t1dm = 0
),
-- Step 5: has an index diabetes med on/after dx (= rows in cohort_index)
s5_has_index_med AS (
    SELECT COUNT(DISTINCT patient_id) AS n FROM dbo.cohort_index
),
-- Step 6: new user (no GLP-1 in 365-day baseline) = final eligible cohort
s6_new_user_final AS (
    SELECT COUNT(DISTINCT patient_id) AS n FROM dbo.cohort_eligible
)
SELECT step_order, step_label, n_patients,
       -- patients dropped at this step vs. the previous step
       LAG(n_patients) OVER (ORDER BY step_order) - n_patients AS n_excluded
FROM (
    SELECT 1 AS step_order, 'Source population (all patients)'        AS step_label, n AS n_patients FROM s1_population
    UNION ALL SELECT 2, 'Adults (age >= 18)',                         n FROM s2_adults
    UNION ALL SELECT 3, 'New Type 2 Diabetes diagnosis',              n FROM s3_new_t2dm
    UNION ALL SELECT 4, 'Exclude Type 1 Diabetes',                    n FROM s4_exclude_t1dm
    UNION ALL SELECT 5, 'Has index diabetes medication (on/after dx)',n FROM s5_has_index_med
    UNION ALL SELECT 6, 'New user (no prior GLP-1) -- FINAL cohort',  n FROM s6_new_user_final
) AS waterfall
ORDER BY step_order;
