/* =============================================================================
   01_create_external_data_source.sql
   Azure Synapse Serverless SQL (on-demand)  --  T-SQL
   Endpoint: rwe-synapse-ondemand.sql.azuresynapse.net
   -----------------------------------------------------------------------------
   Synthetic-data note: ALL data referenced is 100% SYNTHETIC. No PHI, no real
   EHR, no proprietary data. Placeholder names/keys only -- do NOT use real keys.
   -----------------------------------------------------------------------------
   Purpose:
     - Create an EXTERNAL DATA SOURCE over the ADLS Gen2 base path.
     - Create an EXTERNAL FILE FORMAT for Parquet.
     - Document the credential approach (Entra ID passthrough / managed identity).
   Run order: 01 first, then 02..09.
   ============================================================================= */

/* -----------------------------------------------------------------------------
   CREDENTIALS -- READ THIS.
   Preferred: Microsoft Entra ID passthrough or the Synapse workspace MANAGED
   IDENTITY. With these, you do NOT create or store any account key / SAS token.
   Grant the caller (or the workspace MSI) the "Storage Blob Data Reader" role on
   the storage account, then OPENROWSET / external data sources just work.

   The DATABASE SCOPED CREDENTIAL below is shown ONLY to document the option.
   It is COMMENTED OUT on purpose. Do NOT paste real keys or SAS tokens here.
   ----------------------------------------------------------------------------- */

-- (Optional, documentation only) Master key is required before creating a
-- database scoped credential. Use a strong, secret value supplied out-of-band.
-- CREATE MASTER KEY ENCRYPTION BY PASSWORD = '<<FAKE-PLACEHOLDER-DO-NOT-USE-REAL>>';

-- (Optional, documentation only) Managed-identity credential -- NO key material.
-- This is the recommended credential if you must name one explicitly.
-- CREATE DATABASE SCOPED CREDENTIAL [rwe_msi_cred]
--   WITH IDENTITY = 'Managed Identity';

-- (Optional, documentation only) SAS-token credential -- shown to be AVOIDED.
-- Prefer Managed Identity above instead of any SAS token.
-- CREATE DATABASE SCOPED CREDENTIAL [rwe_sas_cred]
--   WITH IDENTITY = 'SHARED ACCESS SIGNATURE',
--        SECRET   = '<<FAKE-PLACEHOLDER-SAS-DO-NOT-USE-REAL>>';

/* -----------------------------------------------------------------------------
   EXTERNAL DATA SOURCE over the medallion data lake base path.
   With Entra ID / MSI, no CREDENTIAL clause is needed (passthrough auth).
   If you chose to create [rwe_msi_cred] above, add: , CREDENTIAL = [rwe_msi_cred]
   ----------------------------------------------------------------------------- */
IF NOT EXISTS (SELECT 1 FROM sys.external_data_sources WHERE name = N'rwe_lake')
    CREATE EXTERNAL DATA SOURCE [rwe_lake]
    WITH (
        LOCATION = 'abfss://rwe-ehr@rwesynthdatalake.dfs.core.windows.net'
        -- , CREDENTIAL = [rwe_msi_cred]   -- only if a named credential is used
    );
GO

/* -----------------------------------------------------------------------------
   EXTERNAL FILE FORMAT for Parquet. Reused by external tables / CETAS (script 09).
   OPENROWSET can also take FORMAT='PARQUET' inline without this object.
   ----------------------------------------------------------------------------- */
IF NOT EXISTS (SELECT 1 FROM sys.external_file_formats WHERE name = N'parquet_format')
    CREATE EXTERNAL FILE FORMAT [parquet_format]
    WITH (
        FORMAT_TYPE = PARQUET
    );
GO

/* Verify:
   SELECT name, location FROM sys.external_data_sources;
   SELECT name FROM sys.external_file_formats;
*/
