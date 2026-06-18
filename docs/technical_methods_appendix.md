# Technical Methods Appendix

> **Synthetic data notice.** This appendix documents methods applied to **synthetic EHR data only**. The data contain **no PHI**, no real patient records, no proprietary or Truveta data, and no confidential customer information. Results are produced by a reproducible synthetic-data simulation, are **illustrative only**, and are **not causal proof**. Observational language ("associated with", "after adjustment", "observed") is used throughout by design.

---

## 1. Target Trial Framing

The analysis emulates a hypothetical pragmatic randomized trial to discipline design decisions and reduce common observational biases (immortal-time bias, prevalent-user bias, selection bias). Each protocol element below maps to a trial component: eligibility (enrollment), exposure assignment (randomization analog), index date (time zero), and follow-up (trial period). This is an **emulation** for methodological demonstration on synthetic data, not an actual trial.

---

## 2. Eligibility Criteria

A patient enters the analytic cohort only if **all** of the following hold:

1. Age **≥ 18** at index.
2. **Incident (new) T2DM** diagnosis.
3. **No Type 1 Diabetes** diagnosis (exclusion).
4. **≥ 365 days** of baseline observation before index.
5. **No prevalent (prior) GLP-1 use** during the baseline period.

---

## 3. Exposure Assignment

- **GLP1_INITIATOR**: the index drug is a **GLP-1 receptor agonist**.
- Exposure is assigned **once, at the index date**, based on the qualifying index drug, and is treated as fixed (intention-to-treat-style).

## 4. Comparator Assignment

- **NON_GLP1_INITIATOR**: the index drug is **Metformin, Insulin, an SGLT2 inhibitor, a DPP-4 inhibitor, or a Sulfonylurea**.
- The comparator is an **active comparator** (initiators of an alternative diabetes therapy), which reduces healthy-user and unmeasured-frailty bias relative to a no-treatment comparator.

## 5. Index Date

The **index date (time zero)** is the **first qualifying diabetes medication order on or after the first recorded T2DM diagnosis**. All baseline covariates are measured strictly **before or at** index; all outcomes are measured strictly **after** index.

## 6. Baseline Period

- Window: **365 days before index**.
- **Baseline HbA1c window:** index **-180 to +14 days**; the value **closest to index** is selected.
- Baseline covariates use the most recent qualifying pre-index value where applicable.

## 7. Follow-up Period

- Follow-up extends to **12 months** post-index.
- **Follow-up HbA1c window:** index **+270 to +455 days**; the value **closest to index+365** is selected.

---

## 8. Outcome Definitions

| Outcome | Definition |
|---|---|
| **Primary** | 12-month change in HbA1c (%) = follow-up HbA1c − baseline HbA1c |
| Secondary | Achieved HbA1c < 7% at follow-up (binary) |
| Secondary | Any hospitalization within 12 months (binary) |
| Secondary | Any ED visit within 12 months (binary) |
| Secondary | Medication discontinuation (binary), plus **time to discontinuation** with **censoring** at end of follow-up or loss to follow-up |

---

## 9. Covariate Definitions

- **Demographics / context:** age (continuous, at index), sex, race, ethnicity, region, insurance type, socioeconomic risk score.
- **Clinical baseline:** BMI, baseline HbA1c, LDL, eGFR, SBP, DBP.
- **Comorbidities (binary flags from baseline):** hypertension, obesity, CKD, CVD, depression.
- **Utilization:** baseline encounter count.

All covariates are defined using information available **at or before index** only.

---

## 10. Missing Data Approach

- **Primary analysis:** complete-case for the primary HbA1c outcome (requires non-missing baseline and follow-up HbA1c), yielding **n = 10,803**.
- Follow-up HbA1c is missing for **30.7%** of the cohort, and missingness is **informative** (related to utilization and insurance) — documented as a limitation.
- Recommended extension (not run here): **multiple imputation** under MAR, with comparison to complete-case.

## 11. Censoring Assumptions

- For time-to-event (discontinuation), patients are **censored** at end of 12-month follow-up or at loss to follow-up (**12.5%**).
- Censoring is assumed **non-informative** for the primary time-to-event estimand; this assumption is acknowledged as a limitation given informative missingness elsewhere.

## 12. Bias Considerations

| Bias | Mitigation in design |
|---|---|
| Prevalent-user bias | New-user design; exclude prior GLP-1 use |
| Immortal-time bias | Single index time zero; covariates pre-index, outcomes post-index |
| Confounding by indication | Active comparator + regression adjustment + IPW |
| Selection / informative missingness | Documented; complete-case + recommended imputation |
| Residual / unmeasured confounding | Acknowledged; no causal claim made |

---

## 13. Statistical Methods

1. **Standardized mean differences (SMD)** for all covariates, before and after weighting.
2. **Multivariable linear regression** of HbA1c change on exposure plus the full covariate set.
3. **Propensity score (PS)** estimated by **logistic regression** of exposure on covariates.
4. **Inverse-probability-of-treatment weighting (IPW)** using the PS, with a **stabilized-weight** variant.
5. **Complete-case and subgroup sensitivity analyses.**

### Primary outcome estimates (GLP-1 minus comparator)

| Estimate | Difference | 95% CI |
|---|---:|---|
| Unadjusted | -0.37% | — |
| Regression-adjusted | -0.21% | -0.24 to -0.17 |
| IPW-adjusted | -0.21% | -0.25 to -0.17 |

The advantage **attenuates after adjustment**, consistent with confounding by indication.

## 14. Balance Diagnostics

- **Maximum |SMD|: 0.43 before weighting → 0.012 after IPW.**
- Notable pre-weighting imbalances: obesity (73.4% vs 53.1%, SMD 0.43), baseline HbA1c (8.09% vs 7.78%, SMD 0.25).
- A common threshold of |SMD| < 0.1 is met after IPW for the reported covariates.

## 15. Sensitivity Analyses

| Analysis | Adjusted HbA1c difference |
|---|---:|
| Primary (complete-case, regression-adjusted) | -0.21% |
| Exclude advanced CKD | -0.21% |
| Stabilized IPW estimator | -0.21% |

Estimates are **consistent** across specifications.

## 16. Data Quality Checks

| Check | Result |
|---|---|
| Total issues detected | **404** |
| Impossible HbA1c values | 202 |
| Out-of-range BMI values | 202 |
| Duplicate patients | None |
| Missing / invalid exposure | None |
| Negative follow-up time | None |

Impossible and out-of-range lab/vital values are flagged and handled before analysis.

---

## 17. Reproducibility Notes

- **Deterministic seed:** `seed = 42` controls synthetic generation and any stochastic steps.
- **Pipeline scripts:** under `src/` (synthetic generation, cohort construction, covariate assembly, balance/IPW, outcome models, sensitivity analyses).
- **SQL cohort logic:** documented in `docs/sql_cohort_logic.md`.
- **Environment:** see `requirements.txt` (pandas, numpy, pyarrow, scipy, statsmodels, scikit-learn, matplotlib).
- **Auto-generated results:** `reports/results_summary.md`.
- Running the pipeline with the same seed reproduces the cohort attrition and reported estimates.

## 18. Synthetic Data Limitations

- The data are **entirely synthetic** and do not represent any real population; results are **not** clinical or causal evidence.
- Confounding structure, missingness, and data defects are **injected by design** to demonstrate methodology, so they reflect modeling choices rather than empirical reality.
- A single run (seed = 42) is reported; no claim of external validity is made.
