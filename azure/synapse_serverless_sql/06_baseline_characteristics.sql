/* =============================================================================
   06_baseline_characteristics.sql
   Azure Synapse Serverless SQL (on-demand)  --  T-SQL
   -----------------------------------------------------------------------------
   Synthetic-data note: ALL data is 100% SYNTHETIC. No PHI, no real EHR.
   -----------------------------------------------------------------------------
   Purpose:
     "Table 1" baseline characteristics BY exposure_group:
       - age (mean), % female, baseline HbA1c (mean), baseline BMI (mean),
       - insurance mix (proportions), comorbidity proportions.
     Reads the built feature view (04-B) so baseline HbA1c/BMI + comorbidities
     are available. Switch to dbo.analysis_feature_table if the prebuilt wide
     file carries the same baseline columns.
   Depends on: 02, 03, 04 (and cohort_dx_flags for comorbidities)
   ============================================================================= */

------------------------------------------------------------------------------
-- Continuous + binary summaries by exposure_group.
------------------------------------------------------------------------------
WITH comorb AS (
    -- patient-level comorbidity flags (illustrative concept patterns)
    SELECT
        c.patient_id,
        MAX(CASE WHEN c.condition_concept LIKE '%Hypertension%'      THEN 1 ELSE 0 END) AS htn,
        MAX(CASE WHEN c.condition_concept LIKE '%Hyperlipidemia%'    THEN 1 ELSE 0 END) AS hld,
        MAX(CASE WHEN c.condition_concept LIKE '%Chronic Kidney%'    THEN 1 ELSE 0 END) AS ckd,
        MAX(CASE WHEN c.condition_concept LIKE '%Obesity%'           THEN 1 ELSE 0 END) AS obesity
    FROM dbo.raw_fact_condition c
    GROUP BY c.patient_id
),
feat AS (
    SELECT
        f.patient_id,
        f.exposure_group,
        f.age_at_index,
        f.sex,
        f.insurance_type,
        f.baseline_hba1c,
        f.baseline_bmi
    FROM dbo.analysis_feature_built f   -- swap to dbo.analysis_feature_table if preferred
)
SELECT
    feat.exposure_group,
    COUNT(*)                                                  AS n_patients,
    AVG(CAST(feat.age_at_index AS FLOAT))                     AS mean_age,
    STDEV(CAST(feat.age_at_index AS FLOAT))                   AS sd_age,
    AVG(CASE WHEN feat.sex = 'Female' THEN 1.0 ELSE 0.0 END)  AS prop_female,
    AVG(feat.baseline_hba1c)                                  AS mean_baseline_hba1c,
    STDEV(feat.baseline_hba1c)                                AS sd_baseline_hba1c,
    AVG(feat.baseline_bmi)                                    AS mean_baseline_bmi,
    STDEV(feat.baseline_bmi)                                  AS sd_baseline_bmi,
    AVG(CAST(co.htn     AS FLOAT))                            AS prop_hypertension,
    AVG(CAST(co.hld     AS FLOAT))                            AS prop_hyperlipidemia,
    AVG(CAST(co.ckd     AS FLOAT))                            AS prop_ckd,
    AVG(CAST(co.obesity AS FLOAT))                            AS prop_obesity
FROM feat
LEFT JOIN comorb co ON co.patient_id = feat.patient_id
GROUP BY feat.exposure_group
ORDER BY feat.exposure_group;

------------------------------------------------------------------------------
-- Insurance mix (proportion within each exposure_group) -- long format.
------------------------------------------------------------------------------
SELECT
    f.exposure_group,
    f.insurance_type,
    COUNT(*)                                                          AS n,
    CAST(COUNT(*) AS FLOAT)
        / SUM(COUNT(*)) OVER (PARTITION BY f.exposure_group)          AS prop_within_group
FROM dbo.analysis_feature_built f
GROUP BY f.exposure_group, f.insurance_type
ORDER BY f.exposure_group, n DESC;
