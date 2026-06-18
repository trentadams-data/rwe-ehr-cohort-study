# Results Summary (synthetic data)

> All results below come from a **synthetic** data simulation. They are
> illustrative only, contain no PHI, and are **not** causal proof.

## Cohort
- Synthetic source population: **50,000** patients
- Final analytic cohort: **15,710**
- GLP-1 initiators: **5,813**  |  Non-GLP-1 initiators: **9,897**

## Primary outcome — 12-month HbA1c change (GLP-1 minus comparator)
- Unadjusted difference: **-0.37 %**
- Regression-adjusted: **-0.21 %** (95% CI -0.24 to -0.17)
- IPW-adjusted: **-0.21 %** (95% CI -0.25 to -0.17)

After adjustment for measured confounders the apparent GLP-1 advantage
attenuates, illustrating confounding by indication in the unadjusted
comparison.

## Secondary outcomes (12 months)
- Achieved HbA1c < 7%: GLP-1 34.6% vs comparator 31.5%
- Hospitalization: GLP-1 8.4% vs comparator 9.7%
- ED visit: GLP-1 13.9% vs comparator 14.4%
- Medication discontinuation: GLP-1 42.9% vs comparator 34.9%

## Balance & data quality
- Max |SMD| before weighting: **0.431**; after IPW: **0.012**
- Data-quality issues detected: **404**

## Sensitivity analyses (adjusted 12-month HbA1c difference)
- Primary (complete-case, regression-adjusted): -0.21 %
- Exclude advanced CKD: -0.20 %
- Stabilized IPW estimator: -0.21 %

*Methods: SQL/Python cohort construction (new-user design), Standardized mean differences, Multivariable linear regression adjustment, Propensity score estimation (logistic regression), Inverse-probability-of-treatment weighting (IPW), Complete-case and subgroup sensitivity analyses.*

