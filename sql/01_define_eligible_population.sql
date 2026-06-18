-- =====================================================================
-- 01_define_eligible_population.sql
-- RWE T2DM Cohort Study | Step 1: Eligible population
-- SYNTHETIC DATA ONLY -- this script operates on simulated EHR-style
-- tables and contains no real patient data or PHI.
-- =====================================================================
-- PURPOSE
--   Identify adults with a NEW (incident) Type 2 Diabetes (T2DM)
--   diagnosis who have sufficient prior observation to characterize a
--   baseline period. This is the first gate of the cohort funnel.
--
-- DESIGN NOTES / CONSTANTS
--   * Adults:                age_at_index >= 18
--   * Required baseline:     365 days of continuous prior observation
--   * Incident T2DM:         earliest fact_condition row with
--                            condition_concept = 'Type 2 Diabetes'
--   * Exclusion:             any Type 1 Diabetes diagnosis (ever)
--
-- BASELINE-WINDOW DESIGN CHOICE
--   The 365-day baseline lookback is anchored on the INDEX DATE (the
--   first qualifying diabetes medication order on/after the first T2DM
--   diagnosis -- computed in 02_define_index_exposure.sql). However,
--   the index date depends on the eligible population, so to keep the
--   steps cleanly layered we require sufficient prior observation
--   RELATIVE TO THE FIRST T2DM DIAGNOSIS here:
--         observation_start_date <= first_t2dm_dx_date - 365 days
--   Because the index date always falls on/after the first T2DM
--   diagnosis, satisfying the 365-day requirement at diagnosis
--   guarantees at least 365 days of prior observation at the index
--   date as well. The exact index-anchored window is re-confirmed in
--   downstream covariate construction.
-- =====================================================================

DROP TABLE IF EXISTS eligible_population;

CREATE TABLE eligible_population AS

WITH
-- ---------------------------------------------------------------------
-- 1. First (earliest) Type 2 Diabetes diagnosis per patient.
--    This defines incident disease onset for the study.
-- ---------------------------------------------------------------------
first_t2dm AS (
    SELECT
        patient_id,
        MIN(CAST(condition_date AS DATE)) AS first_t2dm_dx_date
    FROM fact_condition
    WHERE condition_concept = 'Type 2 Diabetes'
    GROUP BY patient_id
),

-- ---------------------------------------------------------------------
-- 2. Patients with ANY Type 1 Diabetes diagnosis -> to be excluded.
--    T1DM and T2DM are distinct disease processes; mixing them would
--    confound both the exposure decision and the outcomes.
-- ---------------------------------------------------------------------
t1dm_patients AS (
    SELECT DISTINCT patient_id
    FROM fact_condition
    WHERE condition_concept = 'Type 1 Diabetes'
),

-- ---------------------------------------------------------------------
-- 3. Bring in demographics / observation window from dim_patient and
--    apply the adult + baseline + exclusion rules.
-- ---------------------------------------------------------------------
eligible AS (
    SELECT
        d.patient_id,
        d.age_at_index,
        d.sex,
        d.race,
        d.ethnicity,
        d.region,
        d.insurance_type,
        d.socioeconomic_risk_score,
        CAST(d.observation_start_date AS DATE) AS observation_start_date,
        CAST(d.observation_end_date   AS DATE) AS observation_end_date,
        f.first_t2dm_dx_date
    FROM dim_patient AS d
    JOIN first_t2dm  AS f
      ON f.patient_id = d.patient_id
    LEFT JOIN t1dm_patients AS t1
      ON t1.patient_id = d.patient_id
    WHERE
        -- Adults only.
        d.age_at_index >= 18
        -- New-onset T2DM only: no competing Type 1 Diabetes diagnosis.
        AND t1.patient_id IS NULL
        -- >= 365 days of observation before the first T2DM diagnosis.
        AND CAST(d.observation_start_date AS DATE)
                <= f.first_t2dm_dx_date - INTERVAL '365 days'
)

SELECT
    patient_id,
    first_t2dm_dx_date,
    age_at_index,
    sex,
    race,
    ethnicity,
    region,
    insurance_type,
    socioeconomic_risk_score,
    observation_start_date,
    observation_end_date
FROM eligible;

-- ---------------------------------------------------------------------
-- Sanity: one row per patient.
-- ---------------------------------------------------------------------
-- SELECT patient_id, COUNT(*) FROM eligible_population
-- GROUP BY patient_id HAVING COUNT(*) > 1;
