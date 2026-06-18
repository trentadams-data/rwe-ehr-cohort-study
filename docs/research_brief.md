# Research Brief: Cloud-Scale Real-World Evidence Cohort Study Using Synthetic EHR Data

> **Synthetic data notice.** This project uses **synthetic electronic health record (EHR) data only**. It contains **no PHI**, no real patient records, no proprietary or Truveta data, and no confidential customer information. All numbers below are produced by a reproducible synthetic-data simulation and are **illustrative only — they are not causal proof** and must not be interpreted as clinical evidence.

---

## Executive Summary

A simulated life-sciences partner asked whether adults newly diagnosed with Type 2 Diabetes (T2DM) who **initiate a GLP-1 receptor agonist** have different 12-month outcomes than adults who **initiate a non-GLP-1 diabetes therapy**. To answer this responsibly, we built an end-to-end, cloud-scale real-world evidence (RWE) workflow on **synthetic EHR data** using a **new-user (incident user) design with target-trial framing**.

Key observations from the synthetic simulation:

- In an unadjusted comparison, GLP-1 initiators showed a larger 12-month HbA1c reduction (difference **-0.37%**).
- After adjustment for measured confounders, the apparent advantage **attenuated** to **-0.21%** (regression-adjusted 95% CI -0.24 to -0.17; IPW-adjusted 95% CI -0.25 to -0.17), consistent with **confounding by indication**.
- GLP-1 initiators were sicker at baseline on several axes (more obesity, higher baseline HbA1c), and they also had **higher medication discontinuation** (42.9% vs 34.9%).

The headline takeaway is methodological: in this synthetic setting, naive comparisons overstate the GLP-1 advantage, and careful covariate adjustment materially changes the estimate. This is an association observed in synthetic data, **not** evidence of a causal treatment effect.

---

## Customer Research Question

> Among adults with newly diagnosed T2DM, is **initiation of a GLP-1 receptor agonist** (vs initiation of a non-GLP-1 diabetes therapy) **associated with** different 12-month outcomes — primarily change in HbA1c — after accounting for measured baseline differences?

This is an **observational, comparative-effectiveness-style** question framed for a synthetic methodology demonstration.

---

## Data Source Description (Synthetic EHR)

| Attribute | Description |
|---|---|
| Source | Locally generated **synthetic** EHR dataset (deterministic, seed = 42) |
| Scale | 50,000 synthetic patients |
| Domains | Demographics, diagnoses, medication orders, labs (HbA1c, LDL, eGFR), vitals (BMI, SBP/DBP), encounters, comorbidity flags, socioeconomic risk score |
| PHI | **None.** No real patients, no real records, no proprietary data |
| Purpose | Portfolio demonstration of RWE methodology and cloud-scale data engineering |

The synthetic generator intentionally injects realistic structure (confounding by indication, informative missingness, and data-quality defects) so that the analysis can demonstrate how a methodologist handles these issues.

---

## Study Design

- **New-user (incident user) design** — patients enter at first qualifying diabetes medication order, avoiding prevalent-user bias.
- **Target-trial framing** — eligibility, treatment assignment, and follow-up are specified as if emulating a hypothetical randomized trial, to discipline the design and reduce immortal-time and selection biases.

---

## Cohort Definition

Eligibility criteria (all required):

1. Adults aged **18+** at index.
2. **New (incident) T2DM diagnosis.**
3. **Exclude Type 1 Diabetes (T1DM).**
4. **365 days of baseline observation** before the index date.
5. **Exclude prevalent (prior) GLP-1 use** during the baseline period.

**Index date:** the first qualifying diabetes medication order **on or after** the first recorded T2DM diagnosis.

### Cohort attrition (synthetic)

| Step | Patients |
|---|---:|
| Synthetic source population | 50,000 |
| Adults (18+) | 46,504 |
| New T2DM diagnosis | 21,028 |
| After excluding T1DM | 20,427 |
| Has qualifying index medication | 16,695 |
| **New users (final analytic cohort)** | **15,710** |

Final cohort composition: **GLP-1 initiators 5,813**; **non-GLP-1 initiators 9,897**. Complete-case subset (has a follow-up HbA1c): **n = 10,803**.

---

## Exposure / Comparator Definitions

| Group | Definition |
|---|---|
| **GLP1_INITIATOR** | Index drug is a **GLP-1 receptor agonist** |
| **NON_GLP1_INITIATOR** | Index drug is **Metformin, Insulin, an SGLT2 inhibitor, a DPP-4 inhibitor, or a Sulfonylurea** |

Exposure is assigned **at the index date** based on the index drug and is fixed for the analysis (intention-to-treat-style assignment).

---

## Outcomes

| Type | Outcome |
|---|---|
| **Primary** | 12-month **change in HbA1c (%)** |
| Secondary | Achieved **HbA1c < 7%** at follow-up |
| Secondary | 12-month **hospitalization** |
| Secondary | 12-month **ED visit** |
| Secondary | **Medication discontinuation** (and time to discontinuation, with censoring) |

- **Baseline HbA1c window:** index **-180 to +14 days** (closest value to index).
- **Follow-up HbA1c window:** index **+270 to +455 days** (closest value).

---

## Covariates

Adjustment set:

- **Demographics / context:** age, sex, race, ethnicity, region, insurance type, socioeconomic risk score.
- **Clinical baseline:** BMI, baseline HbA1c, LDL, eGFR, SBP/DBP.
- **Comorbidities:** hypertension, obesity, CKD, CVD, depression.
- **Utilization:** baseline encounter count.

---

## Bias / Confounding Discussion

- **Confounding by indication** is the central threat: clinicians may preferentially start GLP-1 in patients who differ systematically (e.g., more obesity, higher HbA1c). The synthetic data reproduce this, and the unadjusted vs adjusted gap (-0.37% → -0.21%) illustrates it directly.
- **Selection / informative missingness:** follow-up HbA1c is missing for **30.7%** of patients, and missingness is related to utilization and insurance — a non-random pattern that can bias complete-case estimates.
- **Loss to follow-up:** **12.5%**, handled via censoring for time-to-event outcomes.
- **Residual / unmeasured confounding:** adjustment only addresses **measured** covariates; unmeasured factors remain a limitation. This is why no causal claim is made.

---

## Statistical Approach

1. **Standardized mean differences (SMD)** to quantify baseline imbalance.
2. **Multivariable linear regression** adjustment for the primary outcome.
3. **Propensity score estimation** via logistic regression.
4. **Inverse-probability-of-treatment weighting (IPW)**, including a stabilized-weight variant.
5. **Complete-case and subgroup sensitivity analyses.**

---

## Key Synthetic Findings

### Baseline imbalance (GLP-1 vs comparator)

| Covariate | GLP-1 | Comparator | SMD |
|---|---:|---:|---:|
| Obesity | 73.4% | 53.1% | 0.43 |
| Baseline HbA1c | 8.09% | 7.78% | 0.25 |
| Age (yrs) | 56.7 | 58.6 | — |
| CVD | 8.2% | 6.0% | — |

### Primary outcome — 12-month HbA1c change (GLP-1 minus comparator)

| Estimate | Difference | 95% CI |
|---|---:|---|
| Unadjusted | -0.37% | — |
| Regression-adjusted | -0.21% | -0.24 to -0.17 |
| IPW-adjusted | -0.21% | -0.25 to -0.17 |

The apparent GLP-1 advantage **attenuates after adjustment**, consistent with confounding by indication.

### Covariate balance

- Maximum |SMD| **0.43 before weighting → 0.012 after IPW** (excellent balance after weighting).

### Secondary outcomes (12 months)

| Outcome | GLP-1 | Comparator |
|---|---:|---:|
| Achieved HbA1c < 7% | 34.6% | 31.5% |
| Hospitalization | 8.4% | 9.7% |
| ED visit | 13.9% | 14.4% |
| Medication discontinuation | 42.9% | 34.9% |

### Sensitivity analyses (adjusted HbA1c difference)

| Analysis | Difference |
|---|---:|
| Primary | -0.21% |
| Exclude advanced CKD | -0.21% |
| Stabilized IPW | -0.21% |

Estimates are **consistent** across specifications.

---

## Data Quality Observations

| Check | Result |
|---|---|
| Total issues detected | **404** |
| Impossible HbA1c values | 202 |
| Out-of-range BMI values | 202 |
| Duplicate patients | None |
| Missing / invalid exposure | None |
| Negative follow-up time | None |
| Follow-up HbA1c missing | 30.7% (informative) |
| Lost to follow-up | 12.5% |

---

## Limitations

- All findings derive from **synthetic data**; they do not reflect any real population and are **not clinical or causal evidence**.
- Only **measured** confounders are adjusted; **residual confounding** is expected.
- **Informative missingness** in follow-up HbA1c can bias complete-case results.
- Exposure is defined at index only; downstream switching/adherence is captured only via the discontinuation outcome.
- Single synthetic run (seed = 42); generalization beyond the simulation is not claimed.

---

## Recommended Next Analyses

1. **Multiple imputation** for follow-up HbA1c to address informative missingness, compared against complete-case.
2. **Negative-control outcomes** and **quantitative bias analysis** for unmeasured confounding.
3. **Active-comparator refinement** (e.g., GLP-1 vs SGLT2 only) to sharpen clinical interpretability.
4. **Time-to-event modeling** of discontinuation with competing risks.
5. **Subgroup analyses** by baseline HbA1c, obesity, and CKD status.
6. **Sensitivity to the follow-up window** definition and index-date assumptions.
