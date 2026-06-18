# Executive Summary

### Cloud-Scale Real-World Evidence Cohort Study Using Synthetic EHR Data

> **Synthetic data notice.** This study uses **synthetic EHR data only** — **no PHI**, no real patient records, no proprietary or Truveta data, and no confidential customer information. All figures are from a reproducible simulation, are **illustrative only**, and are **not causal proof**.

---

## The Question

A simulated life-sciences partner asked: among adults **newly diagnosed with Type 2 Diabetes (T2DM)**, is **starting a GLP-1 receptor agonist** — compared with starting a non-GLP-1 diabetes therapy — **associated with** different 12-month outcomes, primarily change in HbA1c?

## What We Did

We built an end-to-end real-world evidence (RWE) workflow on **synthetic** EHR data:

- **New-user design with target-trial framing** to avoid common observational pitfalls.
- A clearly defined population: adults 18+, new T2DM, excluding Type 1 Diabetes, with one year of baseline history and no prior GLP-1 use.
- Careful covariate adjustment using regression, **propensity scores**, and **inverse-probability-of-treatment weighting (IPW)**, plus sensitivity analyses.

From a synthetic source population of **50,000**, the final analytic cohort was **15,710** patients (**5,813** GLP-1 initiators; **9,897** non-GLP-1 initiators).

## Headline Findings (Synthetic)

- **Before adjustment**, GLP-1 initiators showed a larger 12-month HbA1c reduction: **-0.37%**.
- **After adjustment**, this narrowed to **-0.21%** (regression 95% CI -0.24 to -0.17; IPW 95% CI -0.25 to -0.17).
- GLP-1 initiators started **sicker** (obesity 73.4% vs 53.1%; baseline HbA1c 8.09% vs 7.78%), and the statistical methods balanced these differences well (max imbalance fell from **0.43 to 0.012** after weighting).
- **Secondary outcomes:** achieved HbA1c < 7% 34.6% vs 31.5%; hospitalization 8.4% vs 9.7%; ED visit 13.9% vs 14.4%; **medication discontinuation higher in GLP-1 (42.9% vs 34.9%)**.

## What It Means (Carefully)

In this synthetic dataset, GLP-1 initiation was **associated with** a modest additional HbA1c reduction after accounting for measured baseline differences. Importantly, **the unadjusted picture overstated the benefit** — once we adjusted for the fact that GLP-1 patients were sicker at baseline (**confounding by indication**), roughly half the apparent advantage disappeared. The higher discontinuation among GLP-1 initiators is a noteworthy signal for real-world tolerability questions.

This is an **observed association in synthetic data**, **not** evidence that GLP-1 therapy causes better outcomes.

## Caveats

- Data are **entirely synthetic**; results are not clinical or causal evidence.
- Adjustment covers **measured** factors only — **residual confounding** remains.
- Follow-up HbA1c was **missing for 30.7%** of patients in a non-random ("informative") pattern; 12.5% were lost to follow-up.
- Routine data-quality screening flagged **404 issues** (impossible HbA1c and out-of-range BMI), which were handled before analysis.

## Next Steps

1. **Multiple imputation** to address informative missingness.
2. **Quantitative bias analysis** and negative-control outcomes for unmeasured confounding.
3. **Sharper active comparator** (e.g., GLP-1 vs SGLT2) for clinical relevance.
4. **Time-to-event analysis** of discontinuation with competing risks.
5. **Pre-specified subgroups** (baseline HbA1c, obesity, CKD).
