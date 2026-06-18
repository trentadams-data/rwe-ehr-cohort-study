-- =====================================================================
-- 02_define_index_exposure.sql
-- RWE T2DM Cohort Study | Step 2: Index date & exposure assignment
-- SYNTHETIC DATA ONLY -- this script operates on simulated EHR-style
-- tables and contains no real patient data or PHI.
-- =====================================================================
-- PURPOSE
--   Define each eligible patient's INDEX DATE (treatment start) and
--   assign them to one of two mutually exclusive exposure groups using
--   a NEW-USER (incident-user) design.
--
-- INDEX DATE
--   The first qualifying diabetes medication order on/after the
--   patient's first T2DM diagnosis date. The qualifying drug list is
--   the six T2DM medication concepts captured in fact_medication_order.
--
-- EXPOSURE GROUPS (labels are fixed and exact)
--   * 'GLP1_INITIATOR'     -> index drug = 'GLP-1 receptor agonist'
--   * 'NON_GLP1_INITIATOR' -> index drug in (Metformin, Insulin,
--                             SGLT2 inhibitor, DPP-4 inhibitor,
--                             Sulfonylurea)
--
-- NEW-USER (INCIDENT-USER) DESIGN
--   Patients with ANY GLP-1 receptor agonist order during the 365-day
--   baseline window before the index date are EXCLUDED. This ensures
--   we are comparing treatment INITIATION, not prevalent use, which
--   removes immortal-time and prevalent-user selection biases.
--
-- DEPENDENCIES: eligible_population (from 01).
-- =====================================================================

DROP TABLE IF EXISTS cohort_index;

CREATE TABLE cohort_index AS

WITH
-- ---------------------------------------------------------------------
-- 1. All qualifying diabetes medication orders that occur on/after the
--    patient's first T2DM diagnosis. Rank by order_date to find the
--    earliest (the index treatment). Ties broken deterministically.
-- ---------------------------------------------------------------------
qualifying_orders AS (
    SELECT
        m.patient_id,
        m.medication_concept,
        CAST(m.order_date AS DATE)          AS order_date,
        e.first_t2dm_dx_date,
        ROW_NUMBER() OVER (
            PARTITION BY m.patient_id
            ORDER BY CAST(m.order_date AS DATE) ASC,
                     m.medication_concept ASC
        ) AS rn
    FROM fact_medication_order AS m
    JOIN eligible_population    AS e
      ON e.patient_id = m.patient_id
    WHERE
        m.medication_concept IN (
            'GLP-1 receptor agonist',
            'Metformin',
            'Insulin',
            'SGLT2 inhibitor',
            'DPP-4 inhibitor',
            'Sulfonylurea'
        )
        -- Index treatment must start on/after T2DM onset.
        AND CAST(m.order_date AS DATE) >= e.first_t2dm_dx_date
),

-- ---------------------------------------------------------------------
-- 2. The index order is the earliest qualifying order (rn = 1).
-- ---------------------------------------------------------------------
index_order AS (
    SELECT
        patient_id,
        order_date          AS index_date,
        medication_concept  AS index_medication
    FROM qualifying_orders
    WHERE rn = 1
),

-- ---------------------------------------------------------------------
-- 3. New-user filter: flag patients with ANY GLP-1 order during the
--    365-day baseline window strictly BEFORE the index date. These
--    prevalent GLP-1 users are excluded from the incident-user cohort.
-- ---------------------------------------------------------------------
prior_glp1_users AS (
    SELECT DISTINCT i.patient_id
    FROM index_order            AS i
    JOIN fact_medication_order  AS m
      ON m.patient_id = i.patient_id
    WHERE
        m.medication_concept = 'GLP-1 receptor agonist'
        AND CAST(m.order_date AS DATE) <  i.index_date
        AND CAST(m.order_date AS DATE) >= i.index_date - INTERVAL '365 days'
),

-- ---------------------------------------------------------------------
-- 4. Assign exposure group and drop prevalent GLP-1 users.
-- ---------------------------------------------------------------------
assigned AS (
    SELECT
        i.patient_id,
        i.index_date,
        i.index_medication,
        CASE
            WHEN i.index_medication = 'GLP-1 receptor agonist'
                THEN 'GLP1_INITIATOR'
            ELSE 'NON_GLP1_INITIATOR'
        END AS exposure_group
    FROM index_order        AS i
    LEFT JOIN prior_glp1_users AS p
      ON p.patient_id = i.patient_id
    WHERE p.patient_id IS NULL   -- exclude prevalent GLP-1 users
)

SELECT
    patient_id,
    index_date,
    index_medication,
    exposure_group
FROM assigned;

-- ---------------------------------------------------------------------
-- Sanity: every cohort patient has exactly one exposure group.
-- ---------------------------------------------------------------------
-- SELECT exposure_group, COUNT(*) FROM cohort_index GROUP BY exposure_group;
