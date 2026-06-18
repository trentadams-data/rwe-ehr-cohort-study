# T2DM Cohort Logic: GLP-1 Initiators vs. Non-GLP-1 Initiators

> **Synthetic data notice.** Everything described here runs against a
> fully **synthetic, simulated EHR dataset**. No real patients, no
> protected health information (PHI), and no proprietary or licensed
> clinical data are involved. The dataset exists only to demonstrate
> cohort-construction methodology.

## What this study answers

We want to compare two groups of adults who were **newly diagnosed with
Type 2 Diabetes (T2DM)** and then **started a diabetes medication**:

- **GLP-1 initiators** — patients whose first diabetes medication was a
  GLP-1 receptor agonist (the exposure of interest), labeled
  `GLP1_INITIATOR`.
- **Non-GLP-1 initiators** — patients whose first diabetes medication was
  any other standard agent (Metformin, Insulin, SGLT2 inhibitor, DPP-4
  inhibitor, or Sulfonylurea), labeled `NON_GLP1_INITIATOR`.

We then follow both groups for **12 months** and compare outcomes such
as blood-sugar control, emergency/hospital visits, and whether they
stayed on their medication.

The whole pipeline is rebuilt **from raw EHR-style tables** (patients,
encounters, conditions, medication orders, labs, vitals, outcomes) — not
from a pre-packaged cohort — so the logic is fully transparent and
auditable. Each step is a numbered SQL file.

## The cohort, step by step

### 1. Who is eligible? (`01_define_eligible_population.sql`)

We start by finding adults with a genuinely **new** T2DM diagnosis and
enough history to describe them fairly:

- **Adults only:** age 18 or older at the index date.
- **New-onset T2DM:** we take each patient's *earliest* recorded Type 2
  Diabetes diagnosis as the disease-onset anchor.
- **Exclude Type 1 Diabetes:** anyone with any Type 1 Diabetes diagnosis
  is removed, because it is a different disease and would distort both
  treatment choice and outcomes.
- **Sufficient prior history:** we require at least **365 days of prior
  observation** before the first T2DM diagnosis. This guarantees we can
  see each patient's true baseline (and, because treatment always starts
  on or after diagnosis, it also guarantees a full year of history at the
  treatment start date).

The result is one row per eligible patient with their first T2DM
diagnosis date.

### 2. When did treatment start, and which group? (`02_define_index_exposure.sql`)

- **Index date (treatment start):** the **first qualifying diabetes
  medication order on or after** the first T2DM diagnosis. This is the
  "time zero" for the study — everything before it is baseline,
  everything after is follow-up.
- **Group assignment:** if the index drug is a GLP-1 receptor agonist,
  the patient is a `GLP1_INITIATOR`; otherwise they are a
  `NON_GLP1_INITIATOR`.
- **New-user (incident-user) design:** we exclude anyone who already had
  a GLP-1 prescription during their baseline year. We are studying people
  *starting* therapy, not people already on it. This is a standard RWE
  safeguard that removes well-known biases (immortal-time and
  prevalent-user bias) and makes the comparison fair.

### 3. What were they like at baseline? (`03_create_baseline_covariates.sql`)

To compare like with like, we capture each patient's clinical picture at
treatment start:

- **Closest lab/vital values** to the index date, each within a sensible
  window (e.g., baseline HbA1c is the HbA1c reading closest to the index
  date within the 180 days before to 14 days after). We do the same for
  BMI, LDL cholesterol, kidney function (eGFR), and blood pressure
  (systolic/diastolic).
- **Comorbidity flags** for hypertension, obesity, chronic kidney
  disease, cardiovascular disease, and depression, based on any diagnosis
  on or before the index date.
- **Baseline utilization:** how many encounters the patient had during
  their baseline year (a marker of overall health-system contact).

These covariates are what later analyses use to balance the two groups
(for example via matching or weighting).

### 4. What happened over 12 months? (`04_create_followup_outcomes.sql`)

For each patient we measure the outcomes that matter:

- **Glycemic control:** the follow-up HbA1c closest to the 12-month mark
  (within 270–455 days after start), the **change from baseline**, and
  whether they reached the target of **HbA1c below 7%**.
- **Acute care:** any **emergency-department visit** or **hospital
  admission** in the follow-up year. We confirm these using both the raw
  encounter records and the curated outcome table.
- **Treatment persistence:** whether the patient **discontinued** their
  medication, how long until they stopped, and whether their follow-up
  was censored or lost.

### 5. One clean table for analysis (`05_create_analysis_feature_table.sql`)

All the above is joined into a single wide table — one row per patient —
combining demographics, exposure group, baseline covariates, and 12-month
outcomes. This is the modeling-ready dataset handed to the statistical
analysis, and it mirrors the equivalent table produced by the Python
pipeline so the two stay in sync.

### 6. Did we build it correctly? (`06_data_quality_checks.sql`)

Before trusting any results, we run a series of automated checks. A clean
build returns nothing from each of these:

- duplicate patient rows in the dimension or feature tables;
- impossible lab values (e.g., HbA1c below 2 or above 20, non-positive
  eGFR, negative measurements);
- missing or invalid exposure-group labels;
- missing index dates;
- any patient somehow assigned to both groups;
- negative follow-up time;
- baseline or follow-up HbA1c values that fall outside their allowed
  measurement windows.

## Why this design is defensible

- It uses a **new-user, active-comparator** framework — the
  gold-standard structure for real-world treatment comparisons.
- "Time zero," baseline, and follow-up are **explicitly and
  consistently defined**, avoiding common timing biases.
- Every measurement uses a **transparent closest-in-window rule**, and
  the windows are documented as constants in each script.
- The pipeline is **fully reproducible from raw tables** and
  **self-validating** through the data-quality checks.

_All figures and patients referenced anywhere in this pipeline are
**synthetic** and exist solely to illustrate the methodology._
