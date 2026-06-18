# Scale-Readiness Report

**Synthetic data only — no PHI.** This report assesses whether the synthetic
EHR generator and analysis workflow are ready to scale from 50,000 patients to
1,000,000+ patients (locally and on Azure).

## Test performed

A moderate Parquet run was executed as the intermediate step before any
million-patient run:

```bash
python src/generate_synthetic_ehr.py --patients 250000 --output-dir data/raw_250k \
    --seed 42 --format parquet --chunk-size 50000
```

| Metric | Result |
| --- | --- |
| Source patients | 250,000 |
| Final analytic cohort | 78,455 |
| Generation wall-clock time | ~16.7 s |
| Peak resident memory | ~604 MB |
| Total Parquet output size | ~27 MB (10 tables) |
| Largest table | `fact_encounter` (~8.4 MB, 838,953 rows) |
| Chunks | 5 × 50,000 |

The curated feature build was then run against the Parquet output and round-tripped
back to Parquet successfully (78,455 rows, 34 columns), confirming the
CSV/Parquet read path works identically at scale.

## What worked

- **Chunked generation keeps memory flat.** Memory is bounded by `--chunk-size`,
  not by `--patients`. Peak RSS at 250k (~600 MB) is driven by a single 50k-patient
  chunk plus pandas overhead; it does not grow with total patient count.
- **Parquet output via `ParquetWriter`** writes one row group per chunk against a
  schema locked from the first chunk, so a single file per table is produced
  without holding all rows in memory.
- **Row-count metadata** (`dataset_metadata.json` + per-table `*_metadata.json`)
  is written correctly and validated as non-empty.
- **Fact tables grow independently** at realistic ratios (encounters ≈ 3.4×
  patients; labs ≈ 1.3×; conditions ≈ 0.9×). The analytic cohort scales linearly
  (~31% of source population).
- **Parquet is compact** — ~27 MB for 250k patients (~108 bytes/patient across all
  tables), so storage and Synapse scan costs stay low.

## What failed / required fixing

- No failures in the 250k run. (Earlier development fixes: an `int8` overflow in
  the comorbidity linear predictors — resolved by using default-width integers;
  and a flat attrition funnel — resolved by generating a realistic source
  population with non-eligible patients.)

## Estimated data sizes (extrapolated)

| Patients | Cohort (≈31%) | Parquet total | CSV total (≈) | Gen time (≈) |
| --- | --- | --- | --- | --- |
| 50,000 | ~15,700 | ~5 MB | ~30 MB | ~3 s |
| 250,000 | ~78,000 | ~27 MB | ~160 MB | ~17 s |
| 1,000,000 | ~314,000 | ~110 MB | ~650 MB | ~70 s |

Memory remains ~600 MB–1 GB at 1M with `--chunk-size 100000` (scale the chunk
size down to reduce peak memory further).

## Azure considerations

- **Format:** generate Parquet for the cloud (`--format parquet`). It is the
  native format for Synapse Serverless `OPENROWSET` and ~6× smaller than CSV here.
- **Layout:** upload to ADLS Gen2 medallion zones (`raw → standardized → curated
  → analytics → outputs`) per [`azure/README.md`](../azure/README.md). For 1M+
  patients, consider partitioning large fact tables (e.g., `fact_encounter`) by a
  folder key so Synapse can prune with `FILEPATH()`.
- **Cost:** Synapse Serverless bills per TB scanned. At ~110 MB for 1M patients a
  full scan is negligible; the cost-control patterns in
  `azure/synapse_serverless_sql/09_cost_control_query_patterns.sql` (column
  pruning, `CETAS` materialization of curated outputs, partition pruning) keep it
  that way as data grows.
- **Compute:** no always-on cluster is required; Serverless and on-demand Python
  runs only incur cost while active.

## Recommended next step

The workflow is ready for a 1,000,000-patient Parquet run when desired:

```bash
python src/generate_synthetic_ehr.py --patients 1000000 --output-dir data/raw \
    --seed 42 --format parquet --chunk-size 100000
```

This was **not** run here per instructions (run only on explicit request). Before
a 1M run, ensure ~1 GB free disk for Parquet (or ~6 GB for CSV) and expect ~70 s
generation plus a few minutes for the full analysis.
