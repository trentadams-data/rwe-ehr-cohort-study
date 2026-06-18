-- =====================================================================
-- 04_create_followup_outcomes.sql
-- RWE T2DM Cohort Study | Step 4: Follow-up outcomes
-- SYNTHETIC DATA ONLY -- this script operates on simulated EHR-style
-- tables and contains no real patient data or PHI.
-- =====================================================================
-- PURPOSE
--   Measure 12-month outcomes after treatment initiation for every
--   cohort patient: glycemic response, acute-care utilization, and
--   treatment persistence.
--
-- OUTCOMES
--   * Follow-up HbA1c     -- closest HbA1c in index +270 .. +455 days
--   * HbA1c change @ 12m  -- followup_hba1c - baseline_hba1c
--   * Achieved HbA1c < 7  -- glycemic-control target met at follow-up
--   * ED visit @ 12m      -- any Emergency encounter in follow-up year
--                            (cross-checked against fact_outcome)
--   * Hospitalization@12m -- any Inpatient encounter in follow-up year
--                            (cross-checked against fact_outcome)
--   * Discontinuation     -- treatment stop, time-to-stop, censoring
--                            (sourced from fact_outcome)
--
-- WINDOWS / CONSTANTS
--   * Follow-up HbA1c window: index_date + 270 .. index_date + 455 days
--     (i.e. ~9-15 months, centered on the 12-month visit)
--   * Follow-up horizon:      365 days for acute-care outcomes
--
-- DEPENDENCIES: cohort_index (02), baseline_covariates (03).
-- =====================================================================

DROP TABLE IF EXISTS followup_outcomes;

CREATE TABLE followup_outcomes AS

WITH
-- ---------------------------------------------------------------------
-- 0. Cohort spine with index date and the previously computed baseline
--    HbA1c (needed for the change score).
-- ---------------------------------------------------------------------
cohort AS (
    SELECT
        ci.patient_id,
        ci.index_date,
        bc.baseline_hba1c
    FROM cohort_index        AS ci
    LEFT JOIN baseline_covariates AS bc
      ON bc.patient_id = ci.patient_id
),

-- ---------------------------------------------------------------------
-- 1. Follow-up HbA1c: closest HbA1c to the ~12-month visit within the
--    +270..+455 day window, ranked by distance to the 365-day mark.
-- ---------------------------------------------------------------------
followup_hba1c_ranked AS (
    SELECT
        c.patient_id,
        l.lab_value,
        CAST(l.lab_date AS DATE) AS lab_date,
        ROW_NUMBER() OVER (
            PARTITION BY c.patient_id
            ORDER BY ABS((CAST(l.lab_date AS DATE) - c.index_date) - 365) ASC,
                     CAST(l.lab_date AS DATE) DESC
        ) AS rn
    FROM cohort          AS c
    JOIN fact_lab_result AS l
      ON l.patient_id = c.patient_id
     AND l.lab_concept = 'HbA1c'
     AND CAST(l.lab_date AS DATE)
             BETWEEN c.index_date + INTERVAL '270 days'
                 AND c.index_date + INTERVAL '455 days'
),
followup_hba1c AS (
    SELECT patient_id, lab_value AS followup_hba1c, lab_date AS followup_hba1c_date
    FROM followup_hba1c_ranked WHERE rn = 1
),

-- ---------------------------------------------------------------------
-- 2. Acute-care utilization observed directly in the encounter table
--    during the 365-day follow-up window (independent confirmation of
--    the fact_outcome flags).
-- ---------------------------------------------------------------------
followup_encounters AS (
    SELECT
        c.patient_id,
        MAX(CASE WHEN enc.encounter_type = 'Emergency' THEN 1 ELSE 0 END) AS ed_visit_enc,
        MAX(CASE WHEN enc.encounter_type = 'Inpatient' THEN 1 ELSE 0 END) AS hospitalization_enc
    FROM cohort         AS c
    JOIN fact_encounter AS enc
      ON enc.patient_id = c.patient_id
     AND CAST(enc.encounter_date AS DATE)
             BETWEEN c.index_date + INTERVAL '1 day'
                 AND c.index_date + INTERVAL '365 days'
    GROUP BY c.patient_id
)

-- ---------------------------------------------------------------------
-- 3. Assemble outcomes. HbA1c change and target attainment are
--    computed from measured values; acute-care and persistence
--    outcomes combine encounter-derived signals with the curated
--    fact_outcome table (coalesced so either source can establish an
--    event).
-- ---------------------------------------------------------------------
SELECT
    c.patient_id,
    c.index_date,
    c.baseline_hba1c,
    fh.followup_hba1c,
    fh.followup_hba1c_date,

    -- 12-month HbA1c change (follow-up minus baseline). NULL if either
    -- measurement is missing.
    CASE
        WHEN fh.followup_hba1c IS NOT NULL AND c.baseline_hba1c IS NOT NULL
            THEN ROUND(fh.followup_hba1c - c.baseline_hba1c, 1)
        ELSE NULL
    END AS hba1c_change_12m,

    -- Glycemic target attainment at follow-up.
    CASE
        WHEN fh.followup_hba1c IS NULL THEN NULL
        WHEN fh.followup_hba1c < 7.0   THEN 1
        ELSE 0
    END AS achieved_hba1c_under_7,

    -- ED visit @ 12m: event if seen in encounters OR flagged in
    -- fact_outcome.
    CASE
        WHEN COALESCE(fe.ed_visit_enc, 0) = 1 OR COALESCE(o.ed_visit_12m, 0) = 1
            THEN 1 ELSE 0
    END AS ed_visit_12m,

    -- Hospitalization @ 12m: event if seen in encounters OR flagged in
    -- fact_outcome.
    CASE
        WHEN COALESCE(fe.hospitalization_enc, 0) = 1 OR COALESCE(o.hospitalization_12m, 0) = 1
            THEN 1 ELSE 0
    END AS hospitalization_12m,

    -- Treatment persistence outcomes are taken from the curated
    -- fact_outcome table (it encapsulates the gap-based discontinuation
    -- and censoring logic for the study).
    o.medication_discontinuation_12m,
    o.time_to_discontinuation_days,
    o.censoring_flag,
    o.lost_to_followup
FROM cohort               AS c
LEFT JOIN followup_hba1c     AS fh ON fh.patient_id = c.patient_id
LEFT JOIN followup_encounters AS fe ON fe.patient_id = c.patient_id
LEFT JOIN fact_outcome       AS o  ON o.patient_id  = c.patient_id;
