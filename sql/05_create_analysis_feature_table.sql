-- =====================================================================
-- 05_create_analysis_feature_table.sql
-- RWE T2DM Cohort Study | Step 5: Wide analysis feature table
-- SYNTHETIC DATA ONLY -- this script operates on simulated EHR-style
-- tables and contains no real patient data or PHI.
-- =====================================================================
-- PURPOSE
--   Produce one wide, modeling-ready row per cohort patient by joining
--   the eligibility, index/exposure, baseline-covariate and follow-up
--   outcome layers with demographics. This mirrors the column intent of
--   the Python-built analysis_feature_table so the SQL and Python
--   pipelines are interchangeable.
--
-- GRAIN: one row per cohort patient (patient_id is unique).
--
-- DEPENDENCIES:
--   eligible_population (01), cohort_index (02),
--   baseline_covariates (03), followup_outcomes (04), dim_patient.
-- =====================================================================

DROP TABLE IF EXISTS analysis_feature_table;

CREATE TABLE analysis_feature_table AS

SELECT
    -- ---- Identity & exposure -------------------------------------
    ci.patient_id,
    ci.exposure_group,
    -- Convenience binary indicator for the exposure of interest.
    CASE WHEN ci.exposure_group = 'GLP1_INITIATOR' THEN 1 ELSE 0 END AS glp1_initiator,
    ci.index_date,
    ci.index_medication,

    -- ---- Demographics (from dim_patient) -------------------------
    d.age_at_index,
    d.sex,
    d.race,
    d.ethnicity,
    d.region,
    d.insurance_type,
    d.socioeconomic_risk_score,

    -- ---- Baseline covariates (from 03) ---------------------------
    bc.baseline_bmi,
    bc.baseline_hba1c,
    bc.baseline_ldl,
    bc.baseline_egfr,
    bc.baseline_sbp,
    bc.baseline_dbp,
    bc.comorbid_hypertension,
    bc.comorbid_obesity,
    bc.comorbid_ckd,
    bc.comorbid_cvd,
    bc.comorbid_depression,
    bc.baseline_encounter_count,

    -- ---- Follow-up outcomes (from 04) ----------------------------
    fo.followup_hba1c,
    fo.hba1c_change_12m,
    fo.achieved_hba1c_under_7,
    fo.ed_visit_12m,
    fo.hospitalization_12m,
    fo.medication_discontinuation_12m,
    fo.time_to_discontinuation_days,
    fo.censoring_flag,
    fo.lost_to_followup,

    -- Convenience flag: follow-up HbA1c was not captured in-window.
    CASE WHEN fo.followup_hba1c IS NULL THEN 1 ELSE 0 END AS missing_followup_hba1c
FROM cohort_index           AS ci
JOIN eligible_population     AS ep ON ep.patient_id = ci.patient_id
JOIN dim_patient            AS d  ON d.patient_id  = ci.patient_id
LEFT JOIN baseline_covariates AS bc ON bc.patient_id = ci.patient_id
LEFT JOIN followup_outcomes  AS fo ON fo.patient_id = ci.patient_id;

-- ---------------------------------------------------------------------
-- Sanity: one row per patient.
-- ---------------------------------------------------------------------
-- SELECT patient_id, COUNT(*) FROM analysis_feature_table
-- GROUP BY patient_id HAVING COUNT(*) > 1;
