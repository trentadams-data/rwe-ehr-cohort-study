/* =============================================================================
   08_data_quality_checks.sql
   Azure Synapse Serverless SQL (on-demand)  --  T-SQL
   -----------------------------------------------------------------------------
   Synthetic-data note: ALL data is 100% SYNTHETIC. No PHI, no real EHR.
   -----------------------------------------------------------------------------
   Purpose:
     Data-quality (DQ) checks. Each check returns a row with a check name and a
     failing-count; 0 = pass. UNION ALL into a single DQ report so it can be
     scheduled and exported. Checks:
       - duplicate keys (patient, outcomes, lab/encounter IDs)
       - impossible lab values (HbA1c out of plausible range)
       - missing exposure / index date in the cohort
       - patient assigned to BOTH exposure groups
       - negative / inverted follow-up windows
   Depends on: 02, 03
   ============================================================================= */

WITH dq AS (

    -- 1) Duplicate patient_id in dim_patient (should be unique)
    SELECT 'dup_patient_id_dim' AS check_name,
           COUNT(*) AS failing_count
    FROM (
        SELECT patient_id FROM dbo.raw_dim_patient
        GROUP BY patient_id HAVING COUNT(*) > 1
    ) d

    -- 2) Duplicate patient_id in fact_outcome (one row per patient expected)
    UNION ALL
    SELECT 'dup_patient_id_outcome',
           COUNT(*)
    FROM (
        SELECT patient_id FROM dbo.raw_fact_outcome
        GROUP BY patient_id HAVING COUNT(*) > 1
    ) d

    -- 3) Duplicate lab_result_id (primary key should be unique)
    UNION ALL
    SELECT 'dup_lab_result_id',
           COUNT(*)
    FROM (
        SELECT lab_result_id FROM dbo.raw_fact_lab_result
        GROUP BY lab_result_id HAVING COUNT(*) > 1
    ) d

    -- 4) Duplicate encounter_id (primary key should be unique)
    UNION ALL
    SELECT 'dup_encounter_id',
           COUNT(*)
    FROM (
        SELECT encounter_id FROM dbo.raw_fact_encounter
        GROUP BY encounter_id HAVING COUNT(*) > 1
    ) d

    -- 5) Impossible HbA1c values (plausible ~2.0%..20.0%)
    UNION ALL
    SELECT 'impossible_hba1c_value',
           COUNT(*)
    FROM dbo.raw_fact_lab_result
    WHERE lab_concept LIKE '%HbA1c%'
      AND (lab_value < 2.0 OR lab_value > 20.0)

    -- 6) Non-positive lab values where a positive value is expected
    UNION ALL
    SELECT 'nonpositive_lab_value',
           COUNT(*)
    FROM dbo.raw_fact_lab_result
    WHERE lab_value IS NOT NULL AND lab_value <= 0

    -- 7) Cohort rows missing exposure_group
    UNION ALL
    SELECT 'cohort_missing_exposure_group',
           COUNT(*)
    FROM dbo.cohort_eligible
    WHERE exposure_group IS NULL

    -- 8) Cohort rows missing index_date
    UNION ALL
    SELECT 'cohort_missing_index_date',
           COUNT(*)
    FROM dbo.cohort_eligible
    WHERE index_date IS NULL

    -- 9) Patient assigned to BOTH exposure groups (must be exactly one)
    UNION ALL
    SELECT 'patient_in_both_groups',
           COUNT(*)
    FROM (
        SELECT patient_id
        FROM dbo.cohort_eligible
        GROUP BY patient_id
        HAVING COUNT(DISTINCT exposure_group) > 1
    ) d

    -- 10) Negative follow-up: observation_end before observation_start
    UNION ALL
    SELECT 'negative_observation_window',
           COUNT(*)
    FROM dbo.raw_dim_patient
    WHERE observation_end_date < observation_start_date

    -- 11) Index date BEFORE T2DM diagnosis date (inverted clinical timeline)
    UNION ALL
    SELECT 'index_before_t2dm_dx',
           COUNT(*)
    FROM dbo.cohort_eligible
    WHERE index_date < t2dm_dx_date

    -- 12) Negative time-to-discontinuation
    UNION ALL
    SELECT 'negative_time_to_discontinuation',
           COUNT(*)
    FROM dbo.raw_fact_outcome
    WHERE time_to_discontinuation_days < 0
)
SELECT
    check_name,
    failing_count,
    CASE WHEN failing_count = 0 THEN 'PASS' ELSE 'FAIL' END AS status
FROM dq
ORDER BY status DESC, check_name;
