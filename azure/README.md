# Azure Architecture — Scaling the Synthetic RWE EHR Cohort Study to the Cloud

> **Synthetic-data note:** Every dataset described here is 100% SYNTHETIC, programmatically generated for portfolio/demonstration purposes. There is no real patient data, no PHI, and no proprietary or licensed EHR data of any kind.

This document explains how the local synthetic real-world-evidence (RWE) cohort study —
*adults newly diagnosed with Type 2 Diabetes initiating GLP-1 therapy (`GLP1_INITIATOR`)
vs. non-GLP-1 diabetes therapy (`NON_GLP1_INITIATOR`), 12-month outcomes* — scales from a
laptop to Azure using inexpensive, serverless, pay-per-query components.

---

## 1. Recommended architecture

The pipeline is a **medallion (raw → standardized → curated → analytics → outputs)** data
lake on **ADLS Gen2**, queried by **Azure Synapse Serverless SQL** (no always-on cluster),
analyzed in **Python/R**, visualized in **Power BI**, and surfaced as **static, pre-computed
results** on a public **React portfolio site**.

```
                            SYNTHETIC DATA ONLY — no PHI, no real EHR
  ┌──────────────────────────┐
  │  Local synthetic          │   Python generator produces one Parquet
  │  EHR generator (laptop)   │   file per table (dim_/fact_/analysis_*)
  └────────────┬─────────────┘
               │  az storage / azcopy upload
               ▼
  ┌───────────────────────────────────────────────────────────────────────┐
  │  ADLS Gen2 :  abfss://rwe-ehr@rwesynthdatalake.dfs.core.windows.net     │
  │                                                                         │
  │   raw/          standardized/     curated/        analytics/   outputs/ │
  │   (as-landed)   (typed/cleaned)   (cohort, CETAS)  (feature tbl) (CSV/  │
  │                                                                  Parquet)│
  └───────────────────────────┬─────────────────────────────────────────────┘
                              │  OPENROWSET over Parquet (Entra ID / MSI)
                              ▼
  ┌───────────────────────────────────────────────────────────────────────┐
  │  Azure Synapse Serverless SQL                                           │
  │  endpoint: rwe-synapse-ondemand.sql.azuresynapse.net                    │
  │  Views + cohort logic + CETAS materialization (pay per TB scanned)      │
  └──────────────┬───────────────────────────────────┬──────────────────────┘
                 │                                     │
                 ▼                                     ▼
     ┌────────────────────────┐            ┌────────────────────────┐
     │ Python / R analysis     │            │ Power BI dashboard      │
     │ (stats, survival,       │            │ (IMPORT mode from       │
     │  matching, tables)      │            │  curated/outputs)       │
     └───────────┬────────────┘            └───────────┬────────────┘
                 │  writes pre-computed                 │  publish / export
                 ▼  CSV/JSON/PNG to outputs/            ▼
     ┌─────────────────────────────────────────────────────────────────┐
     │  React portfolio site (static hosting / CDN)                      │
     │  Reads ONLY pre-computed static results (JSON/CSV/PNG/embed)       │
     │  ── DOES NOT query Azure at runtime ──                             │
     └─────────────────────────────────────────────────────────────────┘
```

---

## 2. Why the public React site must NOT query Azure directly

The portfolio site ships **static, pre-computed artifacts** (JSON tables, CSV summaries, PNG
charts, an optional Power BI "publish to web" embed). It never opens a live connection to
Synapse or ADLS. Four reasons:

- **Cost.** Synapse Serverless bills **per terabyte scanned**. A public page that fires a
  query on every visit (or every bot crawl) turns unpredictable traffic into an unpredictable
  bill. Static files served from a CDN cost effectively nothing per view.
- **Governance.** A browser query needs a credential. Any credential shipped to a public
  client is, by definition, exposed. Pre-computing results means **no Azure credential ever
  leaves the build pipeline**, and the synthetic-data boundary stays clean.
- **Maintainability.** Static JSON/CSV is a stable, versioned contract. The site does not
  break when a view is renamed, a path moves, or the serverless endpoint is paused. Analysis
  and presentation are decoupled.
- **Security.** No public attack surface against the data lake, no SQL injection vector, no
  open endpoint to rate-limit or firewall. The lake can keep its firewall closed and rely on
  Entra ID for the few internal users.

**Pattern:** the analysis step exports finished results to `outputs/`; a build job copies those
into the React app's static assets. The site renders them. Azure is touched only at build time.

---

## 3. Organizing the data lake (medallion zones)

All zones live under the base path
`abfss://rwe-ehr@rwesynthdatalake.dfs.core.windows.net`.

| Zone | Folder | Purpose | Contents |
|------|--------|---------|----------|
| Raw | `raw/` | As-landed, immutable | One Parquet per source table: `dim_patient.parquet`, `fact_encounter.parquet`, `fact_condition.parquet`, `fact_medication_order.parquet`, `fact_lab_result.parquet`, `fact_vital_sign.parquet`, `fact_outcome.parquet` |
| Standardized | `standardized/` | Typed, de-duplicated, conformed | Cleaned copies; consistent dtypes, trimmed codes |
| Curated | `curated/` | Cohort + business logic, materialized | CETAS outputs: cohort, baseline, outcomes Parquet |
| Analytics | `analytics/` | Modeling-ready | `analysis_feature_table.parquet` (one row per patient) |
| Outputs | `outputs/` | Presentation artifacts | CSV/JSON/PNG consumed by Power BI and the React site |

Guidance: write once to `raw/` and never edit it; promote data forward zone by zone;
**materialize anything queried repeatedly** (see CETAS in script `09`). For larger data,
partition by a low-cardinality folder key (e.g. `study_period=.../`) so queries can prune.

---

## 4. Querying Parquet with Synapse Serverless

Serverless SQL reads Parquet in place via `OPENROWSET(... FORMAT='PARQUET')`, optionally
against a named `EXTERNAL DATA SOURCE`. There is **no cluster to provision** — you pay only
for data scanned by each query. The scripts in `synapse_serverless_sql/` build, in order:

1. `01_create_external_data_source.sql` — external data source + Parquet file format + credential note
2. `02_create_raw_views.sql` — one view per raw Parquet table
3. `03_create_cohort_views.sql` — cohort eligibility, index date, exposure_group
4. `04_create_analysis_feature_view.sql` — wide feature view over `analytics/`
5. `05_cohort_attrition.sql` — attrition counts, one row per step
6. `06_baseline_characteristics.sql` — baseline table by `exposure_group`
7. `07_outcome_summaries.sql` — 12-month outcomes by `exposure_group`
8. `08_data_quality_checks.sql` — QC: duplicates, impossible values, missing keys
9. `09_cost_control_query_patterns.sql` — pruning, column projection, CETAS, sampling

Credentials use **Microsoft Entra ID passthrough / managed identity**, never account keys
(see script `01`).

---

## 5. Controlling costs

- **Pay per TB scanned.** The dominant lever is *how much Parquet each query reads*. Parquet's
  columnar layout means selecting fewer columns and filtering on partition folders scans less.
- **Never `SELECT *`** in production views/queries — project only needed columns (script `09`).
- **Prune by filepath/partition** with `FILEPATH()`/`filename()` so a query touches only
  relevant folders (script `09`).
- **Materialize with CETAS.** For results you read more than once (cohort, baseline, outcomes),
  `CREATE EXTERNAL TABLE AS SELECT` to compact Parquet in `curated/`, then query the small
  output instead of re-scanning raw every time (script `09`).
- **Sample during development** (`TABLESAMPLE` / `TOP`) so iteration is cheap.
- **Set a Synapse cost-control budget**: per-query / daily / weekly / monthly TB limits via the
  Synapse workspace settings (`sys.sp_set_data_processed_limit`), so a runaway query is capped.
- **Cool/Archive tiers** for `raw/` once promoted; lifecycle-manage older blobs.

## 6. Avoiding always-on compute

- **Serverless SQL has no idle cost** — there is no pool to keep running; you are billed only
  per query. This is the main reason serverless is preferred over a dedicated SQL pool here.
- **Do not provision a dedicated SQL pool or Spark pool** unless a workload truly needs it; if
  you ever do, **pause it** when idle (`az synapse sql pool pause`).
- **Power BI uses IMPORT mode** (scheduled refresh) rather than DirectQuery, so dashboards do
  not hit serverless on every interaction.
- **The React site is static** (Section 2), so it generates zero compute at view time.

---

## 7. Uploading data (az CLI / azcopy)

> Placeholders only — no real credentials. Authenticate with Entra ID (`az login`) or a
> short-lived, locally-scoped token; never embed account keys.

```bash
# Log in with your Entra ID identity (no keys in scripts).
az login

# Option A: az storage (per-file upload to the raw zone)
az storage blob upload \
  --account-name rwesynthdatalake \
  --container-name rwe-ehr \
  --name raw/dim_patient.parquet \
  --file ./data/raw/dim_patient.parquet \
  --auth-mode login \
  --overwrite

# Option B: azcopy (recursive upload of the whole raw zone, faster for many files)
# azcopy uses your az login session; the URL contains NO SAS token here on purpose.
azcopy copy "./data/raw/*" \
  "https://rwesynthdatalake.dfs.core.windows.net/rwe-ehr/raw/" \
  --recursive=true

# Promote the modeling table to the analytics zone
az storage blob upload \
  --account-name rwesynthdatalake \
  --container-name rwe-ehr \
  --name analytics/analysis_feature_table.parquet \
  --file ./data/analytics/analysis_feature_table.parquet \
  --auth-mode login \
  --overwrite
```

---

## 8. Cleaning up resources

### az CLI examples (placeholder names)

```bash
# Pause anything that could accrue idle cost (only if a dedicated pool was ever created).
az synapse sql pool pause \
  --name rwe-dedicated-pool \
  --workspace-name rwe-synapse \
  --resource-group rwe-rg

# Delete only the synthetic data (keeps the account/workspace for reuse).
az storage blob delete-batch \
  --account-name rwesynthdatalake \
  --source rwe-ehr \
  --pattern "raw/*" \
  --auth-mode login

# Tear down the whole sandbox in one shot when finished.
az group delete --name rwe-rg --yes --no-wait
```

### Teardown checklist

- [ ] Confirm any wanted results are already exported to `outputs/` (and copied into the site repo).
- [ ] Pause / delete any dedicated SQL pool or Spark pool (serverless needs nothing).
- [ ] Remove or downtier blobs in `raw/`, `standardized/`, `curated/`, `analytics/` if not needed.
- [ ] Drop CETAS external tables and their backing Parquet in `curated/`.
- [ ] Delete the serverless database objects (views, external data source, file format, credentials).
- [ ] Remove the Synapse workspace if no longer demoing.
- [ ] Delete the storage account (or the whole resource group `rwe-rg`).
- [ ] Verify in Cost Management that nothing is still billing.

---

## 9. Case-study paragraph (quotable)

> This RWE cohort study runs on a fully serverless, pay-per-query Azure architecture. Synthetic
> EHR Parquet tables land in an ADLS Gen2 data lake organized into medallion zones
> (raw → standardized → curated → analytics → outputs). Azure Synapse Serverless SQL queries
> the Parquet in place — no always-on cluster — applying the cohort definition (newly diagnosed
> Type 2 Diabetes adults initiating GLP-1 vs. non-GLP-1 therapy) and producing baseline,
> outcome, and data-quality tables. Costs are controlled through partition pruning, column
> projection, and CETAS materialization, with a TB-scanned budget cap. Python/R perform the
> statistical analysis and export pre-computed results, which a Power BI dashboard and a static
> React portfolio site present without ever querying Azure at runtime — keeping the public
> surface cheap, secure, and credential-free. All data is synthetic; no PHI is involved.
