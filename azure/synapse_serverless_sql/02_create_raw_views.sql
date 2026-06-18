/* =============================================================================
   02_create_raw_views.sql
   Azure Synapse Serverless SQL (on-demand)  --  T-SQL
   -----------------------------------------------------------------------------
   Synthetic-data note: ALL data is 100% SYNTHETIC. No PHI, no real EHR.
   -----------------------------------------------------------------------------
   Purpose:
     One VIEW per raw Parquet table in raw/, via OPENROWSET over the external
     data source [rwe_lake] (created in 01). Columns are projected explicitly and
     typed via WITH (...) so downstream scripts get stable, predictable schemas.
   Depends on: 01_create_external_data_source.sql
   ============================================================================= */

------------------------------------------------------------------------------
-- dim_patient
------------------------------------------------------------------------------
CREATE OR ALTER VIEW dbo.raw_dim_patient AS
SELECT
    r.patient_id,
    r.birth_year,
    r.age_at_index,
    r.sex,
    r.race,
    r.ethnicity,
    r.region,
    r.insurance_type,
    r.socioeconomic_risk_score,
    r.observation_start_date,
    r.observation_end_date
FROM OPENROWSET(
        BULK 'raw/dim_patient.parquet',
        DATA_SOURCE = 'rwe_lake',
        FORMAT = 'PARQUET'
     ) WITH (
        patient_id               VARCHAR(64),
        birth_year               INT,
        age_at_index             INT,
        sex                      VARCHAR(16),
        race                     VARCHAR(64),
        ethnicity                VARCHAR(64),
        region                   VARCHAR(64),
        insurance_type           VARCHAR(64),
        socioeconomic_risk_score FLOAT,
        observation_start_date   DATE,
        observation_end_date     DATE
     ) AS r;
GO

------------------------------------------------------------------------------
-- fact_encounter
------------------------------------------------------------------------------
CREATE OR ALTER VIEW dbo.raw_fact_encounter AS
SELECT
    r.patient_id,
    r.encounter_id,
    r.encounter_date,
    r.encounter_type,
    r.study_period
FROM OPENROWSET(
        BULK 'raw/fact_encounter.parquet',
        DATA_SOURCE = 'rwe_lake',
        FORMAT = 'PARQUET'
     ) WITH (
        patient_id     VARCHAR(64),
        encounter_id   VARCHAR(64),
        encounter_date DATE,
        encounter_type VARCHAR(64),
        study_period   VARCHAR(32)
     ) AS r;
GO

------------------------------------------------------------------------------
-- fact_condition
------------------------------------------------------------------------------
CREATE OR ALTER VIEW dbo.raw_fact_condition AS
SELECT
    r.patient_id,
    r.condition_id,
    r.condition_code,
    r.condition_concept,
    r.condition_date
FROM OPENROWSET(
        BULK 'raw/fact_condition.parquet',
        DATA_SOURCE = 'rwe_lake',
        FORMAT = 'PARQUET'
     ) WITH (
        patient_id        VARCHAR(64),
        condition_id      VARCHAR(64),
        condition_code    VARCHAR(64),
        condition_concept VARCHAR(256),
        condition_date    DATE
     ) AS r;
GO

------------------------------------------------------------------------------
-- fact_medication_order
------------------------------------------------------------------------------
CREATE OR ALTER VIEW dbo.raw_fact_medication_order AS
SELECT
    r.patient_id,
    r.medication_order_id,
    r.medication_concept,
    r.medication_code,
    r.order_date,
    r.is_index_medication
FROM OPENROWSET(
        BULK 'raw/fact_medication_order.parquet',
        DATA_SOURCE = 'rwe_lake',
        FORMAT = 'PARQUET'
     ) WITH (
        patient_id          VARCHAR(64),
        medication_order_id VARCHAR(64),
        medication_concept  VARCHAR(256),
        medication_code     VARCHAR(64),
        order_date          DATE,
        is_index_medication BIT
     ) AS r;
GO

------------------------------------------------------------------------------
-- fact_lab_result
------------------------------------------------------------------------------
CREATE OR ALTER VIEW dbo.raw_fact_lab_result AS
SELECT
    r.patient_id,
    r.lab_result_id,
    r.lab_concept,
    r.lab_code,
    r.lab_date,
    r.lab_value,
    r.lab_unit
FROM OPENROWSET(
        BULK 'raw/fact_lab_result.parquet',
        DATA_SOURCE = 'rwe_lake',
        FORMAT = 'PARQUET'
     ) WITH (
        patient_id    VARCHAR(64),
        lab_result_id VARCHAR(64),
        lab_concept   VARCHAR(256),
        lab_code      VARCHAR(64),
        lab_date      DATE,
        lab_value     FLOAT,
        lab_unit      VARCHAR(32)
     ) AS r;
GO

------------------------------------------------------------------------------
-- fact_vital_sign
------------------------------------------------------------------------------
CREATE OR ALTER VIEW dbo.raw_fact_vital_sign AS
SELECT
    r.patient_id,
    r.vital_sign_id,
    r.vital_concept,
    r.vital_code,
    r.vital_date,
    r.vital_value,
    r.vital_unit
FROM OPENROWSET(
        BULK 'raw/fact_vital_sign.parquet',
        DATA_SOURCE = 'rwe_lake',
        FORMAT = 'PARQUET'
     ) WITH (
        patient_id    VARCHAR(64),
        vital_sign_id VARCHAR(64),
        vital_concept VARCHAR(256),
        vital_code    VARCHAR(64),
        vital_date    DATE,
        vital_value   FLOAT,
        vital_unit    VARCHAR(32)
     ) AS r;
GO

------------------------------------------------------------------------------
-- fact_outcome
------------------------------------------------------------------------------
CREATE OR ALTER VIEW dbo.raw_fact_outcome AS
SELECT
    r.patient_id,
    r.hba1c_change_12m,
    r.achieved_hba1c_under_7,
    r.ed_visit_12m,
    r.hospitalization_12m,
    r.medication_discontinuation_12m,
    r.time_to_discontinuation_days,
    r.censoring_flag,
    r.lost_to_followup
FROM OPENROWSET(
        BULK 'raw/fact_outcome.parquet',
        DATA_SOURCE = 'rwe_lake',
        FORMAT = 'PARQUET'
     ) WITH (
        patient_id                     VARCHAR(64),
        hba1c_change_12m               FLOAT,
        achieved_hba1c_under_7         BIT,
        ed_visit_12m                   BIT,
        hospitalization_12m            BIT,
        medication_discontinuation_12m BIT,
        time_to_discontinuation_days   INT,
        censoring_flag                 BIT,
        lost_to_followup               BIT
     ) AS r;
GO

/* Smoke test (cheap):
   SELECT TOP 5 * FROM dbo.raw_dim_patient;
   SELECT COUNT(*) FROM dbo.raw_fact_outcome;
*/
