#!/usr/bin/env python3
"""
create_analysis_features.py
===========================

Reconstruct the analytic cohort and feature table from the raw SYNTHETIC
EHR-style tables, mirroring the SQL cohort-construction logic in `sql/`.

This is the Python "feature engineering" step of the RWE pipeline. Rather than
trusting the pre-built `analysis_feature_table` emitted by the generator, we
rebuild it from the fact tables (eligibility -> index/exposure -> baseline
covariates -> follow-up outcomes). That both demonstrates the cohort logic and
serves as a cross-check on the generator.

SYNTHETIC DATA ONLY — no PHI, no real patients, not Truveta or any proprietary
EHR data.

Example
-------
    python src/create_analysis_features.py --input-dir data/raw --output-dir data/curated
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config as cfg  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(levelname)-7s  %(message)s", datefmt="%H:%M:%S")
log = logging.getLogger("create_analysis_features")

DIABETES_MEDS = set(cfg.MEDICATION_CONCEPTS.keys())


# ---------------------------------------------------------------------------
# IO helpers (transparently read CSV or Parquet)
# ---------------------------------------------------------------------------
def read_table(input_dir: str, name: str) -> pd.DataFrame:
    csv_path = os.path.join(input_dir, f"{name}.csv")
    pq_path = os.path.join(input_dir, f"{name}.parquet")
    if os.path.exists(pq_path):
        return pd.read_parquet(pq_path)
    if os.path.exists(csv_path):
        return pd.read_csv(csv_path)
    raise FileNotFoundError(f"Could not find {name}.csv or {name}.parquet in {input_dir}")


def closest_measure(facts: pd.DataFrame, index_dates: pd.DataFrame, concept_col: str,
                    concept_val: str, date_col: str, value_col: str,
                    window: tuple[int, int]) -> pd.Series:
    """
    For each patient, return the value of `concept_val` measured closest to the
    index date within `window` (days, inclusive). Implements the "closest lab to
    index" rule used throughout RWE baseline/follow-up extraction.

    `index_dates` is a DataFrame with columns [patient_id, index_date].
    """
    sub = facts[facts[concept_col] == concept_val][["patient_id", date_col, value_col]].copy()
    sub = sub.merge(index_dates, on="patient_id", how="inner")
    sub["delta"] = (sub[date_col] - sub["index_date"]).dt.days
    sub = sub[(sub["delta"] >= window[0]) & (sub["delta"] <= window[1])]
    sub["abs_delta"] = sub["delta"].abs()
    sub = sub.sort_values(["patient_id", "abs_delta"]).groupby("patient_id", as_index=True).first()
    return sub[value_col]


def build_features(input_dir: str) -> tuple[pd.DataFrame, dict]:
    """Reconstruct the analysis feature table and capture attrition counts."""
    log.info("Loading raw tables from %s", input_dir)
    dim = read_table(input_dir, "dim_patient")
    cond = read_table(input_dir, "fact_condition")
    med = read_table(input_dir, "fact_medication_order")
    lab = read_table(input_dir, "fact_lab_result")
    vital = read_table(input_dir, "fact_vital_sign")
    enc = read_table(input_dir, "fact_encounter")
    outcome = read_table(input_dir, "fact_outcome")

    # Parse dates
    for df, col in [(cond, "condition_date"), (med, "order_date"), (lab, "lab_date"),
                    (vital, "vital_date"), (enc, "encounter_date")]:
        df[col] = pd.to_datetime(df[col])
    dim["observation_start_date"] = pd.to_datetime(dim["observation_start_date"])

    attrition = {}
    attrition["source_population"] = int(dim["patient_id"].nunique())

    # ---- Step 1: adults ---------------------------------------------------
    adults = dim[dim["age_at_index"] >= cfg.MIN_ADULT_AGE].copy()
    attrition["adults_18plus"] = int(adults["patient_id"].nunique())

    # ---- Step 2: first T2DM diagnosis ------------------------------------
    t2dm = (cond[cond["condition_concept"] == "Type 2 Diabetes"]
            .groupby("patient_id")["condition_date"].min().rename("first_t2dm_dx_date"))
    has_t2dm = adults.merge(t2dm, on="patient_id", how="inner")
    attrition["new_t2dm"] = int(has_t2dm["patient_id"].nunique())

    # ---- Step 3: exclude any Type 1 Diabetes -----------------------------
    t1dm_ids = set(cond.loc[cond["condition_concept"] == "Type 1 Diabetes", "patient_id"])
    has_t2dm = has_t2dm[~has_t2dm["patient_id"].isin(t1dm_ids)]
    attrition["exclude_t1dm"] = int(has_t2dm["patient_id"].nunique())

    # ---- Step 4: index = first diabetes med on/after first T2DM dx --------
    med_dm = med[med["medication_concept"].isin(DIABETES_MEDS)].merge(
        has_t2dm[["patient_id", "first_t2dm_dx_date"]], on="patient_id", how="inner")
    med_dm = med_dm[med_dm["order_date"] >= med_dm["first_t2dm_dx_date"]]
    med_dm = med_dm.sort_values(["patient_id", "order_date"])
    index = med_dm.groupby("patient_id").first().reset_index()
    index = index.rename(columns={"order_date": "index_date", "medication_concept": "index_medication"})
    index = index[["patient_id", "index_date", "index_medication", "first_t2dm_dx_date"]]
    attrition["has_index_medication"] = int(index["patient_id"].nunique())

    # ---- Step 5: new-user design — exclude prior GLP-1 in baseline -------
    idx_dates = index.set_index("patient_id")["index_date"]
    glp1_orders = med[med["medication_concept"] == "GLP-1 receptor agonist"].merge(
        index[["patient_id", "index_date"]], on="patient_id", how="inner")
    prior_glp1 = set(glp1_orders.loc[glp1_orders["order_date"] < glp1_orders["index_date"], "patient_id"])
    index = index[~index["patient_id"].isin(prior_glp1)]
    attrition["new_user"] = int(index["patient_id"].nunique())

    # ---- Exposure assignment ---------------------------------------------
    index["exposure_group"] = np.where(
        index["index_medication"] == "GLP-1 receptor agonist", "GLP1_INITIATOR", "NON_GLP1_INITIATOR")
    index["glp1_initiator"] = (index["exposure_group"] == "GLP1_INITIATOR").astype(int)

    idx_dates = index.set_index("patient_id")["index_date"].reset_index()

    # ---- Baseline covariates (closest-to-index) --------------------------
    log.info("Extracting baseline covariates (closest-to-index labs/vitals)")
    feat = index.merge(adults, on="patient_id", how="left")
    bw = cfg.BASELINE_HBA1C_WINDOW
    feat["baseline_hba1c"] = feat["patient_id"].map(closest_measure(lab, idx_dates, "lab_concept", "HbA1c", "lab_date", "lab_value", bw))
    feat["baseline_ldl"] = feat["patient_id"].map(closest_measure(lab, idx_dates, "lab_concept", "LDL", "lab_date", "lab_value", bw))
    feat["baseline_egfr"] = feat["patient_id"].map(closest_measure(lab, idx_dates, "lab_concept", "eGFR", "lab_date", "lab_value", bw))
    feat["baseline_bmi"] = feat["patient_id"].map(closest_measure(vital, idx_dates, "vital_concept", "BMI", "vital_date", "vital_value", bw))
    feat["baseline_sbp"] = feat["patient_id"].map(closest_measure(vital, idx_dates, "vital_concept", "Systolic blood pressure", "vital_date", "vital_value", bw))
    feat["baseline_dbp"] = feat["patient_id"].map(closest_measure(vital, idx_dates, "vital_concept", "Diastolic blood pressure", "vital_date", "vital_value", bw))

    # ---- Comorbidity flags (condition on/before index) -------------------
    cond_idx = cond.merge(index[["patient_id", "index_date"]], on="patient_id", how="inner")
    cond_idx = cond_idx[cond_idx["condition_date"] <= cond_idx["index_date"]]
    comorbid_map = {
        "comorbid_hypertension": "Hypertension",
        "comorbid_obesity": "Obesity",
        "comorbid_ckd": "Chronic Kidney Disease",
        "comorbid_cvd": "Cardiovascular Disease",
        "comorbid_depression": "Depression",
    }
    for col, concept in comorbid_map.items():
        ids = set(cond_idx.loc[cond_idx["condition_concept"] == concept, "patient_id"])
        feat[col] = feat["patient_id"].isin(ids).astype(int)

    # ---- Baseline utilization --------------------------------------------
    enc_base = enc.merge(index[["patient_id", "index_date"]], on="patient_id", how="inner")
    enc_base = enc_base[enc_base["encounter_date"] < enc_base["index_date"]]
    util = enc_base.groupby("patient_id").size().rename("baseline_encounter_count")
    feat["baseline_encounter_count"] = feat["patient_id"].map(util).fillna(0).astype(int)

    # ---- Follow-up HbA1c & derived outcomes ------------------------------
    log.info("Extracting follow-up outcomes")
    fw = cfg.FOLLOWUP_HBA1C_WINDOW
    feat["followup_hba1c"] = feat["patient_id"].map(closest_measure(lab, idx_dates, "lab_concept", "HbA1c", "lab_date", "lab_value", fw))
    feat["hba1c_change_12m"] = (feat["followup_hba1c"] - feat["baseline_hba1c"]).round(2)
    feat["achieved_hba1c_under_7"] = np.where(feat["followup_hba1c"].notna(), (feat["followup_hba1c"] < 7.0).astype(float), np.nan)
    feat["missing_followup_hba1c"] = feat["followup_hba1c"].isna().astype(int)

    # ---- Merge utilization/event outcomes from fact_outcome --------------
    out_cols = ["patient_id", "ed_visit_12m", "hospitalization_12m",
                "medication_discontinuation_12m", "time_to_discontinuation_days",
                "censoring_flag", "lost_to_followup"]
    feat = feat.merge(outcome[out_cols], on="patient_id", how="left")

    # ---- Cleaning: set physiologically impossible values to NaN ----------
    # The generator injects a small number of impossible labs/vitals. Curation
    # nulls them so they do not distort the analysis; the DQ layer still counts
    # them against the raw data.
    feat.loc[(feat["baseline_hba1c"] < 2) | (feat["baseline_hba1c"] > 20), "baseline_hba1c"] = np.nan
    feat.loc[(feat["followup_hba1c"] < 2) | (feat["followup_hba1c"] > 20), "followup_hba1c"] = np.nan
    feat.loc[(feat["baseline_bmi"] < 10) | (feat["baseline_bmi"] > 80), "baseline_bmi"] = np.nan
    feat["hba1c_change_12m"] = (feat["followup_hba1c"] - feat["baseline_hba1c"]).round(2)
    feat["achieved_hba1c_under_7"] = np.where(
        feat["followup_hba1c"].notna(), (feat["followup_hba1c"] < 7.0).astype(float), np.nan)
    feat["missing_followup_hba1c"] = feat["followup_hba1c"].isna().astype(int)

    attrition["final_analytic_cohort"] = int(feat["patient_id"].nunique())

    # ---- Final column order ----------------------------------------------
    cols = [
        "patient_id", "exposure_group", "glp1_initiator", "index_date", "index_medication",
        "age_at_index", "sex", "race", "ethnicity", "region", "insurance_type",
        "socioeconomic_risk_score", "baseline_bmi", "baseline_hba1c", "baseline_ldl",
        "baseline_egfr", "baseline_sbp", "baseline_dbp",
        "comorbid_hypertension", "comorbid_obesity", "comorbid_ckd", "comorbid_cvd",
        "comorbid_depression", "baseline_encounter_count", "followup_hba1c",
        "hba1c_change_12m", "achieved_hba1c_under_7", "ed_visit_12m", "hospitalization_12m",
        "medication_discontinuation_12m", "time_to_discontinuation_days", "censoring_flag",
        "lost_to_followup", "missing_followup_hba1c",
    ]
    feat["index_date"] = feat["index_date"].dt.date.astype(str)
    feat = feat[cols]
    return feat, attrition


def main(argv=None):
    p = argparse.ArgumentParser(description="Build the RWE analysis feature table from raw synthetic EHR tables.")
    p.add_argument("--input-dir", default="data/raw")
    p.add_argument("--output-dir", default="data/curated")
    p.add_argument("--format", choices=["csv", "parquet"], default="csv")
    args = p.parse_args(argv)

    os.makedirs(args.output_dir, exist_ok=True)
    feat, attrition = build_features(args.input_dir)

    if feat.empty:
        log.error("Validation FAILED — feature table is empty")
        return 2

    out_path = os.path.join(args.output_dir, f"analysis_feature_table.{args.format}")
    if args.format == "parquet":
        feat.to_parquet(out_path, index=False)
    else:
        feat.to_csv(out_path, index=False)

    with open(os.path.join(args.output_dir, "cohort_attrition.json"), "w") as f:
        json.dump(attrition, f, indent=2)

    log.info("Wrote %s rows -> %s", f"{len(feat):,}", out_path)
    log.info("Cohort attrition: %s", json.dumps(attrition))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
