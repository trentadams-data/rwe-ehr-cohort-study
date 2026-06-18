#!/usr/bin/env python3
"""
generate_synthetic_ehr.py
=========================

Generate a synthetic, de-identified EHR-style dataset for a real-world evidence
(RWE) cohort study.

Study
-----
Adults newly diagnosed with Type 2 Diabetes are followed for 12 months after
initiating either GLP-1 receptor agonist therapy or a non-GLP-1 diabetes
medication. The analysis compares 12-month outcomes between the two groups.

SYNTHETIC DATA ONLY
-------------------
Every value produced here is fabricated by code. There is **no** protected
health information (PHI): no real names, addresses, MRNs, phone numbers, emails,
SSNs, or real identities. This is not real patient data and is not Truveta or any
proprietary EHR data. Outputs are illustrative only and are not clinical
evidence.

Tables produced
---------------
dim_patient, fact_encounter, fact_condition, fact_medication_order,
fact_lab_result, fact_vital_sign, fact_outcome, cohort_patient,
analysis_feature_table, data_quality_issue

Examples
--------
    python src/generate_synthetic_ehr.py --patients 50000 --output-dir data/raw \
        --seed 42 --format csv

    python src/generate_synthetic_ehr.py --patients 1000000 --output-dir data/raw \
        --seed 42 --format parquet --chunk-size 100000
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from datetime import date, timedelta

import numpy as np
import pandas as pd

# Allow running both as "python src/generate_synthetic_ehr.py" and as a module.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config as cfg  # noqa: E402


# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-7s  %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("generate_synthetic_ehr")


# ---------------------------------------------------------------------------
# Small numeric helpers
# ---------------------------------------------------------------------------
def sigmoid(x: np.ndarray) -> np.ndarray:
    """Numerically stable logistic function."""
    return 1.0 / (1.0 + np.exp(-np.clip(x, -30, 30)))


def bernoulli(rng: np.random.Generator, p: np.ndarray) -> np.ndarray:
    """Vectorized Bernoulli draw returning 0/1 ints (int64 to avoid overflow
    when used as terms in downstream linear predictors)."""
    return (rng.random(len(p)) < p).astype(np.int64)


def clipped_normal(rng, mean, sd, lo, hi, n):
    """Normal draw clipped to [lo, hi]."""
    return np.clip(rng.normal(mean, sd, n), lo, hi)


def iso(d: date) -> str:
    return d.isoformat()


# ---------------------------------------------------------------------------
# Writers — append-friendly so chunked generation keeps memory flat
# ---------------------------------------------------------------------------
class TableWriter:
    """
    Streams DataFrame chunks to disk for one logical table.

    CSV     -> a single .csv written with header on the first chunk, appended
               thereafter.
    Parquet -> a single .parquet written via a pyarrow ParquetWriter, one row
               group per chunk (schema is locked from the first chunk).
    """

    def __init__(self, name: str, output_dir: str, fmt: str):
        self.name = name
        self.fmt = fmt
        self.rows = 0
        self.path = os.path.join(output_dir, f"{name}.{ 'parquet' if fmt == 'parquet' else 'csv'}")
        self._csv_header_written = False
        self._pq_writer = None
        self._pa = None

    def write(self, df: pd.DataFrame) -> None:
        if df.empty:
            return
        self.rows += len(df)
        if self.fmt == "parquet":
            import pyarrow as pa
            import pyarrow.parquet as pq
            self._pa = pa
            table = pa.Table.from_pandas(df, preserve_index=False)
            if self._pq_writer is None:
                self._pq_writer = pq.ParquetWriter(self.path, table.schema)
            else:
                # Cast to the locked schema to keep row groups consistent.
                table = table.cast(self._pq_writer.schema)
            self._pq_writer.write_table(table)
        else:
            mode = "w" if not self._csv_header_written else "a"
            df.to_csv(self.path, mode=mode, header=not self._csv_header_written, index=False)
            self._csv_header_written = True

    def close(self) -> None:
        if self._pq_writer is not None:
            self._pq_writer.close()


# ---------------------------------------------------------------------------
# Core per-chunk generation
# ---------------------------------------------------------------------------
def generate_chunk(rng: np.random.Generator, ids: np.ndarray, start_date: date):
    """
    Build all tables for one chunk of patient_ids.

    Returns a dict of {table_name: DataFrame}. The latent clinical state is built
    once and every fact/feature row is derived from it so the tables are mutually
    consistent.
    """
    n = len(ids)
    C = cfg.CLINICAL
    E = cfg.ELIGIBILITY
    pid = np.array([f"SYN-PT-{i:09d}" for i in ids])

    # ---- Demographics -----------------------------------------------------
    # Age is a mixture: a minority of minors (screened out by the adult filter)
    # plus the adult diabetes-aged distribution.
    is_minor = rng.random(n) < E["minor_rate"]
    age = clipped_normal(rng, C["age_mean"], C["age_sd"], C["age_min"], C["age_max"], n).round().astype(int)
    age = np.where(is_minor, rng.integers(1, 18, n), age)
    is_adult = age >= cfg.MIN_ADULT_AGE
    sex = rng.choice(cfg.SEX_LEVELS, n, p=cfg.SEX_PROBS)
    race = rng.choice(cfg.RACE_LEVELS, n, p=cfg.RACE_PROBS)
    ethnicity = rng.choice(cfg.ETHNICITY_LEVELS, n, p=cfg.ETHNICITY_PROBS)
    region = rng.choice(cfg.REGION_LEVELS, n, p=cfg.REGION_PROBS)
    insurance = rng.choice(cfg.INSURANCE_LEVELS, n, p=cfg.INSURANCE_PROBS)
    ses_risk = clipped_normal(rng, 0.5, 0.18, 0.0, 1.0, n).round(3)

    is_commercial = (insurance == "Commercial").astype(int)
    is_medicaid = (insurance == "Medicaid").astype(int)
    is_selfpay = (insurance == "Self-pay / Uninsured").astype(int)

    # ---- Baseline clinical measures --------------------------------------
    bmi = clipped_normal(rng, C["bmi_mean"], C["bmi_sd"], C["bmi_min"], C["bmi_max"], n).round(1)
    obesity = (bmi >= C["obesity_bmi_threshold"]).astype(int)

    # Comorbidity prevalence rises with age and BMI.
    htn = bernoulli(rng, sigmoid(C["htn_intercept"] + C["htn_age"] * (age - 50) + C["htn_bmi"] * (bmi - 30)))
    ckd = bernoulli(rng, sigmoid(C["ckd_intercept"] + C["ckd_age"] * (age - 50) + C["ckd_bmi"] * (bmi - 30)))
    cvd = bernoulli(rng, sigmoid(C["cvd_intercept"] + C["cvd_age"] * (age - 50) + C["cvd_bmi"] * (bmi - 30)))
    depr = bernoulli(rng, sigmoid(C["depr_intercept"] + C["depr_age"] * (age - 50) + C["depr_bmi"] * (bmi - 30)))

    # Baseline HbA1c rises a little with obesity and is noisier in CKD.
    hba1c_base = clipped_normal(
        rng, C["hba1c_base"] + 0.4 * obesity + 0.2 * ckd, C["hba1c_sd"],
        C["hba1c_min"], C["hba1c_max"], n,
    ).round(1)

    # Other baseline labs/vitals (kept simple but plausible).
    ldl = clipped_normal(rng, 105 - 12 * cvd, 30, 40, 220, n).round(0)
    egfr = clipped_normal(rng, 92 - 0.5 * (age - 50) - 22 * ckd, 15, 12, 130, n).round(0)
    sbp = clipped_normal(rng, 128 + 8 * htn, 14, 90, 200, n).round(0)
    dbp = clipped_normal(rng, 78 + 4 * htn, 9, 50, 120, n).round(0)

    # ---- Baseline utilization (drives informative missingness) -----------
    # Poisson encounter counts in the baseline year, higher for sicker / insured.
    util_lambda = 2.0 + 0.6 * (htn + ckd + cvd + depr) + 0.8 * is_commercial + 0.4 * (age > 65)
    baseline_encounters = rng.poisson(np.clip(util_lambda, 0.5, None)).astype(int)
    low_utilization = (baseline_encounters <= 1).astype(int)

    # ---- Eligibility tracks (build a realistic source population) ---------
    # Disease status is only assigned to adults. The draws below decide who has a
    # Type 2 Diabetes diagnosis, who has Type 1, who initiates a diabetes
    # medication (and so gets an index date), and who is a prevalent GLP-1 user.
    u = rng.random(n)
    has_t2dm = is_adult & (u < E["adult_t2dm_rate"])
    has_t1dm_only = is_adult & (u >= E["adult_t2dm_rate"]) & (u < E["adult_t2dm_rate"] + E["adult_t1dm_only_rate"])
    mixed_t1dm = has_t2dm & (rng.random(n) < E["t2dm_mixed_t1dm_rate"])     # T2DM + stray T1DM code
    has_index = has_t2dm & (rng.random(n) < E["t2dm_has_index_rate"])      # initiated a diabetes med
    prevalent_glp1 = has_index & (rng.random(n) < E["prevalent_glp1_rate"])  # prior GLP-1 -> not new user
    # The final analytic cohort: adult, new T2DM, no T1DM code, has index med,
    # and a new user (no prevalent GLP-1).
    in_cohort = has_t2dm & ~mixed_t1dm & has_index & ~prevalent_glp1

    # ---- Exposure assignment (GLP-1 vs non-GLP-1) ------------------------
    glp1_logodds = (
        C["glp1_intercept"]
        + C["glp1_obesity"] * obesity
        + C["glp1_hba1c"] * (hba1c_base - 7.0)
        + C["glp1_commercial"] * is_commercial
        + C["glp1_cvd"] * cvd
        + C["glp1_age"] * (age - 58)
        + C["glp1_ckd"] * ckd
    )
    glp1 = bernoulli(rng, sigmoid(glp1_logodds))   # 1 = GLP1_INITIATOR
    exposure_group = np.where(glp1 == 1, "GLP1_INITIATOR", "NON_GLP1_INITIATOR")

    # Index medication: only patients who initiate a diabetes med get one.
    # GLP-1 for the exposed; for comparators, very high HbA1c patients are more
    # likely to start insulin (per requirements).
    index_med = np.full(n, None, dtype=object)
    index_med[np.where(has_index & (glp1 == 1))[0]] = "GLP-1 receptor agonist"
    comp_idx = np.where(has_index & (glp1 == 0))[0]
    for j in comp_idx:
        if hba1c_base[j] >= 10.0 and rng.random() < 0.55:
            index_med[j] = "Insulin"
        elif hba1c_base[j] >= 9.0 and rng.random() < 0.30:
            index_med[j] = "Insulin"
        else:
            # weight metformin highest as a typical first non-GLP-1 choice
            index_med[j] = rng.choice(
                ["Metformin", "SGLT2 inhibitor", "DPP-4 inhibitor", "Sulfonylurea"],
                p=[0.55, 0.20, 0.15, 0.10],
            )
    on_insulin = (index_med == "Insulin").astype(int)

    # ---- Index date & observation window ---------------------------------
    # Baseline observation begins, then ~1y later the T2DM diagnosis, then the
    # index medication start shortly after, then 12+ months of follow-up.
    obs_start_offset = rng.integers(0, 365, n)           # spread starts across a year
    dx_offset = cfg.BASELINE_LOOKBACK_DAYS + rng.integers(0, 120, n)
    index_offset = dx_offset + rng.integers(7, 90, n)    # med starts after dx
    obs_start = np.array([start_date + timedelta(days=int(o)) for o in obs_start_offset])
    t2dm_dx_date = np.array([s + timedelta(days=int(d)) for s, d in zip(obs_start, dx_offset)])
    index_date = np.array([s + timedelta(days=int(d)) for s, d in zip(obs_start, index_offset)])
    obs_end = np.array([d + timedelta(days=cfg.FOLLOWUP_DAYS + int(e))
                        for d, e in zip(index_date, rng.integers(0, 120, n))])
    birth_year = np.array([idx.year - a for idx, a in zip(index_date, age)])

    # ---- Outcomes ---------------------------------------------------------
    # 12-month HbA1c change: regression to mean + modest true GLP-1 effect +
    # insurance-driven adherence advantage (a confounder) + noise.
    hba1c_change_true = (
        C["hba1c_change_intercept"]
        + C["hba1c_change_baseline"] * (hba1c_base - 7.0)
        + C["hba1c_change_glp1_true"] * glp1
        + C["hba1c_change_commercial"] * is_commercial
        + C["hba1c_change_insulin"] * on_insulin
        + rng.normal(0, C["hba1c_change_noise_sd"], n)
    )
    hba1c_followup_true = np.clip(hba1c_base + hba1c_change_true, 4.5, 14.0)

    # Loss to follow-up & informative missing 12-month HbA1c.
    ltfu = bernoulli(rng, sigmoid(
        C["ltfu_intercept"] + C["ltfu_low_utilization"] * low_utilization + C["ltfu_selfpay"] * is_selfpay))
    miss_hba1c = bernoulli(rng, sigmoid(
        C["miss_intercept"] + C["miss_low_utilization"] * low_utilization
        + C["miss_selfpay"] * is_selfpay + C["miss_medicaid"] * is_medicaid))
    # Anyone lost to follow-up necessarily lacks a 12-month HbA1c.
    miss_hba1c = np.maximum(miss_hba1c, ltfu)

    hba1c_followup = np.where(miss_hba1c == 1, np.nan, hba1c_followup_true.round(1))
    hba1c_change = np.where(miss_hba1c == 1, np.nan, (hba1c_followup_true - hba1c_base).round(1))
    achieved_under_7 = np.where(miss_hba1c == 1, np.nan, (hba1c_followup_true < 7.0).astype(float))

    # ED / hospitalization within 12 months.
    ed_visit = bernoulli(rng, sigmoid(
        C["ed_intercept"] + C["ed_age"] * (age - 58) + C["ed_medicaid"] * is_medicaid + C["ed_cvd"] * cvd))
    hosp = bernoulli(rng, sigmoid(
        C["hosp_intercept"] + C["hosp_age"] * (age - 58) + C["hosp_cvd"] * cvd
        + C["hosp_ckd"] * ckd + C["hosp_glp1_true"] * glp1))

    # Discontinuation & time-to-discontinuation (censored at 365 days).
    disc = bernoulli(rng, sigmoid(
        C["disc_intercept"] + C["disc_glp1"] * glp1 + C["disc_selfpay"] * is_selfpay
        + C["disc_medicaid"] * is_medicaid))
    time_to_disc = np.where(
        disc == 1,
        np.clip(rng.exponential(160, n), 14, cfg.FOLLOWUP_DAYS).round(0),
        float(cfg.FOLLOWUP_DAYS),
    )
    censored = (disc == 0).astype(int)

    # ================= Assemble tables ====================================
    # dim_patient
    dim_patient = pd.DataFrame({
        "patient_id": pid,
        "birth_year": birth_year,
        "age_at_index": age,
        "sex": sex,
        "race": race,
        "ethnicity": ethnicity,
        "region": region,
        "insurance_type": insurance,
        "socioeconomic_risk_score": ses_risk,
        "observation_start_date": [iso(d) for d in obs_start],
        "observation_end_date": [iso(d) for d in obs_end],
    })

    # fact_condition (diabetes diagnoses + comorbidities for diabetes patients)
    cond_rows = []
    for j in range(n):
        if has_t2dm[j]:
            cond_rows.append((pid[j], cfg.CONDITION_CONCEPTS["Type 2 Diabetes"], "Type 2 Diabetes", iso(t2dm_dx_date[j])))
        if has_t1dm_only[j] or mixed_t1dm[j]:
            t1date = (t2dm_dx_date[j] - timedelta(days=int(rng.integers(0, 60)))) if mixed_t1dm[j] \
                else (obs_start[j] + timedelta(days=int(rng.integers(0, 365))))
            cond_rows.append((pid[j], cfg.CONDITION_CONCEPTS["Type 1 Diabetes"], "Type 1 Diabetes", iso(t1date)))
        if has_index[j]:   # comorbidities recorded for patients with rich follow-up
            for flag, name in [(htn[j], "Hypertension"), (obesity[j], "Obesity"),
                               (ckd[j], "Chronic Kidney Disease"), (cvd[j], "Cardiovascular Disease"),
                               (depr[j], "Depression")]:
                if flag:
                    cdate = obs_start[j] + timedelta(days=int(rng.integers(0, dx_offset[j] + 1)))
                    cond_rows.append((pid[j], cfg.CONDITION_CONCEPTS[name], name, iso(cdate)))
    fact_condition = pd.DataFrame(cond_rows, columns=["patient_id", "condition_code", "condition_concept", "condition_date"])
    fact_condition.insert(1, "condition_id", [f"SYN-CDREC-{k:012d}" for k in range(len(fact_condition))])

    # fact_medication_order (index drug, prior GLP-1 for prevalent users, co-meds)
    med_rows = []
    for j in range(n):
        if not has_index[j]:
            continue
        med_rows.append((pid[j], index_med[j], cfg.MEDICATION_CONCEPTS[index_med[j]], iso(index_date[j]), 1))
        if prevalent_glp1[j]:
            # Prevalent GLP-1: ordered during baseline BEFORE the T2DM diagnosis,
            # so it is never the post-diagnosis index but does fail the new-user
            # requirement (a GLP-1 order exists prior to index).
            pdate = t2dm_dx_date[j] - timedelta(days=int(rng.integers(10, 250)))
            med_rows.append((pid[j], "GLP-1 receptor agonist", cfg.MEDICATION_CONCEPTS["GLP-1 receptor agonist"], iso(pdate), 0))
        # A metformin add-on after index (intensification) for many patients;
        # placed after index so it is never mistaken for the index drug.
        if index_med[j] != "Metformin" and rng.random() < 0.6:
            mdate = index_date[j] + timedelta(days=int(rng.integers(7, 250)))
            med_rows.append((pid[j], "Metformin", cfg.MEDICATION_CONCEPTS["Metformin"], iso(mdate), 0))
    fact_medication_order = pd.DataFrame(
        med_rows, columns=["patient_id", "medication_concept", "medication_code", "order_date", "is_index_medication"])
    fact_medication_order.insert(1, "medication_order_id", [f"SYN-RX-{k:012d}" for k in range(len(fact_medication_order))])

    # fact_lab_result (baseline + follow-up HbA1c, baseline LDL/eGFR) for initiators
    lab_rows = []
    for j in range(n):
        if not has_index[j]:
            continue
        bdate = index_date[j] + timedelta(days=int(rng.integers(cfg.BASELINE_HBA1C_WINDOW[0], cfg.BASELINE_HBA1C_WINDOW[1])))
        lab_rows.append((pid[j], "HbA1c", cfg.LAB_CONCEPTS["HbA1c"][0], iso(bdate), float(hba1c_base[j]), "%"))
        lab_rows.append((pid[j], "LDL", cfg.LAB_CONCEPTS["LDL"][0], iso(bdate), float(ldl[j]), "mg/dL"))
        lab_rows.append((pid[j], "eGFR", cfg.LAB_CONCEPTS["eGFR"][0], iso(bdate), float(egfr[j]), "mL/min/1.73m2"))
        if not np.isnan(hba1c_followup[j]):
            fdate = index_date[j] + timedelta(days=int(rng.integers(*cfg.FOLLOWUP_HBA1C_WINDOW)))
            lab_rows.append((pid[j], "HbA1c", cfg.LAB_CONCEPTS["HbA1c"][0], iso(fdate), float(hba1c_followup[j]), "%"))
    fact_lab_result = pd.DataFrame(
        lab_rows, columns=["patient_id", "lab_concept", "lab_code", "lab_date", "lab_value", "lab_unit"])
    fact_lab_result.insert(1, "lab_result_id", [f"SYN-LAB-{k:012d}" for k in range(len(fact_lab_result))])

    # fact_vital_sign (baseline BMI, SBP, DBP) for initiators
    vital_rows = []
    for j in range(n):
        if not has_index[j]:
            continue
        vdate = index_date[j] + timedelta(days=int(rng.integers(-90, 14)))
        vital_rows.append((pid[j], "BMI", cfg.VITAL_CONCEPTS["BMI"][0], iso(vdate), float(bmi[j]), "kg/m2"))
        vital_rows.append((pid[j], "Systolic blood pressure", cfg.VITAL_CONCEPTS["Systolic blood pressure"][0], iso(vdate), float(sbp[j]), "mmHg"))
        vital_rows.append((pid[j], "Diastolic blood pressure", cfg.VITAL_CONCEPTS["Diastolic blood pressure"][0], iso(vdate), float(dbp[j]), "mmHg"))
    fact_vital_sign = pd.DataFrame(
        vital_rows, columns=["patient_id", "vital_concept", "vital_code", "vital_date", "vital_value", "vital_unit"])
    fact_vital_sign.insert(1, "vital_sign_id", [f"SYN-VIT-{k:012d}" for k in range(len(fact_vital_sign))])

    # fact_encounter — EVERY patient has source-population encounters; initiators
    # additionally get an index visit and any follow-up ED / inpatient events.
    enc_rows = []
    for j in range(n):
        k_enc = max(1, int(baseline_encounters[j]))
        span = max(1, int(index_offset[j]))
        period = "baseline" if has_index[j] else "observation"
        for _ in range(k_enc):
            edate = obs_start[j] + timedelta(days=int(rng.integers(0, span)))
            etype = rng.choice(cfg.ENCOUNTER_TYPES, p=[0.78, 0.08, 0.06, 0.08])
            enc_rows.append((pid[j], iso(edate), etype, period))
        if has_index[j]:
            enc_rows.append((pid[j], iso(index_date[j]), "Outpatient", "index"))
            if ed_visit[j]:
                edate = index_date[j] + timedelta(days=int(rng.integers(1, cfg.FOLLOWUP_DAYS)))
                enc_rows.append((pid[j], iso(edate), "Emergency", "followup"))
            if hosp[j]:
                edate = index_date[j] + timedelta(days=int(rng.integers(1, cfg.FOLLOWUP_DAYS)))
                enc_rows.append((pid[j], iso(edate), "Inpatient", "followup"))
    fact_encounter = pd.DataFrame(
        enc_rows, columns=["patient_id", "encounter_date", "encounter_type", "study_period"])
    fact_encounter.insert(1, "encounter_id", [f"SYN-ENC-{k:012d}" for k in range(len(fact_encounter))])

    # The remaining tables describe the FINAL ANALYTIC COHORT only.
    m = in_cohort

    # fact_outcome (one row per cohort patient)
    fact_outcome = pd.DataFrame({
        "patient_id": pid[m],
        "hba1c_change_12m": hba1c_change[m],
        "achieved_hba1c_under_7": achieved_under_7[m],
        "ed_visit_12m": ed_visit[m],
        "hospitalization_12m": hosp[m],
        "medication_discontinuation_12m": disc[m],
        "time_to_discontinuation_days": time_to_disc[m],
        "censoring_flag": censored[m],
        "lost_to_followup": ltfu[m],
    })

    # cohort_patient (exposure assignment + index date + eligibility)
    cohort_patient = pd.DataFrame({
        "patient_id": pid[m],
        "exposure_group": exposure_group[m],
        "index_date": [iso(d) for d in index_date[m]],
        "t2dm_diagnosis_date": [iso(d) for d in t2dm_dx_date[m]],
        "index_medication": index_med[m],
        "baseline_period_days": cfg.BASELINE_LOOKBACK_DAYS,
        "eligible": 1,
    })

    # analysis_feature_table (one wide modeling row per cohort patient)
    analysis_feature_table = pd.DataFrame({
        "patient_id": pid[m],
        "exposure_group": exposure_group[m],
        "glp1_initiator": glp1[m],
        "index_date": [iso(d) for d in index_date[m]],
        "age_at_index": age[m],
        "sex": sex[m],
        "race": race[m],
        "ethnicity": ethnicity[m],
        "region": region[m],
        "insurance_type": insurance[m],
        "socioeconomic_risk_score": ses_risk[m],
        "baseline_bmi": bmi[m],
        "baseline_hba1c": hba1c_base[m],
        "baseline_ldl": ldl[m],
        "baseline_egfr": egfr[m],
        "baseline_sbp": sbp[m],
        "baseline_dbp": dbp[m],
        "comorbid_hypertension": htn[m],
        "comorbid_obesity": obesity[m],
        "comorbid_ckd": ckd[m],
        "comorbid_cvd": cvd[m],
        "comorbid_depression": depr[m],
        "baseline_encounter_count": baseline_encounters[m],
        "followup_hba1c": hba1c_followup[m],
        "hba1c_change_12m": hba1c_change[m],
        "achieved_hba1c_under_7": achieved_under_7[m],
        "ed_visit_12m": ed_visit[m],
        "hospitalization_12m": hosp[m],
        "medication_discontinuation_12m": disc[m],
        "time_to_discontinuation_days": time_to_disc[m],
        "censoring_flag": censored[m],
        "lost_to_followup": ltfu[m],
        "missing_followup_hba1c": miss_hba1c[m],
    })

    tables = {
        "dim_patient": dim_patient,
        "fact_encounter": fact_encounter,
        "fact_condition": fact_condition,
        "fact_medication_order": fact_medication_order,
        "fact_lab_result": fact_lab_result,
        "fact_vital_sign": fact_vital_sign,
        "fact_outcome": fact_outcome,
        "cohort_patient": cohort_patient,
        "analysis_feature_table": analysis_feature_table,
    }

    # ---- Data quality issues (small, realistic, and recorded) ------------
    tables["data_quality_issue"] = inject_data_quality_issues(rng, tables, pid)
    return tables


def inject_data_quality_issues(rng, tables, pid):
    """
    Introduce a small number of realistic data-quality issues into the already
    generated tables and log each one in the data_quality_issue table.

    These mirror the checks the SQL/Python QA layers look for: impossible lab
    values, out-of-range vitals, and duplicate rows.
    """
    n = len(pid)
    n_issues = max(1, int(round(n * cfg.DATA_QUALITY_ISSUE_RATE)))
    issues = []
    issue_id = 0

    def add(table, patient, itype, detail):
        nonlocal issue_id
        issues.append((f"SYN-DQ-{issue_id:010d}", table, patient, itype, detail))
        issue_id += 1

    # 1. Impossible HbA1c values (e.g., negative or absurdly high)
    lab = tables["fact_lab_result"]
    hba1c_idx = lab.index[lab["lab_concept"] == "HbA1c"].to_numpy()
    if len(hba1c_idx):
        pick = rng.choice(hba1c_idx, size=min(n_issues // 3 + 1, len(hba1c_idx)), replace=False)
        for ix in pick:
            bad = rng.choice([-1.0, 0.0, 99.0])
            lab.at[ix, "lab_value"] = bad
            add("fact_lab_result", lab.at[ix, "patient_id"], "impossible_lab_value",
                f"HbA1c value {bad} outside plausible range")

    # 2. Out-of-range vitals (impossible BMI)
    vit = tables["fact_vital_sign"]
    bmi_idx = vit.index[vit["vital_concept"] == "BMI"].to_numpy()
    if len(bmi_idx):
        pick = rng.choice(bmi_idx, size=min(n_issues // 3 + 1, len(bmi_idx)), replace=False)
        for ix in pick:
            bad = rng.choice([5.0, 410.0])
            vit.at[ix, "vital_value"] = bad
            add("fact_vital_sign", vit.at[ix, "patient_id"], "out_of_range_vital",
                f"BMI value {bad} outside plausible range")

    # 3. Duplicate patient rows in a fact table (same encounter duplicated)
    enc = tables["fact_encounter"]
    if len(enc):
        dup_n = min(max(1, n_issues // 3), len(enc))
        dup_rows = enc.sample(n=dup_n, random_state=int(rng.integers(0, 1_000_000)))
        tables["fact_encounter"] = pd.concat([enc, dup_rows], ignore_index=True)
        for p in dup_rows["patient_id"]:
            add("fact_encounter", p, "duplicate_row", "Duplicate encounter row")

    return pd.DataFrame(issues, columns=["issue_id", "source_table", "patient_id", "issue_type", "issue_detail"])


# ---------------------------------------------------------------------------
# Output helpers
# ---------------------------------------------------------------------------
def write_output_readme(output_dir: str, args, row_counts: dict):
    readme = os.path.join(output_dir, "README.md")
    lines = [
        "# Synthetic EHR dataset (generated)",
        "",
        "**This data is entirely synthetic.** It contains no PHI and no real",
        "patient information. It was produced by `src/generate_synthetic_ehr.py`",
        "for a portfolio real-world evidence cohort study and is illustrative only.",
        "",
        "## Generation parameters",
        "",
        f"- patients: {args.patients}",
        f"- seed: {args.seed}",
        f"- format: {args.format}",
        f"- chunk size: {args.chunk_size}",
        "",
        "## Row counts",
        "",
        "| table | rows |",
        "| --- | --- |",
    ]
    for t in cfg.TABLE_NAMES:
        lines.append(f"| {t} | {row_counts.get(t, 0):,} |")
    lines += ["", "Reproduce with the same `--seed` to obtain an identical dataset."]
    with open(readme, "w") as f:
        f.write("\n".join(lines) + "\n")


def write_metadata(output_dir: str, args, row_counts: dict):
    meta = {
        "dataset": "synthetic_rwe_ehr",
        "synthetic": True,
        "contains_phi": False,
        "parameters": {
            "patients": args.patients,
            "seed": args.seed,
            "format": args.format,
            "chunk_size": args.chunk_size,
        },
        "row_counts": {t: int(row_counts.get(t, 0)) for t in cfg.TABLE_NAMES},
    }
    with open(os.path.join(output_dir, "dataset_metadata.json"), "w") as f:
        json.dump(meta, f, indent=2)
    # also one tiny metadata file per table (row counts)
    for t in cfg.TABLE_NAMES:
        with open(os.path.join(output_dir, f"{t}_metadata.json"), "w") as f:
            json.dump({"table": t, "rows": int(row_counts.get(t, 0)), "synthetic": True}, f, indent=2)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def parse_args(argv=None):
    d = cfg.DEFAULTS
    p = argparse.ArgumentParser(description="Generate a synthetic EHR-style RWE dataset (no PHI).")
    p.add_argument("--patients", type=int, default=d["patients"], help="Number of patients to generate.")
    p.add_argument("--output-dir", default=d["output_dir"], help="Directory to write tables into.")
    p.add_argument("--seed", type=int, default=d["seed"], help="Random seed for reproducibility.")
    p.add_argument("--format", choices=["csv", "parquet"], default=d["format"], help="Output file format.")
    p.add_argument("--chunk-size", type=int, default=d["chunk_size"], help="Patients per generation chunk.")
    return p.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    if args.patients <= 0:
        log.error("--patients must be positive")
        return 1
    os.makedirs(args.output_dir, exist_ok=True)

    rng = np.random.default_rng(args.seed)
    start_date = date.fromisoformat(cfg.STUDY_START)

    writers = {t: TableWriter(t, args.output_dir, args.format) for t in cfg.TABLE_NAMES}

    n_chunks = (args.patients + args.chunk_size - 1) // args.chunk_size
    log.info("Generating %s synthetic patients in %d chunk(s) -> %s (%s)",
             f"{args.patients:,}", n_chunks, args.output_dir, args.format)

    generated = 0
    for c in range(n_chunks):
        lo = c * args.chunk_size
        hi = min(lo + args.chunk_size, args.patients)
        ids = np.arange(lo, hi)
        tables = generate_chunk(rng, ids, start_date)
        for name, df in tables.items():
            writers[name].write(df)
        generated += len(ids)
        log.info("  chunk %d/%d  (%s / %s patients)", c + 1, n_chunks,
                 f"{generated:,}", f"{args.patients:,}")

    row_counts = {}
    for name, w in writers.items():
        w.close()
        row_counts[name] = w.rows

    # ---- Validation: no table should be empty ----------------------------
    empty = [t for t, n in row_counts.items() if n == 0]
    if empty:
        log.error("Validation FAILED — empty table(s): %s", ", ".join(empty))
        return 2

    write_metadata(args.output_dir, args, row_counts)
    write_output_readme(args.output_dir, args, row_counts)

    log.info("Done. Row counts:")
    for t in cfg.TABLE_NAMES:
        log.info("  %-26s %12s", t, f"{row_counts[t]:,}")
    log.info("Wrote metadata + synthetic-data README to %s", args.output_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
