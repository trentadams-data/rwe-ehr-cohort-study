# Power BI Report Design — RWE GLP-1 Cohort Study

This folder documents the **interactive executive layer** for the synthetic
real-world-evidence (RWE) cohort study. Power BI is used for guided,
interactive executive walkthroughs of the study results. It is **not** the
public presentation surface — the public React portfolio site ships static
exports (PNG + small JSON/CSV), and Power BI is opened for live demos only.

> ## ⚠️ Synthetic data only — no PHI
>
> Every value rendered in this report is **synthetic**, generated
> programmatically for a portfolio simulation. There are **no real patients**
> and **no protected health information (PHI)** — no names, MRNs, addresses, or
> real identities. This project uses **no Truveta data**, no proprietary EHR
> dataset, and no confidential customer information. The results are
> clinically *plausible* and internally consistent but are **illustrative
> only** — not clinical evidence, not benchmarks, and not causal proof.

---

## 1. Data model

Power BI imports the small, pre-aggregated **analytics extracts** produced by
the Python analysis layer. Nothing in this report does its own statistics — the
heavy lifting (cohort construction, propensity scoring, regression, IPW) happens
upstream in SQL/Python, and Power BI consumes the curated summary tables.

### Source tables (from `data/analytics/` and `data/curated/`)

| Table (Power BI name)     | Source file                                  | Grain                          | Use |
| ------------------------- | -------------------------------------------- | ------------------------------ | --- |
| `Headline`                | `data/analytics/portfolio_metrics.json` (`headline`) | one row (KPIs)         | Executive cards |
| `CohortAttrition`         | `data/analytics/portfolio_metrics.json` (`cohort_attrition`) | one row per funnel step | Attrition funnel |
| `BaselineCharacteristics` | `data/analytics/baseline_characteristics.csv` | one row per covariate         | Baseline table + SMD |
| `SmdBalance`              | `data/analytics/smd_balance.csv`             | one row per covariate          | Love plot |
| `OutcomeSummary`          | `data/analytics/outcome_summary.csv`         | one row per outcome            | Outcome bars |
| `Sensitivity`             | `portfolio_metrics.json` (`sensitivity`)     | one row per analysis           | Forest plot |
| `Missingness`             | `portfolio_metrics.json` (`missingness`)     | one row per field              | Data quality |
| `DataQuality`             | `data/analytics/data_quality_summary.csv`    | one row per QA check           | Data quality |
| `PropensityHist`          | `portfolio_metrics.json` (`propensity_hist`) | one row per bin × group        | PS overlap |
| `BaselineHba1cHist`       | `portfolio_metrics.json` (`baseline_hba1c_hist`) | one row per bin × group    | Baseline distribution |

### Modeling notes
- Keep `OutcomeSummary` and `BaselineCharacteristics` **unpivoted to long
  format** (`group` ∈ {GLP-1, Comparator}) so a single bar/column visual can be
  driven by a `Group` legend. The CSVs ship wide; unpivot the `glp1` /
  `comparator` columns in Power Query.
- Add a small disconnected **`Labels`** table for display names and units so the
  same covariate `key` can drive joins while the report shows friendly labels.
- No relationships are strictly required if you build one page per table, but a
  shared `Group` dimension (GLP-1 / Comparator) and a `Covariate` dimension keep
  cross-filtering clean.

---

## 2. Report pages

Seven pages, ordered for an executive narrative: *what we found → who was
studied → was the comparison fair → what changed → can we trust it → how we did
it.*

### Page 1 — Executive summary
**Purpose:** the one screen a sponsor sees first.

- **KPI cards** (from `Headline`):
  - Final analytic cohort (`final_analytic_cohort` = 15,710)
  - GLP-1 vs comparator counts (5,813 / 9,897)
  - Adjusted 12-month HbA1c difference (`-0.208 %`) with 95% CI label
  - 12-month hospitalization rate, both arms (8.4% vs 9.7%)
  - Max |SMD| after weighting (balance quality)
- **Visuals:** one outcome bar chart (HbA1c<7% achievement and hospitalization),
  one callout text box stating *synthetic data / not causal*.
- **Measures used:** `Adjusted HbA1c Difference`, `Adjusted HbA1c Diff Label`,
  `Hospitalization Rate (GLP-1)`, `Max SMD After`, `Pct Achieving HbA1c<7`.

### Page 2 — Cohort attrition
**Purpose:** show how the source population was filtered to the analytic cohort.

- **Funnel visual** on `CohortAttrition` (step → count), ordered
  `source_population (50,000) → adults_18plus → new_t2dm → exclude_t1dm →
  has_index_medication → new_user → final_analytic_cohort (15,710)`.
- **Companion table:** step, count, % retained from prior step, % of source.
- **Measures:** `Cohort Count`, `Pct of Source`, `Step Retention %`.

### Page 3 — Baseline characteristics
**Purpose:** the "Table 1" comparing arms before adjustment.

- **Matrix visual** on `BaselineCharacteristics`: rows = covariate, columns =
  GLP-1 / Comparator / SMD; conditional formatting flags `|SMD| ≥ 0.1`.
- **Slicer:** continuous vs binary covariate `type`.
- **Visual cue:** highlight imbalanced covariates (e.g., obesity 73.4% vs 53.1%,
  BMI, baseline HbA1c) that motivate adjustment.
- **Measures:** `Mean (GLP-1)`, `Mean (Comparator)`, `SMD`, `Imbalanced Flag`.

### Page 4 — Outcomes
**Purpose:** the 12-month results, unadjusted and adjusted.

- **Clustered bar** on long-format `OutcomeSummary` (legend = `Group`):
  hospitalization, ED visit, medication discontinuation, achieved HbA1c<7%.
- **Forest plot** (from `Sensitivity`): adjusted HbA1c difference with CIs across
  primary / exclude-advanced-CKD / stabilized-IPW analyses.
- **Annotations:** "adjusted", "complete-case", "not causal" framing.
- **Measures:** `Pct Achieving HbA1c<7`, `Hospitalization Rate (GLP-1)`,
  `Hospitalization Rate (Comparator)`, `Adjusted HbA1c Difference`.

### Page 5 — Propensity score balance
**Purpose:** show the comparison was made fair.

- **Love plot:** `SmdBalance` before vs after, with reference lines at 0.1 and
  0.25. Before weighting max |SMD| ≈ 0.431 (obesity); after ≈ 0.012.
- **Overlap histogram:** `PropensityHist`, GLP-1 vs comparator densities across
  PS bins — demonstrates positivity/common support.
- **Measures:** `Max SMD Before`, `Max SMD After`, `Covariates Above 0.1`.

### Page 6 — Data quality
**Purpose:** transparency on completeness and validation.

- **Bar chart** on `DataQuality` (check_name → issue_count); detail tooltip from
  the `detail` column (e.g., impossible HbA1c = 202, out-of-range BMI = 202).
- **Missingness chart** on `Missingness` (follow-up HbA1c 30.7%, lost to
  follow-up 12.5%, baseline HbA1c 0.7%, baseline BMI 1.1%).
- **KPI card:** total data quality issues detected (`Headline` = 404).
- **Measures:** `Total DQ Issues`, `Pct Missing`, `Follow-up Completeness`.

### Page 7 — Methods appendix
**Purpose:** the "how" for technical reviewers.

- **Text panels** describing the new-user design, target-trial framing, SMD
  balance assessment, multivariable regression, propensity scoring (logistic),
  IPW, and complete-case/subgroup sensitivity analyses (from `methods_used`).
- **Full sensitivity table** (`Sensitivity`) with estimates and CIs.
- **Disclaimer panel** (verbatim from `synthetic_data_disclaimer`).

---

## 3. Example DAX measures

These assume the imported tables described above. `Headline` is a single-row
table; the outcome/baseline tables may be wide or long depending on your Power
Query unpivot. Adjust column references to your final model.

```DAX
-- Final analytic cohort size
Cohort Count = SUM ( CohortAttrition[count] )

-- Headline adjusted HbA1c difference (single-row KPI table)
Adjusted HbA1c Difference = SELECTEDVALUE ( Headline[adjusted_hba1c_difference] )

-- Pretty KPI label, e.g. "-0.21 % (95% CI -0.24, -0.17)"
Adjusted HbA1c Diff Label =
VAR Est = [Adjusted HbA1c Difference]
VAR Lo  = SELECTEDVALUE ( Sensitivity[adjusted_ols_ci_low] )
VAR Hi  = SELECTEDVALUE ( Sensitivity[adjusted_ols_ci_high] )
RETURN
    FORMAT ( Est, "0.00" ) & " % (95% CI " &
    FORMAT ( Lo, "0.00" ) & ", " & FORMAT ( Hi, "0.00" ) & ")"

-- 12-month hospitalization rate for the GLP-1 arm (long-format outcomes)
Hospitalization Rate (GLP-1) =
CALCULATE (
    SUM ( OutcomeSummary[value] ),
    OutcomeSummary[outcome] = "hospitalization_12m",
    OutcomeSummary[group]   = "glp1"
)

-- % achieving HbA1c < 7 at 12 months (selected arm via slicer)
Pct Achieving HbA1c<7 =
CALCULATE (
    SUM ( OutcomeSummary[value] ),
    OutcomeSummary[outcome] = "achieved_hba1c_under_7"
)

-- Worst residual imbalance after weighting (balance quality KPI)
Max SMD After = MAX ( SmdBalance[after] )

-- Worst imbalance before weighting (for the Love plot title)
Max SMD Before = MAX ( SmdBalance[before] )

-- Count of covariates still imbalanced after weighting
Covariates Above 0.1 =
COUNTROWS ( FILTER ( SmdBalance, ABS ( SmdBalance[after] ) >= 0.1 ) )

-- Table-1 imbalance flag for conditional formatting
Imbalanced Flag =
IF ( ABS ( SELECTEDVALUE ( BaselineCharacteristics[smd] ) ) >= 0.1, "⚠", "" )

-- Funnel step retention vs. the source population
Pct of Source =
DIVIDE (
    [Cohort Count],
    CALCULATE ( SUM ( CohortAttrition[count] ),
                CohortAttrition[step] = "source_population" )
)

-- Total data quality issues across all checks
Total DQ Issues = SUM ( DataQuality[issue_count] )
```

---

## 4. Data sources & connectivity (Import vs DirectQuery)

The report has **two supported source modes**, both feeding the same model:

1. **Local curated extracts (default for this portfolio).** Import the CSV/JSON
   files in `data/analytics/` (and Parquet from `data/curated/` if a larger
   extract is needed). These are tiny aggregate tables — kilobytes — so import
   is instant and the `.pbix` is fully self-contained.
2. **At scale: Synapse Serverless SQL views.** When the underlying data lives in
   Azure Data Lake Storage Gen2, the same summary tables are exposed as
   **Synapse Serverless SQL views** (see
   `azure/synapse_serverless_sql/05–08_*.sql` for attrition, baseline, outcome,
   and data-quality views). Power BI can connect to these views to refresh the
   curated extracts directly from the lake.

### Import vs DirectQuery tradeoffs

| | **Import (recommended)** | **DirectQuery** |
| --- | --- | --- |
| Performance | Sub-second; everything in memory | Every interaction hits the source |
| Offline demo | Works with no cloud | Requires a live, awake endpoint |
| Cost | Zero query cost after refresh | Each visual interaction = a billed Serverless query |
| Freshness | As of last refresh | Live |
| Fit here | ✅ Small aggregates, demo cadence | ❌ Re-bills on every click; overkill for KB-scale tables |

**Recommendation: Import.** The analytics tables are pre-aggregated and small,
demos are scheduled (not continuous), and import keeps query cost at zero and
the demo resilient to network/cloud state. DirectQuery would re-bill Synapse on
every slicer click for no benefit at this data size — reserve it only for
hypothetical drill-through into row-level lake data, which this report does not
need.

---

## 5. Refresh approach

- **Local extracts:** refreshed by re-running the Python pipeline
  (`src/export_visuals.py`), which regenerates `data/analytics/*`. Then refresh
  the `.pbix` in Power BI Desktop. This is the normal path.
- **Cloud extracts (Synapse views):** refresh **only when preparing a demo**.
  There is **no always-on connection and no scheduled gateway refresh** pointed
  at live cloud compute. If the report is published to the Power BI Service, any
  scheduled refresh is configured to pull from the **curated extracts**, not to
  hold an open DirectQuery connection.
- **Principle:** refresh is an explicit, on-demand act tied to a demo or a new
  pipeline run — never a standing background process consuming cloud spend.

---

## 6. Live demo approach

A live interactive walkthrough is **provisioned just-in-time and torn down
afterward**:

1. **Activate cloud (only if a live-lake demo is requested).** Bring up the
   Azure Data Lake + Synapse Serverless resources per `azure/README.md`.
   Serverless SQL is pay-per-query, so there is no idle cluster cost.
2. **Refresh the curated extracts** from the Synapse views into the `.pbix`
   (or refresh the published dataset once).
3. **Walk the seven pages live** — slice by covariate type, toggle outcomes,
   filter the Love plot — all served from the in-memory import, so interaction
   is instant and incurs no per-click cloud cost.
4. **Tear down.** After the demo, delete/disable the Azure resources so cost
   returns to zero. The `.pbix` retains the last refreshed snapshot for offline
   replay.

For most walkthroughs no cloud is needed at all: the committed
`data/analytics/` extracts already drive every page.

---

## 7. Screenshot / static export approach

The public React portfolio site shows **static exports**, never a live Power BI
or Azure connection (see §8). Two complementary export paths:

- **Figures (preferred for the public site):** the Python layer already exports
  publication-quality PNGs to `visuals/` (e.g.,
  `cohort_attrition_funnel.png`, `smd_balance_before_after.png`,
  `adjusted_hba1c_change.png`, `propensity_score_distribution.png`). The site
  and reports embed these directly — they are reproducible, versioned, and match
  the Power BI visuals one-to-one because both read the same `data/analytics/`
  tables.
- **Power BI page screenshots:** for executive decks, export pages via
  **File → Export → PDF**, or use **Export to PowerPoint** / a full-page
  snapshot, then crop to PNG. Store demo screenshots under `reports/` (or a
  `powerbi/screenshots/` subfolder) and reference them from the static site.

Either way, what ships publicly is a **flat image**, decoupled from live
compute.

---

## 8. Why the public site is decoupled from live cloud

The public React site deliberately does **not** query Azure or Power BI at
runtime:

- **Cost:** no idle cloud spend and no per-visit query billing from anonymous
  public traffic.
- **Governance:** no public endpoint exposed to a data backend; the only thing
  published is reviewed, synthetic, aggregate output.
- **Maintainability:** static exports can't break on a credential rotation,
  a paused capacity, or a torn-down demo environment — the portfolio stays up
  regardless of cloud state.

Power BI fills the gap between flat screenshots and live cloud: an **interactive
executive layer** that runs on small imported extracts, with cloud activated
only for the rare live-lake demo and torn down immediately after.

---

*Synthetic data only — not for clinical use. No PHI. No proprietary or Truveta
data.*
