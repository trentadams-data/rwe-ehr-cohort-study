# Cloud-Scale Real-World Evidence Cohort Study Using Synthetic EHR Data

A portfolio project that simulates how a life-sciences research partner would
request, scope, and execute a real-world evidence (RWE) cohort study against
electronic health record (EHR)-style data — end to end, from a synthetic data
generator through SQL cohort construction, Python statistical analysis, cloud
scaling guidance, and an executive Power BI / web presentation layer.

## ⚠️ Synthetic data disclaimer

**Everything in this repository is synthetic.** All patient records, encounters,
diagnoses, medications, labs, vitals, and outcomes are generated programmatically
by [`src/generate_synthetic_ehr.py`](src/generate_synthetic_ehr.py).

- **No real patient data** of any kind is used.
- **No protected health information (PHI)** is present or produced — no real
  names, addresses, MRNs, phone numbers, emails, SSNs, or real identities.
- This project does **not** use Truveta data, any proprietary EHR dataset, or
  any confidential customer information.
- The figures are designed to be clinically *plausible* and internally
  consistent, but they are **illustrative only** and are **not** clinical
  evidence, benchmarks, or causal proof.

## The simulated scenario

A life-sciences partner asks: among adults **newly diagnosed with Type 2
Diabetes**, do patients who **initiate GLP-1 receptor agonist therapy** have
different 12-month outcomes than comparable patients who **initiate a non-GLP-1
diabetes therapy**?

We answer it the way a real RWE team would: frame a target trial, build an
eligible cohort, define exposure/comparator at an index date, measure baseline
covariates and 12-month outcomes, adjust for confounding, and report results
with careful, non-causal language.

## What's in here

| Path | Purpose |
| --- | --- |
| `src/` | Python: synthetic data generator, feature builder, QA, visual export |
| `sql/` | PostgreSQL-style cohort construction scripts (eligibility → features) |
| `azure/` | Azure Data Lake + Synapse Serverless SQL scaling guidance and views |
| `notebooks/` | Reproducible analysis notebook |
| `docs/` | Research brief, technical methods appendix, enablement guide |
| `reports/` | Executive summary, results summary, portfolio copy, QA reports |
| `visuals/` | Exported charts (PNG) for reports and Power BI |
| `powerbi/` | Power BI dashboard design and demo strategy |
| `data/` | `raw → processed → curated → analytics` (large outputs are git-ignored) |

## Local setup

```bash
# 1. Create and activate a virtual environment
python3 -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Generate a moderate synthetic dataset (CSV, ~50k patients)
python src/generate_synthetic_ehr.py --patients 50000 --output-dir data/raw --seed 42 --format csv

# 4. Build the analysis feature table and run QA
python src/create_analysis_features.py --input-dir data/raw --output-dir data/curated
python src/data_quality_checks.py --input-dir data/raw --curated-dir data/curated --output-dir data/analytics

# 5. Run the statistical analysis and export visuals + portfolio metrics
python src/export_visuals.py --curated-dir data/curated --analytics-dir data/analytics --visuals-dir visuals
```

See [`docs/customer_enablement_guide.md`](docs/customer_enablement_guide.md) for
the full methodology walkthrough.

## Planned Azure scaling

The same workflow scales from a laptop to the cloud without a rewrite:

1. Generate Parquet locally (`--format parquet --chunk-size 100000`).
2. Upload `raw/` to **Azure Data Lake Storage Gen2** (medallion zones:
   `raw → standardized → curated → analytics → outputs`).
3. Query Parquet in place with **Synapse Serverless SQL** (pay-per-query, no
   always-on cluster) using the scripts in `azure/synapse_serverless_sql/`.
4. Run the same Python analysis against curated extracts.
5. Publish static results to **Power BI** (executive demo) and the **React
   portfolio site** (public, static presentation layer).

Cost control, governance, and cleanup notes live in
[`azure/README.md`](azure/README.md). The public site never queries Azure
directly — only static exports are published.

## Reproducibility

Every run is seeded (`--seed`). Row counts and parameters are written to
`*_metadata.json` files next to the generated data so a run can be audited and
reproduced exactly.

---

*Portfolio project by Trent Adams. Synthetic data only — not for clinical use.*
