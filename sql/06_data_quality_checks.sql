-- =====================================================================
-- 06_data_quality_checks.sql
-- RWE T2DM Cohort Study | Step 6: Data quality checks
-- SYNTHETIC DATA ONLY -- this script operates on simulated EHR-style
-- tables and contains no real patient data or PHI.
-- =====================================================================
-- PURPOSE
--   A battery of defensive checks over the constructed cohort tables.
--   Each query returns a labeled check_name plus the offending rows /
--   counts. A clean run returns zero rows for every check.
--
--   Run after 01-05 have materialized their tables. Each statement is
--   independent and can be run individually or as a full sweep.
--
-- DEPENDENCIES:
--   analysis_feature_table (05), cohort_index (02),
--   baseline_covariates (03), followup_outcomes (04), fact_lab_result.
-- =====================================================================

-- ---------------------------------------------------------------------
-- CHECK 1: Duplicate patient rows in the dimension / feature tables.
--          The feature table must be one row per patient.
-- ---------------------------------------------------------------------
SELECT
    'dup_patient_dim_patient' AS check_name,
    patient_id,
    COUNT(*) AS n_rows
FROM dim_patient
GROUP BY patient_id
HAVING COUNT(*) > 1;

SELECT
    'dup_patient_analysis_feature_table' AS check_name,
    patient_id,
    COUNT(*) AS n_rows
FROM analysis_feature_table
GROUP BY patient_id
HAVING COUNT(*) > 1;

-- ---------------------------------------------------------------------
-- CHECK 2: Impossible / implausible lab values in the feature table.
--          HbA1c outside [2, 20], non-positive eGFR, negative labs.
-- ---------------------------------------------------------------------
SELECT
    'impossible_lab_value' AS check_name,
    patient_id,
    baseline_hba1c,
    followup_hba1c,
    baseline_egfr,
    baseline_ldl
FROM analysis_feature_table
WHERE (baseline_hba1c  IS NOT NULL AND (baseline_hba1c  < 2 OR baseline_hba1c  > 20))
   OR (followup_hba1c  IS NOT NULL AND (followup_hba1c  < 2 OR followup_hba1c  > 20))
   OR (baseline_egfr   IS NOT NULL AND  baseline_egfr  <= 0)
   OR (baseline_ldl    IS NOT NULL AND  baseline_ldl   <  0)
   OR (baseline_bmi    IS NOT NULL AND  baseline_bmi   <= 0)
   OR (baseline_sbp    IS NOT NULL AND  baseline_sbp   <= 0)
   OR (baseline_dbp    IS NOT NULL AND  baseline_dbp   <= 0);

-- ---------------------------------------------------------------------
-- CHECK 3: Missing exposure group assignment.
-- ---------------------------------------------------------------------
SELECT
    'missing_exposure_group' AS check_name,
    patient_id,
    exposure_group
FROM analysis_feature_table
WHERE exposure_group IS NULL
   OR exposure_group NOT IN ('GLP1_INITIATOR', 'NON_GLP1_INITIATOR');

-- ---------------------------------------------------------------------
-- CHECK 4: Missing index date.
-- ---------------------------------------------------------------------
SELECT
    'missing_index_date' AS check_name,
    patient_id
FROM analysis_feature_table
WHERE index_date IS NULL;

-- ---------------------------------------------------------------------
-- CHECK 5: Patient assigned to BOTH exposure groups.
--          (Should be impossible -- index logic yields one group.)
-- ---------------------------------------------------------------------
SELECT
    'patient_in_both_exposure_groups' AS check_name,
    patient_id,
    COUNT(DISTINCT exposure_group) AS distinct_groups
FROM cohort_index
GROUP BY patient_id
HAVING COUNT(DISTINCT exposure_group) > 1;

-- ---------------------------------------------------------------------
-- CHECK 6: Negative follow-up time (time-to-discontinuation < 0).
-- ---------------------------------------------------------------------
SELECT
    'negative_followup_time' AS check_name,
    patient_id,
    time_to_discontinuation_days
FROM analysis_feature_table
WHERE time_to_discontinuation_days IS NOT NULL
  AND time_to_discontinuation_days < 0;

-- ---------------------------------------------------------------------
-- CHECK 7a: Baseline HbA1c values used that fall OUTSIDE the allowed
--           baseline window (index -180 .. +14 days). Confirms the
--           "closest in-window" rule was honored.
-- ---------------------------------------------------------------------
SELECT
    'baseline_hba1c_out_of_window' AS check_name,
    bc.patient_id,
    bc.baseline_hba1c_date,
    bc.index_date
FROM baseline_covariates AS bc
WHERE bc.baseline_hba1c_date IS NOT NULL
  AND ( bc.baseline_hba1c_date <  bc.index_date - INTERVAL '180 days'
     OR bc.baseline_hba1c_date >  bc.index_date + INTERVAL '14 days' );

-- ---------------------------------------------------------------------
-- CHECK 7b: Follow-up HbA1c values used that fall OUTSIDE the allowed
--           follow-up window (index +270 .. +455 days).
-- ---------------------------------------------------------------------
SELECT
    'followup_hba1c_out_of_window' AS check_name,
    fo.patient_id,
    fo.followup_hba1c_date,
    fo.index_date
FROM followup_outcomes AS fo
WHERE fo.followup_hba1c_date IS NOT NULL
  AND ( fo.followup_hba1c_date <  fo.index_date + INTERVAL '270 days'
     OR fo.followup_hba1c_date >  fo.index_date + INTERVAL '455 days' );

-- ---------------------------------------------------------------------
-- CHECK 8 (bonus): Cohort patients missing a baseline HbA1c entirely.
--          Informational -- high missingness can bias the change score.
-- ---------------------------------------------------------------------
SELECT
    'missing_baseline_hba1c' AS check_name,
    COUNT(*) AS n_patients_missing_baseline_hba1c
FROM analysis_feature_table
WHERE baseline_hba1c IS NULL
HAVING COUNT(*) > 0;
