/* =============================================================================
   03_create_cohort_views.sql
   Azure Synapse Serverless SQL (on-demand)  --  T-SQL
   -----------------------------------------------------------------------------
   Synthetic-data note: ALL data is 100% SYNTHETIC. No PHI, no real EHR.
   -----------------------------------------------------------------------------
   Purpose:
     Replicate the local cohort definition in Synapse using the raw views (02):
       Study population = adults newly diagnosed with Type 2 Diabetes (T2DM) who
       INITIATE diabetes pharmacotherapy, classified by index drug into
       exposure_group: 'GLP1_INITIATOR' vs 'NON_GLP1_INITIATOR', 12-month outcomes.

     Cohort logic implemented (mirrors the laptop pipeline):
       1. Adults: age_at_index >= 18.
       2. New T2DM: first T2DM condition date (T2DM dx index).
       3. Exclude Type 1 Diabetes (T1DM) at any time.
       4. Index date = first diabetes medication order ON/AFTER the T2DM dx date.
       5. exposure_group from the index drug (GLP-1 class vs other diabetes drug).
       6. New user: NO GLP-1 in the baseline window (365 days before index date).

   Concept matching is by string pattern on *concept names because this is
   synthetic data; in a real study these would be value sets / code lists.
   Depends on: 02_create_raw_views.sql
   ============================================================================= */

------------------------------------------------------------------------------
-- 1) Diabetes-type flags per patient (first T2DM dx date; any T1DM dx).
------------------------------------------------------------------------------
CREATE OR ALTER VIEW dbo.cohort_dx_flags AS
SELECT
    c.patient_id,
    MIN(CASE WHEN c.condition_concept LIKE '%Type 2 Diabetes%'
             THEN c.condition_date END)               AS t2dm_dx_date,
    MAX(CASE WHEN c.condition_concept LIKE '%Type 1 Diabetes%'
             THEN 1 ELSE 0 END)                        AS has_t1dm
FROM dbo.raw_fact_condition AS c
GROUP BY c.patient_id;
GO

------------------------------------------------------------------------------
-- 2) Diabetes medication orders only (drop non-diabetes meds), classified
--    into GLP-1 vs other diabetes therapy. Pattern list is illustrative.
------------------------------------------------------------------------------
CREATE OR ALTER VIEW dbo.cohort_diabetes_med_orders AS
SELECT
    m.patient_id,
    m.medication_order_id,
    m.medication_concept,
    m.medication_code,
    m.order_date,
    m.is_index_medication,
    CASE
        WHEN m.medication_concept LIKE '%GLP-1%'
          OR m.medication_concept LIKE '%GLP1%'
          OR m.medication_concept LIKE '%semaglutide%'
          OR m.medication_concept LIKE '%dulaglutide%'
          OR m.medication_concept LIKE '%liraglutide%'
          OR m.medication_concept LIKE '%exenatide%'
        THEN 1 ELSE 0
    END AS is_glp1
FROM dbo.raw_fact_medication_order AS m
WHERE
    -- restrict to diabetes pharmacotherapy classes (illustrative set)
    m.medication_concept LIKE '%GLP-1%'      OR m.medication_concept LIKE '%GLP1%'
 OR m.medication_concept LIKE '%semaglutide%' OR m.medication_concept LIKE '%dulaglutide%'
 OR m.medication_concept LIKE '%liraglutide%' OR m.medication_concept LIKE '%exenatide%'
 OR m.medication_concept LIKE '%metformin%'   OR m.medication_concept LIKE '%sulfonylurea%'
 OR m.medication_concept LIKE '%glipizide%'   OR m.medication_concept LIKE '%glimepiride%'
 OR m.medication_concept LIKE '%DPP-4%'       OR m.medication_concept LIKE '%sitagliptin%'
 OR m.medication_concept LIKE '%SGLT2%'       OR m.medication_concept LIKE '%empagliflozin%'
 OR m.medication_concept LIKE '%dapagliflozin%' OR m.medication_concept LIKE '%insulin%'
 OR m.medication_concept LIKE '%pioglitazone%';
GO

------------------------------------------------------------------------------
-- 3) Index event = FIRST diabetes med order on/after the T2DM dx date.
--    Captures index date and index drug class. Adults + non-T1DM enforced here.
------------------------------------------------------------------------------
CREATE OR ALTER VIEW dbo.cohort_index AS
WITH dm_orders_after_dx AS (
    SELECT
        o.patient_id,
        o.order_date,
        o.is_glp1,
        ROW_NUMBER() OVER (
            PARTITION BY o.patient_id
            ORDER BY o.order_date ASC, o.medication_order_id ASC
        ) AS rn_first_order
    FROM dbo.cohort_diabetes_med_orders AS o
    INNER JOIN dbo.cohort_dx_flags      AS f
            ON f.patient_id = o.patient_id
    WHERE f.t2dm_dx_date IS NOT NULL          -- has a T2DM diagnosis
      AND f.has_t1dm = 0                       -- exclude T1DM
      AND o.order_date >= f.t2dm_dx_date       -- treatment initiation after dx
)
SELECT
    p.patient_id,
    p.age_at_index,
    p.sex,
    p.race,
    p.ethnicity,
    p.region,
    p.insurance_type,
    p.socioeconomic_risk_score,
    f.t2dm_dx_date,
    i.order_date AS index_date,
    CASE WHEN i.is_glp1 = 1 THEN 'GLP1_INITIATOR'
         ELSE 'NON_GLP1_INITIATOR' END AS exposure_group
FROM dm_orders_after_dx AS i
INNER JOIN dbo.cohort_dx_flags  AS f ON f.patient_id = i.patient_id
INNER JOIN dbo.raw_dim_patient  AS p ON p.patient_id = i.patient_id
WHERE i.rn_first_order = 1            -- the index (first) diabetes med order
  AND p.age_at_index >= 18;          -- adults only
GO

------------------------------------------------------------------------------
-- 4) New-user (incident) restriction: NO GLP-1 in the 365-day baseline window
--    before the index date. Keeps only truly new initiators.
------------------------------------------------------------------------------
CREATE OR ALTER VIEW dbo.cohort_eligible AS
SELECT
    ci.*
FROM dbo.cohort_index AS ci
WHERE NOT EXISTS (
    SELECT 1
    FROM dbo.cohort_diabetes_med_orders AS pg
    WHERE pg.patient_id = ci.patient_id
      AND pg.is_glp1 = 1
      AND pg.order_date <  ci.index_date
      AND pg.order_date >= DATEADD(DAY, -365, ci.index_date)
);
GO

/* Quick check (cheap):
   SELECT exposure_group, COUNT(*) AS n
   FROM dbo.cohort_eligible
   GROUP BY exposure_group;
*/
