"""
Central configuration for the synthetic RWE / EHR cohort study.

Everything here is SYNTHETIC. The vocabularies, distributions, and coefficients
below are designed to produce clinically *plausible* data — they are not derived
from any real patient dataset and must never be treated as clinical evidence.

The generator (`generate_synthetic_ehr.py`) and the SQL/analysis layers all read
their concept names and study windows from this module so that the table schema,
the SQL scripts, and the Python analysis stay in sync.
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# Study design constants
# ---------------------------------------------------------------------------

STUDY_START = "2018-01-01"          # earliest possible observation start
STUDY_END = "2023-12-31"            # latest possible observation end / data cut

MIN_ADULT_AGE = 18                  # eligibility: adults only
BASELINE_LOOKBACK_DAYS = 365        # required prior observation before index

# Baseline HbA1c window relative to index date (days)
BASELINE_HBA1C_WINDOW = (-180, 14)
# Follow-up HbA1c window relative to index date (days), ~12 months
FOLLOWUP_HBA1C_WINDOW = (270, 455)
FOLLOWUP_DAYS = 365                 # nominal follow-up horizon for outcomes

# ---------------------------------------------------------------------------
# Concept vocabularies (synthetic codes — NOT real coding systems)
# ---------------------------------------------------------------------------
# Codes are prefixed (SYN-) to make it unmistakable that they are fabricated.

CONDITION_CONCEPTS = {
    "Type 2 Diabetes": "SYN-CND-T2DM",
    "Type 1 Diabetes": "SYN-CND-T1DM",
    "Hypertension": "SYN-CND-HTN",
    "Obesity": "SYN-CND-OBES",
    "Chronic Kidney Disease": "SYN-CND-CKD",
    "Cardiovascular Disease": "SYN-CND-CVD",
    "Depression": "SYN-CND-DEPR",
}

MEDICATION_CONCEPTS = {
    "GLP-1 receptor agonist": "SYN-MED-GLP1",
    "Metformin": "SYN-MED-METF",
    "Insulin": "SYN-MED-INSU",
    "SGLT2 inhibitor": "SYN-MED-SGLT2",
    "DPP-4 inhibitor": "SYN-MED-DPP4",
    "Sulfonylurea": "SYN-MED-SULF",
}

# The non-GLP-1 comparator pool (the index drug for NON_GLP1_INITIATOR patients)
NON_GLP1_MEDS = ["Metformin", "SGLT2 inhibitor", "DPP-4 inhibitor", "Sulfonylurea", "Insulin"]

LAB_CONCEPTS = {
    "HbA1c": ("SYN-LAB-HBA1C", "%"),
    "LDL": ("SYN-LAB-LDL", "mg/dL"),
    "eGFR": ("SYN-LAB-EGFR", "mL/min/1.73m2"),
}

VITAL_CONCEPTS = {
    "BMI": ("SYN-VIT-BMI", "kg/m2"),
    "Systolic blood pressure": ("SYN-VIT-SBP", "mmHg"),
    "Diastolic blood pressure": ("SYN-VIT-DBP", "mmHg"),
}

ENCOUNTER_TYPES = ["Outpatient", "Emergency", "Inpatient", "Telehealth"]

# ---------------------------------------------------------------------------
# Demographic category distributions (probabilities must sum to ~1.0)
# ---------------------------------------------------------------------------

SEX_LEVELS = ["Female", "Male"]
SEX_PROBS = [0.51, 0.49]

RACE_LEVELS = ["White", "Black", "Asian", "Other / Multiracial", "Unknown"]
RACE_PROBS = [0.60, 0.18, 0.07, 0.10, 0.05]

ETHNICITY_LEVELS = ["Not Hispanic or Latino", "Hispanic or Latino", "Unknown"]
ETHNICITY_PROBS = [0.78, 0.17, 0.05]

REGION_LEVELS = ["Northeast", "Midwest", "South", "West"]
REGION_PROBS = [0.17, 0.21, 0.38, 0.24]

INSURANCE_LEVELS = ["Commercial", "Medicare", "Medicaid", "Self-pay / Uninsured"]
INSURANCE_PROBS = [0.52, 0.30, 0.13, 0.05]

# ---------------------------------------------------------------------------
# Clinical model coefficients (tunable knobs for realism)
# ---------------------------------------------------------------------------
# These drive the latent patient state and the exposure/outcome models. They are
# deliberately documented so reviewers can see the assumptions baked into the
# simulation.

CLINICAL = {
    # Age distribution at index (truncated normal-ish via clipping)
    "age_mean": 58.0,
    "age_sd": 12.0,
    "age_min": 18,
    "age_max": 89,

    # Baseline BMI (kg/m2)
    "bmi_mean": 31.5,
    "bmi_sd": 6.0,
    "bmi_min": 17.0,
    "bmi_max": 60.0,

    # Baseline HbA1c (%) base level, before adjustments
    "hba1c_base": 7.6,
    "hba1c_sd": 1.3,
    "hba1c_min": 5.8,
    "hba1c_max": 13.5,

    # Comorbidity baseline log-odds (intercepts) and effect sizes.
    # Prevalence increases with age and BMI per requirements.
    "obesity_bmi_threshold": 30.0,
    "htn_intercept": -1.2, "htn_age": 0.035, "htn_bmi": 0.045,
    "ckd_intercept": -3.0, "ckd_age": 0.045, "ckd_bmi": 0.015,
    "cvd_intercept": -3.2, "cvd_age": 0.050, "cvd_bmi": 0.020,
    "depr_intercept": -1.8, "depr_age": -0.005, "depr_bmi": 0.010,

    # Exposure (GLP-1 initiation) propensity model — log-odds.
    # GLP-1 more likely with obesity, higher baseline HbA1c, commercial
    # insurance, and CVD (per requirements).
    "glp1_intercept": -1.6,
    "glp1_obesity": 0.85,
    "glp1_hba1c": 0.18,          # per 1% above 7.0
    "glp1_commercial": 0.55,
    "glp1_cvd": 0.45,
    "glp1_age": -0.015,          # slightly less common in the very old
    "glp1_ckd": 0.20,

    # 12-month HbA1c change model (negative = improvement).
    # Regression-to-the-mean on baseline + a MODEST true GLP-1 effect, plus an
    # adherence advantage tied to commercial insurance (a confounder, since it
    # also predicts GLP-1). The crude GLP-1 benefit therefore overstates the
    # adjusted effect.
    "hba1c_change_intercept": 0.20,
    "hba1c_change_baseline": -0.42,   # per 1% above 7.0 (regression to mean)
    "hba1c_change_glp1_true": -0.25,  # the modest "true" causal-style effect
    "hba1c_change_commercial": -0.30, # adherence-driven confounding (predicts GLP-1 too)
    "hba1c_change_insulin": -0.10,    # insulin lowers HbA1c modestly here
    "hba1c_change_noise_sd": 0.85,

    # Hospitalization / ED within 12 months — log-odds.
    "hosp_intercept": -2.4, "hosp_age": 0.02, "hosp_cvd": 0.8, "hosp_ckd": 0.7,
    "hosp_glp1_true": -0.20,           # modest protective signal
    "ed_intercept": -1.9, "ed_age": 0.01, "ed_medicaid": 0.4, "ed_cvd": 0.5,

    # Medication discontinuation within 12 months — log-odds.
    "disc_intercept": -0.7, "disc_glp1": 0.35,   # GLP-1 has more GI-related stops
    "disc_selfpay": 0.6, "disc_medicaid": 0.3,

    # Missing 12-month HbA1c / loss to follow-up depends on utilization and
    # insurance (informative missingness, NOT missing-completely-at-random).
    "miss_intercept": -1.7,
    "miss_low_utilization": 0.9,       # few baseline encounters -> more missing
    "miss_selfpay": 0.8,
    "miss_medicaid": 0.4,
    "ltfu_intercept": -2.2,            # lost to follow-up base log-odds
    "ltfu_low_utilization": 0.7,
    "ltfu_selfpay": 0.7,
}

# ---------------------------------------------------------------------------
# Source-population eligibility tracks
# ---------------------------------------------------------------------------
# The generator produces a realistic SOURCE population (a general EHR extract),
# only a fraction of which flows into the final analytic cohort. These rates
# drive the cohort-attrition funnel: minors and non-diabetics are screened out,
# Type 1 Diabetes is excluded, patients without a qualifying diabetes medication
# have no index date, and prevalent GLP-1 users fail the new-user requirement.
ELIGIBILITY = {
    "minor_rate": 0.07,          # share of source population under 18
    "adult_t2dm_rate": 0.45,     # share of ADULTS with a Type 2 Diabetes diagnosis
    "adult_t1dm_only_rate": 0.03,  # share of ADULTS with Type 1 (and no T2DM)
    "t2dm_mixed_t1dm_rate": 0.03,  # share of T2DM patients ALSO carrying a T1DM code (excluded)
    "t2dm_has_index_rate": 0.82,   # share of T2DM patients who initiate a diabetes med
    "prevalent_glp1_rate": 0.06,   # share of initiators with prior GLP-1 (not new users)
}

# Fraction of cohort patients that receive an injected data-quality issue.
DATA_QUALITY_ISSUE_RATE = 0.012

# Default generation parameters
DEFAULTS = {
    "patients": 50000,
    "seed": 42,
    "output_dir": "data/raw",
    "format": "csv",
    "chunk_size": 25000,
}

# Canonical table names (the order they are reported in metadata)
TABLE_NAMES = [
    "dim_patient",
    "fact_encounter",
    "fact_condition",
    "fact_medication_order",
    "fact_lab_result",
    "fact_vital_sign",
    "fact_outcome",
    "cohort_patient",
    "analysis_feature_table",
    "data_quality_issue",
]
