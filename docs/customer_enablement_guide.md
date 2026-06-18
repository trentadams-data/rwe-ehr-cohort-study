# From Research Question to Cohort Analysis: A Practical Guide for Real-World Evidence Studies Using EHR Data

> **Synthetic data notice.** This guide is illustrated with a **synthetic EHR** study. It uses **synthetic data only** — **no PHI**, no real patient records, no proprietary or Truveta data, and no confidential customer information. Example numbers are from a reproducible simulation; they are **illustrative only and not causal proof**.

This guide walks a partner team through the practical decisions behind a sound real-world evidence (RWE) cohort study. It is written to be reusable: each section gives a principle, a "how to decide," and a worked example from our synthetic T2DM / GLP-1 study.

---

## 1. Framing a Research Question

A good RWE question is **specific and answerable with the data you have**. Pin down five things:

- **Population** — who?
- **Exposure** — what treatment/decision?
- **Comparator** — versus what?
- **Outcome** — measured how, and when?
- **Time zero** — when does follow-up start?

> **Worked example:** "Among adults with newly diagnosed T2DM, is initiating a GLP-1 receptor agonist (vs initiating a non-GLP-1 therapy) **associated with** a different 12-month change in HbA1c?"

**Tip:** Phrase the question as an association unless you have run a design that genuinely supports causal inference. Most EHR studies support **associations**, not causation.

---

## 2. Defining the Target Population

Be explicit about inclusion and exclusion, and require enough **baseline observation** to actually see a patient's history.

- Include only the clinically relevant group (e.g., adults 18+).
- Exclude conditions that change the question (e.g., Type 1 Diabetes).
- Require a **lookback window** (we used **365 days**) so baseline covariates and "new diagnosis" status are reliable.

**Why it matters:** Without a lookback you cannot distinguish a *new* diagnosis from one that was simply unobserved earlier.

---

## 3. Defining Exposure and Comparator

Two principles drive credible comparisons:

- **New-user (incident-user) design.** Enroll patients **at the moment they first start** the treatment. This avoids **prevalent-user bias**, where survivors of early side effects look artificially healthy.
- **Active comparator.** Compare initiators of one treatment to initiators of an alternative treatment — not to untreated patients. This reduces **healthy-user** and frailty biases.

> **Worked example:** GLP-1 initiators vs initiators of Metformin / Insulin / SGLT2 inhibitor / DPP-4 inhibitor / Sulfonylurea. We also excluded anyone with **prior GLP-1 use** in baseline.

---

## 4. Choosing an Index Date (Time Zero)

The **index date** is when follow-up begins. Everything before it defines the patient; everything after it is an outcome.

- Tie it to a clear, reproducible event.
- Measure **covariates before index**, **outcomes after index** — never mix.

> **Worked example:** Index = the **first qualifying diabetes medication order on or after the first T2DM diagnosis**.

**Watch for immortal-time bias:** if you define groups using post-index information, you can accidentally guarantee survival up to that point.

---

## 5. Baseline and Follow-up Windows

Define **exact windows** for each measurement and a rule for which value to keep (usually closest to the anchor).

| Window | Definition | Selection rule |
|---|---|---|
| Baseline HbA1c | index -180 to +14 days | closest to index |
| Follow-up HbA1c | index +270 to +455 days | closest to index+365 |

**Tip:** Allowing a few days *after* index (e.g., +14) for the baseline lab reflects real ordering patterns without contaminating the outcome.

---

## 6. Outcome Selection

Choose one **primary** outcome and a small set of **secondary** outcomes. Define each precisely (numerator, denominator, time horizon).

> **Worked example:**
> - **Primary:** 12-month change in HbA1c (%).
> - **Secondary:** achieved HbA1c < 7%, hospitalization, ED visit, medication discontinuation (with time-to-event and censoring).

Avoid measuring "everything" — undeclared multiplicity inflates false positives.

---

## 7. Covariate Selection

Adjust for variables that plausibly affect **both** treatment choice and outcome (confounders). Use clinical reasoning, not just statistical screening.

Our adjustment set: age, sex, race, ethnicity, region, insurance type, socioeconomic risk score, BMI, baseline HbA1c, LDL, eGFR, SBP/DBP, comorbidities (hypertension, obesity, CKD, CVD, depression), baseline encounter count.

**Do not** adjust for variables on the causal path *after* exposure (mediators) — that introduces bias.

---

## 8. Bias and Confounding

The biggest threat in treatment comparisons is **confounding by indication**: clinicians choose treatments for reasons that also predict outcomes.

> **Worked example:** GLP-1 initiators were more often obese (73.4% vs 53.1%) and had higher baseline HbA1c (8.09% vs 7.78%). The unadjusted HbA1c benefit (**-0.37%**) **shrank to -0.21% after adjustment** — a textbook illustration of confounding by indication.

Other biases to plan for: selection bias, immortal-time bias, and **residual/unmeasured confounding** (which adjustment cannot fix).

---

## 9. Data Quality

Check the data before trusting any result.

- Range checks (e.g., impossible HbA1c, out-of-range BMI).
- Uniqueness (no duplicate patients).
- Exposure validity (no missing/invalid exposure).
- Temporal sanity (no negative follow-up time).

> **Worked example:** 404 issues detected (202 impossible HbA1c, 202 out-of-range BMI); no duplicates, no invalid exposure, no negative follow-up time.

---

## 10. Missingness

Ask **why** data are missing, not just how much.

- **Missing completely at random (MCAR):** rare; complete-case is fine.
- **Missing at random (MAR):** missingness depends on observed variables; multiple imputation helps.
- **Missing not at random (MNAR) / informative:** missingness depends on the unobserved value itself; this can bias results and needs sensitivity analysis.

> **Worked example:** Follow-up HbA1c was missing for **30.7%**, and missingness related to utilization and insurance — **informative**. Loss to follow-up was 12.5%. We flag this as a limitation and recommend multiple imputation as a next step.

---

## 11. Cohort Attrition

Always report a transparent **attrition (waterfall)** so reviewers can see who was excluded and why.

| Step | Patients |
|---|---:|
| Source population | 50,000 |
| Adults 18+ | 46,504 |
| New T2DM | 21,028 |
| After excluding T1DM | 20,427 |
| Has index medication | 16,695 |
| Final analytic cohort | 15,710 |

---

## 12. Statistical Method Selection

Match the method to the estimand and the data:

| Goal | Method |
|---|---|
| Quantify imbalance | Standardized mean differences (SMD) |
| Adjust a continuous outcome | Multivariable linear regression |
| Model treatment selection | Propensity score (logistic regression) |
| Rebalance groups | Inverse-probability-of-treatment weighting (IPW) |
| Test robustness | Complete-case + subgroup sensitivity analyses |

> **Worked example:** Max |SMD| fell from **0.43 to 0.012 after IPW**, and adjusted estimates agreed across regression and IPW (both **-0.21%**) and across sensitivity analyses.

---

## 13. Interpretation Guidance

- Report the **adjusted** estimate with its **confidence interval**, and compare it to the unadjusted one to show the effect of confounding control.
- State the **direction and magnitude** plainly, then the **uncertainty**.
- Always pair a positive finding with its caveats (missingness, residual confounding).

> **Worked example:** "In synthetic data, GLP-1 initiation was **associated with** a 0.21% greater 12-month HbA1c reduction after adjustment (95% CI -0.24 to -0.17). GLP-1 initiators also had **higher discontinuation** (42.9% vs 34.9%)."

---

## 14. Avoiding Causal Overstatement

- Prefer **"associated with," "observed," "after adjustment."**
- Avoid **"causes," "reduces," "leads to," "improves"** unless your design supports causal inference.
- Name the limitation explicitly: *measured* confounders only; unmeasured confounding remains.
- Reiterate the data are **synthetic** and the result is **not causal proof**.

---

## 15. Glossary

| Term | Plain-language meaning |
|---|---|
| **Index date / time zero** | When follow-up starts for a patient |
| **New-user design** | Enrolling patients at first treatment use |
| **Active comparator** | Comparing one treatment's initiators to another's |
| **Confounding by indication** | Treatment chosen for reasons that also affect outcomes |
| **SMD** | Standardized difference used to gauge group imbalance |
| **Propensity score** | Modeled probability of receiving the treatment |
| **IPW** | Reweighting patients to balance groups |
| **Censoring** | Stopping observation before an outcome is seen |
| **Informative missingness** | Missingness tied to the missing value or related factors |
| **Confidence interval (CI)** | Range of plausible values for an estimate |
