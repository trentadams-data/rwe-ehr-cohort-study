-- =====================================================================
-- 03_create_baseline_covariates.sql
-- RWE T2DM Cohort Study | Step 3: Baseline covariates
-- SYNTHETIC DATA ONLY -- this script operates on simulated EHR-style
-- tables and contains no real patient data or PHI.
-- =====================================================================
-- PURPOSE
--   Characterize each cohort patient at/around the index date: the
--   labs, vitals, comorbidities and utilization that describe who the
--   patient was BEFORE treatment started. These covariates support
--   confounding adjustment (e.g., matching / weighting) and cohort
--   "Table 1" balance reporting.
--
-- CLOSEST-MEASUREMENT LOGIC
--   For point-in-time measures (HbA1c, BMI, LDL, eGFR, SBP, DBP) we
--   select the measurement CLOSEST to the index date within an allowed
--   window using ROW_NUMBER() ordered by absolute day-distance. This is
--   the standard "closest valid value" rule for baseline labs.
--
-- WINDOWS / CONSTANTS
--   * Baseline HbA1c window:  index_date - 180 .. index_date + 14 days
--   * Baseline BMI/vitals:    index_date - 180 .. index_date + 14 days
--   * Baseline LDL / eGFR:    index_date - 180 .. index_date + 14 days
--   * Comorbidities:          any qualifying condition on/before index
--   * Baseline utilization:   encounters in the 365-day baseline window
--                             (index_date - 365 .. index_date)
--
-- DEPENDENCIES: cohort_index (from 02).
-- =====================================================================

DROP TABLE IF EXISTS baseline_covariates;

CREATE TABLE baseline_covariates AS

WITH
-- ---------------------------------------------------------------------
-- 0. Cohort spine: patient + index_date (one row per cohort patient).
-- ---------------------------------------------------------------------
cohort AS (
    SELECT patient_id, index_date
    FROM cohort_index
),

-- ---------------------------------------------------------------------
-- 1. Candidate labs in the baseline window, ranked by closeness to
--    the index date. We keep the single closest value per lab concept.
-- ---------------------------------------------------------------------
baseline_labs_ranked AS (
    SELECT
        c.patient_id,
        l.lab_concept,
        l.lab_value,
        CAST(l.lab_date AS DATE) AS lab_date,
        ROW_NUMBER() OVER (
            PARTITION BY c.patient_id, l.lab_concept
            ORDER BY ABS(CAST(l.lab_date AS DATE) - c.index_date) ASC,
                     CAST(l.lab_date AS DATE) DESC
        ) AS rn
    FROM cohort          AS c
    JOIN fact_lab_result AS l
      ON l.patient_id = c.patient_id
    WHERE CAST(l.lab_date AS DATE)
              BETWEEN c.index_date - INTERVAL '180 days'
                  AND c.index_date + INTERVAL '14 days'
),
baseline_hba1c AS (
    SELECT patient_id, lab_value AS baseline_hba1c, lab_date AS baseline_hba1c_date
    FROM baseline_labs_ranked WHERE lab_concept = 'HbA1c' AND rn = 1
),
baseline_ldl AS (
    SELECT patient_id, lab_value AS baseline_ldl
    FROM baseline_labs_ranked WHERE lab_concept = 'LDL' AND rn = 1
),
baseline_egfr AS (
    SELECT patient_id, lab_value AS baseline_egfr
    FROM baseline_labs_ranked WHERE lab_concept = 'eGFR' AND rn = 1
),

-- ---------------------------------------------------------------------
-- 2. Candidate vitals in the baseline window, ranked by closeness.
-- ---------------------------------------------------------------------
baseline_vitals_ranked AS (
    SELECT
        c.patient_id,
        v.vital_concept,
        v.vital_value,
        CAST(v.vital_date AS DATE) AS vital_date,
        ROW_NUMBER() OVER (
            PARTITION BY c.patient_id, v.vital_concept
            ORDER BY ABS(CAST(v.vital_date AS DATE) - c.index_date) ASC,
                     CAST(v.vital_date AS DATE) DESC
        ) AS rn
    FROM cohort          AS c
    JOIN fact_vital_sign AS v
      ON v.patient_id = c.patient_id
    WHERE CAST(v.vital_date AS DATE)
              BETWEEN c.index_date - INTERVAL '180 days'
                  AND c.index_date + INTERVAL '14 days'
),
baseline_bmi AS (
    SELECT patient_id, vital_value AS baseline_bmi
    FROM baseline_vitals_ranked WHERE vital_concept = 'BMI' AND rn = 1
),
baseline_sbp AS (
    SELECT patient_id, vital_value AS baseline_sbp
    FROM baseline_vitals_ranked WHERE vital_concept = 'Systolic blood pressure' AND rn = 1
),
baseline_dbp AS (
    SELECT patient_id, vital_value AS baseline_dbp
    FROM baseline_vitals_ranked WHERE vital_concept = 'Diastolic blood pressure' AND rn = 1
),

-- ---------------------------------------------------------------------
-- 3. Comorbidity flags: any qualifying condition recorded on/before
--    the index date. One pass over fact_condition with conditional
--    aggregation -> a single row per patient.
-- ---------------------------------------------------------------------
comorbidities AS (
    SELECT
        c.patient_id,
        MAX(CASE WHEN cond.condition_concept = 'Hypertension'           THEN 1 ELSE 0 END) AS comorbid_hypertension,
        MAX(CASE WHEN cond.condition_concept = 'Obesity'                THEN 1 ELSE 0 END) AS comorbid_obesity,
        MAX(CASE WHEN cond.condition_concept = 'Chronic Kidney Disease' THEN 1 ELSE 0 END) AS comorbid_ckd,
        MAX(CASE WHEN cond.condition_concept = 'Cardiovascular Disease' THEN 1 ELSE 0 END) AS comorbid_cvd,
        MAX(CASE WHEN cond.condition_concept = 'Depression'             THEN 1 ELSE 0 END) AS comorbid_depression
    FROM cohort         AS c
    JOIN fact_condition AS cond
      ON cond.patient_id = c.patient_id
     AND CAST(cond.condition_date AS DATE) <= c.index_date
    GROUP BY c.patient_id
),

-- ---------------------------------------------------------------------
-- 4. Baseline utilization: number of encounters in the 365-day
--    baseline window before the index date.
-- ---------------------------------------------------------------------
baseline_utilization AS (
    SELECT
        c.patient_id,
        COUNT(*) AS baseline_encounter_count
    FROM cohort          AS c
    JOIN fact_encounter  AS enc
      ON enc.patient_id = c.patient_id
     AND CAST(enc.encounter_date AS DATE)
             BETWEEN c.index_date - INTERVAL '365 days'
                 AND c.index_date
    GROUP BY c.patient_id
)

-- ---------------------------------------------------------------------
-- 5. Assemble one baseline row per cohort patient. Comorbidity flags
--    default to 0 (absent) and encounter count to 0 when no rows match.
-- ---------------------------------------------------------------------
SELECT
    c.patient_id,
    c.index_date,
    h.baseline_hba1c,
    h.baseline_hba1c_date,
    bmi.baseline_bmi,
    ldl.baseline_ldl,
    egfr.baseline_egfr,
    sbp.baseline_sbp,
    dbp.baseline_dbp,
    COALESCE(cm.comorbid_hypertension, 0) AS comorbid_hypertension,
    COALESCE(cm.comorbid_obesity,      0) AS comorbid_obesity,
    COALESCE(cm.comorbid_ckd,          0) AS comorbid_ckd,
    COALESCE(cm.comorbid_cvd,          0) AS comorbid_cvd,
    COALESCE(cm.comorbid_depression,   0) AS comorbid_depression,
    COALESCE(util.baseline_encounter_count, 0) AS baseline_encounter_count
FROM cohort               AS c
LEFT JOIN baseline_hba1c  AS h    ON h.patient_id    = c.patient_id
LEFT JOIN baseline_bmi    AS bmi  ON bmi.patient_id  = c.patient_id
LEFT JOIN baseline_ldl    AS ldl  ON ldl.patient_id  = c.patient_id
LEFT JOIN baseline_egfr   AS egfr ON egfr.patient_id = c.patient_id
LEFT JOIN baseline_sbp    AS sbp  ON sbp.patient_id  = c.patient_id
LEFT JOIN baseline_dbp    AS dbp  ON dbp.patient_id  = c.patient_id
LEFT JOIN comorbidities   AS cm   ON cm.patient_id   = c.patient_id
LEFT JOIN baseline_utilization AS util ON util.patient_id = c.patient_id;
