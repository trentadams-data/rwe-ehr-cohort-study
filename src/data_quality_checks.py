#!/usr/bin/env python3
"""
data_quality_checks.py
======================

Run data-quality (DQ) checks on the SYNTHETIC EHR tables and the curated
analysis feature table, mirroring `sql/06_data_quality_checks.sql`.

Writes a tidy DQ summary (counts by check) to the analytics zone so the report
and portfolio metrics can reference exactly how many issues were detected.

SYNTHETIC DATA ONLY — no PHI, no real patients.

Example
-------
    python src/data_quality_checks.py --input-dir data/raw --curated-dir data/curated \
        --output-dir data/analytics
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
from create_analysis_features import read_table  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(levelname)-7s  %(message)s", datefmt="%H:%M:%S")
log = logging.getLogger("data_quality_checks")

# Plausible bounds for impossible-value detection
HBA1C_BOUNDS = (2.0, 20.0)
BMI_BOUNDS = (10.0, 80.0)


def run_checks(input_dir: str, curated_dir: str) -> pd.DataFrame:
    lab = read_table(input_dir, "fact_lab_result")
    vital = read_table(input_dir, "fact_vital_sign")
    feat = read_table(curated_dir, "analysis_feature_table")

    checks = []

    def add(check_name, n, detail):
        checks.append({"check_name": check_name, "issue_count": int(n), "detail": detail})

    # 1. Duplicate patient rows in the feature table (should be 0 — one row/patient)
    dup_patients = int(feat["patient_id"].duplicated().sum())
    add("duplicate_patient_rows", dup_patients, "Patients appearing more than once in analysis_feature_table")

    # 2. Impossible HbA1c lab values
    hba1c = lab[lab["lab_concept"] == "HbA1c"]
    bad_hba1c = int(((hba1c["lab_value"] < HBA1C_BOUNDS[0]) | (hba1c["lab_value"] > HBA1C_BOUNDS[1])).sum())
    add("impossible_hba1c_value", bad_hba1c, f"HbA1c outside [{HBA1C_BOUNDS[0]}, {HBA1C_BOUNDS[1]}] %")

    # 3. Impossible eGFR (non-positive)
    egfr = lab[lab["lab_concept"] == "eGFR"]
    bad_egfr = int((egfr["lab_value"] <= 0).sum())
    add("impossible_egfr_value", bad_egfr, "eGFR <= 0")

    # 4. Out-of-range BMI vitals
    bmi = vital[vital["vital_concept"] == "BMI"]
    bad_bmi = int(((bmi["vital_value"] < BMI_BOUNDS[0]) | (bmi["vital_value"] > BMI_BOUNDS[1])).sum())
    add("out_of_range_bmi", bad_bmi, f"BMI outside [{BMI_BOUNDS[0]}, {BMI_BOUNDS[1]}] kg/m2")

    # 5. Missing exposure group
    miss_exp = int(feat["exposure_group"].isna().sum() + (feat["exposure_group"] == "").sum())
    add("missing_exposure_group", miss_exp, "Cohort rows with no exposure assignment")

    # 6. Missing index date
    miss_idx = int(feat["index_date"].isna().sum())
    add("missing_index_date", miss_idx, "Cohort rows with no index date")

    # 7. Patients assigned to both exposure groups
    both = int((feat.groupby("patient_id")["exposure_group"].nunique() > 1).sum())
    add("both_exposure_groups", both, "Patients with more than one exposure group")

    # 8. Negative follow-up / time-to-discontinuation
    neg_ttd = int((feat["time_to_discontinuation_days"] < 0).sum())
    add("negative_followup_time", neg_ttd, "time_to_discontinuation_days < 0")

    # 9. Invalid exposure label
    valid = {"GLP1_INITIATOR", "NON_GLP1_INITIATOR"}
    bad_label = int((~feat["exposure_group"].isin(valid)).sum())
    add("invalid_exposure_label", bad_label, "exposure_group not in expected set")

    return pd.DataFrame(checks)


def main(argv=None):
    p = argparse.ArgumentParser(description="Run DQ checks on synthetic EHR + curated tables.")
    p.add_argument("--input-dir", default="data/raw")
    p.add_argument("--curated-dir", default="data/curated")
    p.add_argument("--output-dir", default="data/analytics")
    args = p.parse_args(argv)

    os.makedirs(args.output_dir, exist_ok=True)
    summary = run_checks(args.input_dir, args.curated_dir)

    # Also surface the generator's recorded issues by type, if present.
    issue_by_type = {}
    try:
        dq = read_table(args.input_dir, "data_quality_issue")
        issue_by_type = dq["issue_type"].value_counts().to_dict()
    except FileNotFoundError:
        pass

    out_csv = os.path.join(args.output_dir, "data_quality_summary.csv")
    summary.to_csv(out_csv, index=False)
    total = int(summary["issue_count"].sum())
    with open(os.path.join(args.output_dir, "data_quality_summary.json"), "w") as f:
        json.dump({
            "total_issues_detected": total,
            "checks": summary.to_dict(orient="records"),
            "recorded_issue_types": {k: int(v) for k, v in issue_by_type.items()},
        }, f, indent=2)

    log.info("DQ checks complete — %d total issues detected across %d checks", total, len(summary))
    for _, r in summary.iterrows():
        log.info("  %-26s %6d", r["check_name"], r["issue_count"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
