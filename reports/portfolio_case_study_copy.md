# Case Study: Cloud-Scale Real-World Evidence Cohort Study Using Synthetic EHR Data

> **Synthetic data notice.** This project was built end-to-end on **synthetic EHR data only**. It contains **no PHI**, no real patient records, no proprietary or Truveta data, and no confidential customer information. All results come from a reproducible simulation, are **illustrative only**, and are **not causal proof**.

---

## The Scenario

A simulated life-sciences partner wanted a defensible answer to a comparative-effectiveness-style question: among adults **newly diagnosed with Type 2 Diabetes**, is **initiating a GLP-1 receptor agonist** — versus initiating a non-GLP-1 therapy — **associated with** different 12-month outcomes, primarily change in HbA1c?

The challenge is the one every real-world evidence team faces: EHR data are observational, messy, and full of confounding. This project shows how to go from a vague clinical question to a transparent, reproducible cohort study — and how to communicate the result **without overstating it**.

---

## The Architecture

A pragmatic, cloud-scale data and analytics pipeline:

```
Local synthetic EHR generator (seed = 42)
        ↓
Azure Data Lake Storage Gen2  (raw + curated zones)
        ↓
Parquet  (columnar, partitioned, analytics-ready)
        ↓
Azure Synapse Serverless SQL  (cohort logic at scale, pay-per-query)
        ↓
Python / R analysis  (balance, propensity scores, IPW, regression)
        ↓
Power BI  (interactive cohort + outcomes dashboards)
        ↓
React portfolio site  (public, shareable presentation layer)
```

The design demonstrates a realistic separation of concerns: **engineering** (lake + Parquet + Synapse SQL), **methodology** (Python/R statistical analysis), and **communication** (Power BI + web).

---

## The Methodology

The study uses a **new-user (incident-user) design with target-trial framing** — the gold-standard approach for reducing prevalent-user, immortal-time, and selection biases in observational comparisons.

- **Population:** adults 18+, new T2DM, Type 1 Diabetes excluded, 365-day baseline, no prior GLP-1 use.
- **Index date:** first qualifying diabetes medication order on/after first T2DM diagnosis.
- **Exposure:** GLP-1 initiators vs initiators of Metformin / Insulin / SGLT2 / DPP-4 / Sulfonylurea (active comparator).
- **Outcomes:** primary 12-month HbA1c change; secondary HbA1c < 7%, hospitalization, ED visit, discontinuation (time-to-event with censoring).
- **Confounding control:** standardized mean differences, multivariable regression, propensity scores (logistic), and inverse-probability-of-treatment weighting (IPW), with complete-case and subgroup sensitivity analyses.

---

## The Results (Synthetic)

**Cohort attrition** was fully transparent, from 50,000 synthetic patients down to a **15,710** analytic cohort (5,813 GLP-1; 9,897 comparator).

The methodological story is the highlight:

| Estimate | 12-month HbA1c change (GLP-1 − comparator) |
|---|---:|
| Unadjusted | -0.37% |
| Regression-adjusted | -0.21% (95% CI -0.24 to -0.17) |
| IPW-adjusted | -0.21% (95% CI -0.25 to -0.17) |

GLP-1 initiators were sicker at baseline (obesity 73.4% vs 53.1%; baseline HbA1c 8.09% vs 7.78%), and **the unadjusted comparison overstated the benefit**. After adjustment for measured confounders, roughly half the apparent advantage attenuated — a clean demonstration of **confounding by indication**. Covariate balance improved dramatically (max |SMD| **0.43 → 0.012** after IPW), and results held across sensitivity analyses.

Secondary outcomes added nuance: GLP-1 initiators more often achieved HbA1c < 7% (34.6% vs 31.5%) and had slightly fewer hospitalizations (8.4% vs 9.7%), but **higher medication discontinuation** (42.9% vs 34.9%). The team also surfaced **informative missingness** (30.7% missing follow-up HbA1c) and routine **data-quality issues** (404 flagged), handling both explicitly rather than silently.

---

## Skills Demonstrated

- **RWE methodology:** target-trial emulation, new-user design, active-comparator framing.
- **Causal-inference-aware analysis:** propensity scores, IPW, SMD balance diagnostics, sensitivity analyses — with disciplined, non-causal interpretation.
- **Cloud data engineering:** Azure Data Lake Gen2, Parquet, Synapse Serverless SQL at cohort scale.
- **Statistical programming:** Python and R for cohort construction and outcome modeling.
- **Data quality & missingness handling:** range/uniqueness/temporal checks, informative-missingness diagnosis.
- **Communication:** Power BI dashboards, a React presentation site, and layered written deliverables for technical and non-technical audiences.
- **Reproducibility:** deterministic seed (42), scripted `src/` pipeline, pinned `requirements.txt`.

---

## Deliverables

| Artifact | Purpose |
|---|---|
| Research brief | Full study write-up with findings |
| Technical methods appendix | Reproducible methods and diagnostics |
| Customer enablement guide | Reusable how-to for RWE cohort studies |
| Executive summary | Non-technical stakeholder one-pager |
| Power BI dashboards | Interactive cohort and outcome exploration |
| React portfolio site | Public presentation of the project |
| Results summary + SQL cohort logic | Auto-generated metrics and query documentation |

---

## The Takeaway

This project shows the full arc of credible real-world evidence work: a sharp question, a bias-aware design, scalable cloud engineering, rigorous statistics, and — critically — **honest, non-causal communication**. The result is an **association observed in synthetic data**, presented with the caveats a careful partner analyst would always include.
