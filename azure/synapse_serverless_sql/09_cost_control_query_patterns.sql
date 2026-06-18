/* =============================================================================
   09_cost_control_query_patterns.sql
   Azure Synapse Serverless SQL (on-demand)  --  T-SQL
   -----------------------------------------------------------------------------
   Synthetic-data note: ALL data is 100% SYNTHETIC. No PHI, no real EHR.
   -----------------------------------------------------------------------------
   BILLING MODEL (read this first):
     Synapse Serverless SQL bills PER TERABYTE OF DATA SCANNED, not per query
     count and not for idle time (there is no cluster to keep running). The only
     way to lower cost is to SCAN LESS DATA. Parquet is columnar, so scanning
     fewer COLUMNS and fewer FILES/FOLDERS directly reduces TB scanned and cost.

   This script is a catalog of cost-control patterns. Some statements are
   illustrative templates and are COMMENTED so the file can be run safely.
   ============================================================================= */


/* -----------------------------------------------------------------------------
   PATTERN 1 -- Project ONLY needed columns; never SELECT *.
   Parquet skips unread column chunks, so naming columns cuts bytes scanned.
   ----------------------------------------------------------------------------- */
-- GOOD: reads two columns.
SELECT patient_id, age_at_index
FROM dbo.raw_dim_patient;

-- AVOID: reads every column even if you use few.
-- SELECT * FROM dbo.raw_dim_patient;


/* -----------------------------------------------------------------------------
   PATTERN 2 -- Partition pruning with FILEPATH() / filename().
   If raw data is laid out in folders by a partition key, e.g.
     standardized/fact_encounter/study_period=BASELINE/part-*.parquet
     standardized/fact_encounter/study_period=FOLLOWUP/part-*.parquet
   use a wildcard in BULK and FILEPATH(n) to read ONLY the wanted folder(s).
   The engine prunes non-matching folders so they are never scanned.
   ----------------------------------------------------------------------------- */
SELECT
    r.encounter_type,
    COUNT(*) AS n,
    r.result.filepath(1) AS study_period_folder   -- ordinal of the 1st wildcard
FROM OPENROWSET(
        BULK 'standardized/fact_encounter/study_period=*/*.parquet',
        DATA_SOURCE = 'rwe_lake',
        FORMAT = 'PARQUET'
     ) AS [result]
CROSS APPLY (SELECT [result]) AS r(result)   -- (alias helper; see note below)
WHERE [result].filepath(1) = 'BASELINE'      -- prune: only the BASELINE folder
GROUP BY r.encounter_type, r.result.filepath(1);
/* Note: the canonical form is simply
     SELECT ..., [result].filepath(1) AS part
     FROM OPENROWSET(...) AS [result]
     WHERE [result].filepath(1) = 'BASELINE';
   filename() works the same way to filter to a specific file. */


/* -----------------------------------------------------------------------------
   PATTERN 2b -- Minimal, canonical pruning template (preferred form).
   ----------------------------------------------------------------------------- */
-- SELECT TOP 100 *
-- FROM OPENROWSET(
--         BULK 'standardized/fact_encounter/study_period=*/*.parquet',
--         DATA_SOURCE = 'rwe_lake',
--         FORMAT = 'PARQUET'
--      ) AS e
-- WHERE e.filepath(1) = 'FOLLOWUP'           -- folder-level prune
--   AND e.filename()  = 'part-0001.parquet'; -- file-level prune


/* -----------------------------------------------------------------------------
   PATTERN 3 -- Push filters EARLY so less data flows downstream.
   Filter on a partition/folder first; filter on cheap columns next.
   ----------------------------------------------------------------------------- */
SELECT patient_id, lab_value
FROM dbo.raw_fact_lab_result
WHERE lab_concept = 'HbA1c'                  -- selective predicate first
  AND lab_value BETWEEN 2.0 AND 20.0;


/* -----------------------------------------------------------------------------
   PATTERN 4 -- Sample cheaply during development.
   Use TOP (and/or TABLESAMPLE on the OPENROWSET result) so iterating on a query
   does not scan the whole dataset every run.
   ----------------------------------------------------------------------------- */
SELECT TOP 1000 *
FROM dbo.raw_fact_lab_result;                -- bounded dev probe

-- TABLESAMPLE example (approximate, block-level sampling):
-- SELECT * FROM dbo.raw_fact_lab_result TABLESAMPLE (1 PERCENT);


/* -----------------------------------------------------------------------------
   PATTERN 5 -- CETAS: materialize expensive results to compact Parquet ONCE,
   then query the small output repeatedly instead of re-scanning raw each time.
   Requires the external data source + Parquet file format from script 01.
   Re-running requires DROPping the external table AND deleting its files first.
   ----------------------------------------------------------------------------- */
-- IF OBJECT_ID('dbo.curated_outcome_summary') IS NOT NULL
--     DROP EXTERNAL TABLE dbo.curated_outcome_summary;
-- GO
-- CREATE EXTERNAL TABLE dbo.curated_outcome_summary
-- WITH (
--     LOCATION    = 'curated/outcome_summary/',   -- folder; engine writes Parquet
--     DATA_SOURCE = rwe_lake,
--     FILE_FORMAT = parquet_format
-- )
-- AS
-- SELECT
--     e.exposure_group,
--     COUNT(*)                                   AS n_patients,
--     AVG(o.hba1c_change_12m)                    AS mean_hba1c_change_12m,
--     AVG(CAST(o.achieved_hba1c_under_7 AS FLOAT)) AS prop_hba1c_under_7,
--     AVG(CAST(o.hospitalization_12m   AS FLOAT)) AS hospitalization_rate_12m,
--     AVG(CAST(o.ed_visit_12m          AS FLOAT)) AS ed_visit_rate_12m
-- FROM dbo.cohort_eligible e
-- INNER JOIN dbo.raw_fact_outcome o ON o.patient_id = e.patient_id
-- GROUP BY e.exposure_group;
-- GO
-- Subsequent reads are tiny:
-- SELECT * FROM dbo.curated_outcome_summary;


/* -----------------------------------------------------------------------------
   PATTERN 6 -- Cap spend with a data-processed limit (cost guardrail).
   Set per-query / daily / weekly / monthly TB-scanned limits at the workspace
   level so a runaway query cannot generate a surprise bill. (Run as admin.)
   ----------------------------------------------------------------------------- */
-- EXEC sys.sp_set_data_processed_limit
--      @type           = N'daily',     -- 'query' | 'daily' | 'weekly' | 'monthly'
--      @limit_tb       = 1;            -- terabytes scanned allowed per period

-- Inspect what queries actually scanned (validate the cost story):
-- SELECT TOP 20 *
-- FROM sys.dm_external_data_processed
-- ORDER BY 1 DESC;


/* -----------------------------------------------------------------------------
   SUMMARY CHECKLIST
     [x] No SELECT * in production paths -- project columns.
     [x] Partition/folder layout + FILEPATH()/filename() pruning.
     [x] Selective predicates pushed early.
     [x] Sample (TOP / TABLESAMPLE) while developing.
     [x] CETAS-materialize repeated results to curated/ Parquet.
     [x] Enforce a TB-scanned limit; monitor dm_external_data_processed.
   ----------------------------------------------------------------------------- */
