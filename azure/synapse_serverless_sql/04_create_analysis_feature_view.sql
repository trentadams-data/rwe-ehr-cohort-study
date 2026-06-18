/* =============================================================================
   04_create_analysis_feature_view.sql
   Azure Synapse Serverless SQL (on-demand)  --  T-SQL
   -----------------------------------------------------------------------------
   Synthetic-data note: ALL data is 100% SYNTHETIC. No PHI, no real EHR.
   -----------------------------------------------------------------------------
   Purpose:
     Expose the wide, one-row-per-patient analysis feature table that the local
     pipeline writes to analytics/analysis_feature_table.parquet.

     Two views are provided:
       (A) dbo.analysis_feature_table  -- reads the prebuilt wide Parquet directly.
       (B) dbo.analysis_feature_built  -- equivalent assembled in-Synapse from the
            cohort views (03) + raw views (02) + outcomes, as a fallback/cross-check
            if the prebuilt file is absent or being validated.
   Depends on: 02_create_raw_views.sql, 03_create_cohort_views.sql
   ============================================================================= */

------------------------------------------------------------------------------
-- (A) Direct view over the prebuilt wide feature Parquet.
--     Uses OPENROWSET without an explicit WITH() so the file's own schema is
--     read. This keeps the view resilient to the wide/changing feature set.
--     (Downstream queries should still project only needed columns -- see 09.)
------------------------------------------------------------------------------
CREATE OR ALTER VIEW dbo.analysis_feature_table AS
SELECT a.*
FROM OPENROWSET(
        BULK 'analytics/analysis_feature_table.parquet',
        DATA_SOURCE = 'rwe_lake',
        FORMAT = 'PARQUET'
     ) AS a;
GO

------------------------------------------------------------------------------
-- (B) In-Synapse reconstruction from cohort + baseline labs/vitals + outcomes.
--     Baseline window = 365 days up to and including the index date.
--     Baseline HbA1c = most recent HbA1c lab in the baseline window.
--     Baseline BMI   = most recent BMI vital in the baseline window.
------------------------------------------------------------------------------
CREATE OR ALTER VIEW dbo.analysis_feature_built AS
WITH base_hba1c AS (
    SELECT
        e.patient_id,
        l.lab_value,
        ROW_NUMBER() OVER (
            PARTITION BY e.patient_id
            ORDER BY l.lab_date DESC
        ) AS rn
    FROM dbo.cohort_eligible       AS e
    INNER JOIN dbo.raw_fact_lab_result AS l
            ON l.patient_id = e.patient_id
    WHERE l.lab_concept LIKE '%HbA1c%'
      AND l.lab_date <= e.index_date
      AND l.lab_date >= DATEADD(DAY, -365, e.index_date)
),
base_bmi AS (
    SELECT
        e.patient_id,
        v.vital_value,
        ROW_NUMBER() OVER (
            PARTITION BY e.patient_id
            ORDER BY v.vital_date DESC
        ) AS rn
    FROM dbo.cohort_eligible        AS e
    INNER JOIN dbo.raw_fact_vital_sign AS v
            ON v.patient_id = e.patient_id
    WHERE v.vital_concept LIKE '%BMI%'
      AND v.vital_date <= e.index_date
      AND v.vital_date >= DATEADD(DAY, -365, e.index_date)
)
SELECT
    e.patient_id,
    e.exposure_group,
    e.age_at_index,
    e.sex,
    e.race,
    e.ethnicity,
    e.region,
    e.insurance_type,
    e.socioeconomic_risk_score,
    e.t2dm_dx_date,
    e.index_date,
    h.lab_value   AS baseline_hba1c,
    b.vital_value AS baseline_bmi,
    o.hba1c_change_12m,
    o.achieved_hba1c_under_7,
    o.ed_visit_12m,
    o.hospitalization_12m,
    o.medication_discontinuation_12m,
    o.time_to_discontinuation_days,
    o.censoring_flag,
    o.lost_to_followup
FROM dbo.cohort_eligible AS e
LEFT JOIN base_hba1c          AS h ON h.patient_id = e.patient_id AND h.rn = 1
LEFT JOIN base_bmi            AS b ON b.patient_id = e.patient_id AND b.rn = 1
LEFT JOIN dbo.raw_fact_outcome AS o ON o.patient_id = e.patient_id;
GO

/* Choose ONE source downstream. The prebuilt file (A) is canonical for analysis;
   (B) is for validation / when the file is not yet uploaded. */
