#!/usr/bin/env python3
"""
export_visuals.py
=================

Run the statistical analysis for the SYNTHETIC RWE cohort study and export:

  * summary tables (baseline characteristics, SMD balance, outcomes) -> analytics
  * eight PNG figures -> visuals/
  * a machine-readable `portfolio_metrics.json` (headline KPIs + chart datasets)
    for the portfolio site
  * a data-driven `reports/results_summary.md`

Analysis stages
---------------
cohort attrition -> baseline characteristics + SMD (unadjusted) -> missingness
-> unadjusted outcomes -> propensity score (logistic) -> inverse-probability
weighting -> covariate balance after weighting -> regression-adjusted outcomes
-> sensitivity analyses (complete-case, exclude advanced CKD, stabilized IPW).

LANGUAGE: results are described with careful observational language
("associated with", "after adjustment", "observed"). This is a SYNTHETIC data
simulation and is NOT causal proof.

SYNTHETIC DATA ONLY — no PHI, no real patients, no proprietary EHR data.

Example
-------
    python src/export_visuals.py --curated-dir data/curated --analytics-dir data/analytics \
        --visuals-dir visuals
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys

import numpy as np
import pandas as pd

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

import statsmodels.api as sm  # noqa: E402
import statsmodels.formula.api as smf  # noqa: E402
from sklearn.linear_model import LogisticRegression  # noqa: E402
from sklearn.preprocessing import StandardScaler  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config as cfg  # noqa: E402
from create_analysis_features import read_table  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(levelname)-7s  %(message)s", datefmt="%H:%M:%S")
log = logging.getLogger("export_visuals")

# Brand palette (matches the portfolio site)
FOREST = "#245744"
STEEL = "#526F78"
GOLD = "#D9AD4E"
ORANGE = "#B85F3C"
INK = "#17201C"
GREY = "#68716C"

DISCLAIMER = ("All figures are produced from synthetic data generated for a portfolio "
              "simulation. They are illustrative only, contain no PHI, and are not clinical "
              "evidence or causal proof.")

# Confounders used for the propensity model and regression adjustment
CONTINUOUS_COVARS = ["age_at_index", "baseline_bmi", "baseline_hba1c", "baseline_ldl",
                     "baseline_egfr", "baseline_sbp", "socioeconomic_risk_score",
                     "baseline_encounter_count"]
BINARY_COVARS = ["comorbid_hypertension", "comorbid_obesity", "comorbid_ckd",
                 "comorbid_cvd", "comorbid_depression"]
CATEGORICAL_COVARS = ["sex", "insurance_type", "region"]


# ---------------------------------------------------------------------------
# Standardized mean differences
# ---------------------------------------------------------------------------
def wmean(x, w):
    return np.sum(w * x) / np.sum(w)


def wvar(x, w):
    m = wmean(x, w)
    return np.sum(w * (x - m) ** 2) / np.sum(w)


def smd_continuous(x_t, x_c, w_t=None, w_c=None):
    if w_t is None:
        mt, mc, vt, vc = x_t.mean(), x_c.mean(), x_t.var(ddof=1), x_c.var(ddof=1)
    else:
        mt, mc, vt, vc = wmean(x_t, w_t), wmean(x_c, w_c), wvar(x_t, w_t), wvar(x_c, w_c)
    denom = np.sqrt((vt + vc) / 2)
    return 0.0 if denom == 0 else (mt - mc) / denom


def smd_binary(x_t, x_c, w_t=None, w_c=None):
    pt = x_t.mean() if w_t is None else wmean(x_t, w_t)
    pc = x_c.mean() if w_c is None else wmean(x_c, w_c)
    denom = np.sqrt((pt * (1 - pt) + pc * (1 - pc)) / 2)
    return 0.0 if denom == 0 else (pt - pc) / denom


# ---------------------------------------------------------------------------
# Analysis
# ---------------------------------------------------------------------------
def load_data(curated_dir, analytics_dir, input_dir):
    feat = read_table(curated_dir, "analysis_feature_table")
    attrition = {}
    apath = os.path.join(curated_dir, "cohort_attrition.json")
    if os.path.exists(apath):
        attrition = json.load(open(apath))
    dq = {}
    dpath = os.path.join(analytics_dir, "data_quality_summary.json")
    if os.path.exists(dpath):
        dq = json.load(open(dpath))
    return feat, attrition, dq


def design_matrix(df):
    """One-hot design matrix of confounders for the propensity model."""
    X = df[CONTINUOUS_COVARS + BINARY_COVARS].copy()
    for c in CATEGORICAL_COVARS:
        dummies = pd.get_dummies(df[c], prefix=c, drop_first=True)
        X = pd.concat([X, dummies], axis=1)
    X = X.astype(float)
    # Mean-impute the small number of curated-to-NaN baseline values so the
    # propensity model has a complete design matrix.
    return X.fillna(X.mean())


def fit_propensity(df):
    X = design_matrix(df)
    y = df["glp1_initiator"].astype(int).values
    scaler = StandardScaler()
    Xs = scaler.fit_transform(X)
    model = LogisticRegression(max_iter=1000, C=1.0)
    model.fit(Xs, y)
    ps = model.predict_proba(Xs)[:, 1]
    ps = np.clip(ps, 0.02, 0.98)   # avoid extreme weights
    return ps


def ate_weights(t, ps, stabilized=False):
    if stabilized:
        p = t.mean()
        w = np.where(t == 1, p / ps, (1 - p) / (1 - ps))
    else:
        w = np.where(t == 1, 1 / ps, 1 / (1 - ps))
    # trim at the 99th percentile to limit influence of extreme weights
    cap = np.percentile(w, 99)
    return np.minimum(w, cap)


def baseline_table(df):
    """Baseline characteristics by exposure group with unadjusted SMD."""
    t = df["glp1_initiator"] == 1
    rows = []
    label = {
        "age_at_index": "Age at index (years)",
        "baseline_hba1c": "Baseline HbA1c (%)",
        "baseline_bmi": "Baseline BMI (kg/m2)",
        "baseline_ldl": "Baseline LDL (mg/dL)",
        "baseline_egfr": "Baseline eGFR",
        "baseline_sbp": "Baseline SBP (mmHg)",
        "socioeconomic_risk_score": "Socioeconomic risk score",
        "baseline_encounter_count": "Baseline encounters (n)",
        "comorbid_hypertension": "Hypertension (%)",
        "comorbid_obesity": "Obesity (%)",
        "comorbid_ckd": "Chronic kidney disease (%)",
        "comorbid_cvd": "Cardiovascular disease (%)",
        "comorbid_depression": "Depression (%)",
    }
    for c in CONTINUOUS_COVARS:
        xt, xc = df.loc[t, c].dropna(), df.loc[~t, c].dropna()
        rows.append({"variable": label[c], "key": c, "type": "continuous",
                     "glp1": round(xt.mean(), 2), "comparator": round(xc.mean(), 2),
                     "smd": round(smd_continuous(xt, xc), 3)})
    for c in BINARY_COVARS:
        xt, xc = df.loc[t, c], df.loc[~t, c]
        rows.append({"variable": label[c], "key": c, "type": "binary",
                     "glp1": round(100 * xt.mean(), 1), "comparator": round(100 * xc.mean(), 1),
                     "smd": round(smd_binary(xt, xc), 3)})
    return pd.DataFrame(rows)


def balance_before_after(df, ps):
    """SMD per covariate, before and after ATE weighting."""
    t = (df["glp1_initiator"] == 1).values
    w = ate_weights(df["glp1_initiator"].values, ps)
    rows = []
    for c in CONTINUOUS_COVARS:
        x = df[c].fillna(df[c].mean()).values
        before = smd_continuous(x[t], x[~t])
        after = smd_continuous(x[t], x[~t], w[t], w[~t])
        rows.append({"variable": c, "before": round(abs(before), 3), "after": round(abs(after), 3)})
    for c in BINARY_COVARS:
        x = df[c].values.astype(float)
        before = smd_binary(x[t], x[~t])
        after = smd_binary(x[t], x[~t], w[t], w[~t])
        rows.append({"variable": c, "before": round(abs(before), 3), "after": round(abs(after), 3)})
    return pd.DataFrame(rows), w


def adjusted_hba1c(df, w):
    """Unadjusted, regression-adjusted, and IPW-adjusted 12m HbA1c difference."""
    cc = df[df["hba1c_change_12m"].notna()].copy()
    # Median-impute the few curated-to-NaN baseline covariates for the models.
    cc[CONTINUOUS_COVARS] = cc[CONTINUOUS_COVARS].fillna(cc[CONTINUOUS_COVARS].median())
    t = cc["glp1_initiator"] == 1

    unadj = cc.loc[t, "hba1c_change_12m"].mean() - cc.loc[~t, "hba1c_change_12m"].mean()

    # Regression adjustment (OLS with confounders)
    formula = ("hba1c_change_12m ~ glp1_initiator + " +
               " + ".join(CONTINUOUS_COVARS + BINARY_COVARS) +
               " + C(sex) + C(insurance_type) + C(region)")
    ols = smf.ols(formula, data=cc).fit()
    adj_ols = ols.params["glp1_initiator"]
    ci_ols = ols.conf_int().loc["glp1_initiator"].tolist()

    # IPW adjustment (weighted least squares on treatment indicator)
    wcc = w[df["hba1c_change_12m"].notna().values]
    wls = sm.WLS(cc["hba1c_change_12m"].values,
                 sm.add_constant(cc["glp1_initiator"].values.astype(float)),
                 weights=wcc).fit()
    adj_ipw = wls.params[1]
    ci_ipw = wls.conf_int()[1].tolist()

    return {
        "n_complete_case": int(len(cc)),
        "unadjusted_diff": round(float(unadj), 3),
        "adjusted_ols_diff": round(float(adj_ols), 3),
        "adjusted_ols_ci": [round(float(ci_ols[0]), 3), round(float(ci_ols[1]), 3)],
        "adjusted_ipw_diff": round(float(adj_ipw), 3),
        "adjusted_ipw_ci": [round(float(ci_ipw[0]), 3), round(float(ci_ipw[1]), 3)],
    }


def binary_outcomes(df):
    t = df["glp1_initiator"] == 1
    out = {}
    for col in ["hospitalization_12m", "ed_visit_12m", "medication_discontinuation_12m"]:
        out[col] = {"glp1": round(100 * df.loc[t, col].mean(), 1),
                    "comparator": round(100 * df.loc[~t, col].mean(), 1)}
    cc = df[df["achieved_hba1c_under_7"].notna()]
    tcc = cc["glp1_initiator"] == 1
    out["achieved_hba1c_under_7"] = {
        "glp1": round(100 * cc.loc[tcc, "achieved_hba1c_under_7"].mean(), 1),
        "comparator": round(100 * cc.loc[~tcc, "achieved_hba1c_under_7"].mean(), 1)}
    return out


def sensitivity(df, ps):
    """Adjusted HbA1c difference under alternative cohort definitions."""
    results = []
    base_w = ate_weights(df["glp1_initiator"].values, ps)

    # Primary (complete-case OLS) for reference
    results.append({"analysis": "Primary (complete-case, regression-adjusted)",
                    **{k: adjusted_hba1c(df, base_w)[k] for k in ["adjusted_ols_diff", "adjusted_ols_ci"]}})

    # Exclude advanced CKD (eGFR < 30 or CKD flag)
    sub = df[(df["comorbid_ckd"] == 0) & (df["baseline_egfr"] >= 30)].copy()
    ps_sub = fit_propensity(sub)
    w_sub = ate_weights(sub["glp1_initiator"].values, ps_sub)
    r = adjusted_hba1c(sub, w_sub)
    results.append({"analysis": "Exclude advanced CKD", "adjusted_ols_diff": r["adjusted_ols_diff"],
                    "adjusted_ols_ci": r["adjusted_ols_ci"]})

    # IPW estimator (stabilized weights)
    w_stab = ate_weights(df["glp1_initiator"].values, ps, stabilized=True)
    r2 = adjusted_hba1c(df, w_stab)
    results.append({"analysis": "Stabilized IPW estimator", "adjusted_ols_diff": r2["adjusted_ipw_diff"],
                    "adjusted_ols_ci": r2["adjusted_ipw_ci"]})

    return results


# ---------------------------------------------------------------------------
# Visuals
# ---------------------------------------------------------------------------
def _save(fig, path):
    fig.tight_layout()
    fig.savefig(path, dpi=130, bbox_inches="tight")
    plt.close(fig)
    log.info("  wrote %s", path)


def viz_attrition(attrition, path):
    order = ["source_population", "adults_18plus", "new_t2dm", "exclude_t1dm",
             "has_index_medication", "new_user", "final_analytic_cohort"]
    labels = ["Source population", "Adults 18+", "New T2DM dx", "Exclude T1DM",
              "Has index med", "New user (no prior GLP-1)", "Final analytic cohort"]
    vals = [attrition.get(k, 0) for k in order]
    fig, ax = plt.subplots(figsize=(8, 4.5))
    y = np.arange(len(vals))[::-1]
    ax.barh(y, vals, color=FOREST)
    for yi, v in zip(y, vals):
        ax.text(v, yi, f" {v:,}", va="center", fontsize=9, color=INK)
    ax.set_yticks(y); ax.set_yticklabels(labels, fontsize=9)
    ax.set_xlabel("Patients"); ax.set_title("Cohort attrition (synthetic)")
    ax.spines[["top", "right"]].set_visible(False)
    _save(fig, path)


def viz_baseline_hba1c(df, path):
    t = df["glp1_initiator"] == 1
    fig, ax = plt.subplots(figsize=(7, 4.2))
    bins = np.linspace(5.5, 13.5, 33)
    ax.hist(df.loc[t, "baseline_hba1c"].dropna(), bins=bins, alpha=0.6, color=FOREST, label="GLP-1 initiator", density=True)
    ax.hist(df.loc[~t, "baseline_hba1c"].dropna(), bins=bins, alpha=0.6, color=STEEL, label="Non-GLP-1 initiator", density=True)
    ax.set_xlabel("Baseline HbA1c (%)"); ax.set_ylabel("Density")
    ax.set_title("Baseline HbA1c by exposure group (synthetic)")
    ax.legend(fontsize=9); ax.spines[["top", "right"]].set_visible(False)
    _save(fig, path)


def viz_ps(df, ps, path):
    t = (df["glp1_initiator"] == 1).values
    fig, ax = plt.subplots(figsize=(7, 4.2))
    bins = np.linspace(0, 1, 31)
    ax.hist(ps[t], bins=bins, alpha=0.6, color=FOREST, label="GLP-1 initiator", density=True)
    ax.hist(ps[~t], bins=bins, alpha=0.6, color=STEEL, label="Non-GLP-1 initiator", density=True)
    ax.set_xlabel("Estimated propensity score"); ax.set_ylabel("Density")
    ax.set_title("Propensity score overlap (synthetic)")
    ax.legend(fontsize=9); ax.spines[["top", "right"]].set_visible(False)
    _save(fig, path)


def viz_smd(balance, path):
    b = balance.sort_values("before")
    fig, ax = plt.subplots(figsize=(7, 5))
    y = np.arange(len(b))
    ax.scatter(b["before"], y, color=ORANGE, label="Before weighting", zorder=3)
    ax.scatter(b["after"], y, color=FOREST, label="After IPW", zorder=3)
    for yi, (bef, aft) in enumerate(zip(b["before"], b["after"])):
        ax.plot([bef, aft], [yi, yi], color=GREY, lw=0.8, zorder=1)
    ax.axvline(0.1, color=GREY, ls="--", lw=1)
    ax.set_yticks(y); ax.set_yticklabels(b["variable"], fontsize=8)
    ax.set_xlabel("|Standardized mean difference|")
    ax.set_title("Covariate balance before vs after weighting (synthetic)")
    ax.legend(fontsize=9); ax.spines[["top", "right"]].set_visible(False)
    _save(fig, path)


def viz_adjusted(hba1c, path):
    labels = ["Unadjusted", "Regression-adjusted", "IPW-adjusted"]
    vals = [hba1c["unadjusted_diff"], hba1c["adjusted_ols_diff"], hba1c["adjusted_ipw_diff"]]
    cis = [None, hba1c["adjusted_ols_ci"], hba1c["adjusted_ipw_ci"]]
    fig, ax = plt.subplots(figsize=(7, 4.2))
    x = np.arange(len(vals))
    ax.bar(x, vals, color=[STEEL, FOREST, GOLD], width=0.6)
    for xi, v, ci in zip(x, vals, cis):
        if ci:
            ax.plot([xi, xi], ci, color=INK, lw=1.5)
        ax.text(xi, v - 0.02, f"{v:+.2f}", ha="center", va="top", fontsize=9, color="white")
    ax.axhline(0, color=GREY, lw=0.8)
    ax.set_xticks(x); ax.set_xticklabels(labels, fontsize=9)
    ax.set_ylabel("12-month HbA1c difference (%)\nGLP-1 minus comparator")
    ax.set_title("GLP-1 vs comparator: 12-month HbA1c change (synthetic)")
    ax.spines[["top", "right"]].set_visible(False)
    _save(fig, path)


def viz_hosp(binary_out, path):
    fig, ax = plt.subplots(figsize=(6, 4.2))
    g = binary_out["hospitalization_12m"]
    ax.bar(["GLP-1 initiator", "Non-GLP-1 initiator"], [g["glp1"], g["comparator"]],
           color=[FOREST, STEEL], width=0.55)
    for i, v in enumerate([g["glp1"], g["comparator"]]):
        ax.text(i, v, f" {v:.1f}%", ha="center", va="bottom", fontsize=10, color=INK)
    ax.set_ylabel("12-month hospitalization rate (%)")
    ax.set_title("Hospitalization rate by exposure group (synthetic)")
    ax.spines[["top", "right"]].set_visible(False)
    _save(fig, path)


def viz_missingness(df, path):
    cols = {"followup_hba1c": "Follow-up HbA1c", "lost_to_followup": "Lost to follow-up",
            "baseline_hba1c": "Baseline HbA1c", "baseline_bmi": "Baseline BMI"}
    pct = []
    for c in cols:
        if c == "lost_to_followup":
            pct.append(100 * df[c].mean())
        else:
            pct.append(100 * df[c].isna().mean())
    fig, ax = plt.subplots(figsize=(6.5, 4))
    ax.barh(list(cols.values())[::-1], pct[::-1], color=ORANGE)
    for i, v in enumerate(pct[::-1]):
        ax.text(v, i, f" {v:.1f}%", va="center", fontsize=9, color=INK)
    ax.set_xlabel("Percent missing / lost"); ax.set_title("Missingness summary (synthetic)")
    ax.spines[["top", "right"]].set_visible(False)
    _save(fig, path)


def viz_dq(dq, path):
    checks = dq.get("checks", [])
    checks = [c for c in checks if c["issue_count"] > 0] or checks
    names = [c["check_name"] for c in checks]
    vals = [c["issue_count"] for c in checks]
    fig, ax = plt.subplots(figsize=(7.5, 4.2))
    ax.barh(names[::-1], vals[::-1], color=STEEL)
    for i, v in enumerate(vals[::-1]):
        ax.text(v, i, f" {v:,}", va="center", fontsize=9, color=INK)
    ax.set_xlabel("Issues detected"); ax.set_title("Data quality issue counts (synthetic)")
    ax.spines[["top", "right"]].set_visible(False)
    _save(fig, path)


# ---------------------------------------------------------------------------
# Outputs
# ---------------------------------------------------------------------------
def write_results_summary(path, metrics):
    h = metrics["headline"]
    o = metrics["outcomes"]
    lines = [
        "# Results Summary (synthetic data)",
        "",
        "> All results below come from a **synthetic** data simulation. They are",
        "> illustrative only, contain no PHI, and are **not** causal proof.",
        "",
        "## Cohort",
        f"- Synthetic source population: **{h['synthetic_patient_count']:,}** patients",
        f"- Final analytic cohort: **{h['final_analytic_cohort']:,}**",
        f"- GLP-1 initiators: **{h['glp1_group_count']:,}**  |  Non-GLP-1 initiators: **{h['comparator_group_count']:,}**",
        "",
        "## Primary outcome — 12-month HbA1c change (GLP-1 minus comparator)",
        f"- Unadjusted difference: **{o['unadjusted_hba1c_diff']:+.2f} %**",
        f"- Regression-adjusted: **{o['adjusted_hba1c_diff_ols']:+.2f} %** "
        f"(95% CI {o['adjusted_hba1c_diff_ols_ci'][0]:+.2f} to {o['adjusted_hba1c_diff_ols_ci'][1]:+.2f})",
        f"- IPW-adjusted: **{o['adjusted_hba1c_diff_ipw']:+.2f} %** "
        f"(95% CI {o['adjusted_hba1c_diff_ipw_ci'][0]:+.2f} to {o['adjusted_hba1c_diff_ipw_ci'][1]:+.2f})",
        "",
        "After adjustment for measured confounders the apparent GLP-1 advantage",
        "attenuates, illustrating confounding by indication in the unadjusted",
        "comparison.",
        "",
        "## Secondary outcomes (12 months)",
        f"- Achieved HbA1c < 7%: GLP-1 {o['achieved_under_7_glp1']:.1f}% vs comparator {o['achieved_under_7_comparator']:.1f}%",
        f"- Hospitalization: GLP-1 {h['hospitalization_rate_glp1']:.1f}% vs comparator {h['hospitalization_rate_comparator']:.1f}%",
        f"- ED visit: GLP-1 {o['ed_rate_glp1']:.1f}% vs comparator {o['ed_rate_comparator']:.1f}%",
        f"- Medication discontinuation: GLP-1 {o['discontinuation_glp1']:.1f}% vs comparator {o['discontinuation_comparator']:.1f}%",
        "",
        "## Balance & data quality",
        f"- Max |SMD| before weighting: **{metrics['balance']['max_smd_before']:.3f}**; after IPW: **{metrics['balance']['max_smd_after']:.3f}**",
        f"- Data-quality issues detected: **{h['data_quality_issues_detected']:,}**",
        "",
        "## Sensitivity analyses (adjusted 12-month HbA1c difference)",
    ]
    for s in metrics["sensitivity"]:
        lines.append(f"- {s['analysis']}: {s['adjusted_ols_diff']:+.2f} %")
    lines += ["", "*Methods: " + ", ".join(metrics["methods_used"]) + ".*", ""]
    with open(path, "w") as f:
        f.write("\n".join(lines) + "\n")
    log.info("  wrote %s", path)


def main(argv=None):
    p = argparse.ArgumentParser(description="Run the RWE analysis and export visuals + metrics.")
    p.add_argument("--curated-dir", default="data/curated")
    p.add_argument("--analytics-dir", default="data/analytics")
    p.add_argument("--input-dir", default="data/raw")
    p.add_argument("--visuals-dir", default="visuals")
    p.add_argument("--reports-dir", default="reports")
    args = p.parse_args(argv)

    os.makedirs(args.analytics_dir, exist_ok=True)
    os.makedirs(args.visuals_dir, exist_ok=True)
    os.makedirs(args.reports_dir, exist_ok=True)

    feat, attrition, dq = load_data(args.curated_dir, args.analytics_dir, args.input_dir)
    log.info("Loaded %s cohort patients", f"{len(feat):,}")

    # --- core analyses ---
    base = baseline_table(feat)
    ps = fit_propensity(feat)
    balance, w = balance_before_after(feat, ps)
    hba1c = adjusted_hba1c(feat, w)
    bin_out = binary_outcomes(feat)
    sens = sensitivity(feat, ps)

    # --- summary tables to analytics zone ---
    base.to_csv(os.path.join(args.analytics_dir, "baseline_characteristics.csv"), index=False)
    balance.to_csv(os.path.join(args.analytics_dir, "smd_balance.csv"), index=False)
    pd.DataFrame([{"outcome": k, **v} for k, v in bin_out.items()]).to_csv(
        os.path.join(args.analytics_dir, "outcome_summary.csv"), index=False)

    # --- visuals ---
    log.info("Exporting visuals -> %s", args.visuals_dir)
    viz_attrition(attrition, os.path.join(args.visuals_dir, "cohort_attrition_funnel.png"))
    viz_baseline_hba1c(feat, os.path.join(args.visuals_dir, "baseline_hba1c_distribution.png"))
    viz_ps(feat, ps, os.path.join(args.visuals_dir, "propensity_score_distribution.png"))
    viz_smd(balance, os.path.join(args.visuals_dir, "smd_balance_before_after.png"))
    viz_adjusted(hba1c, os.path.join(args.visuals_dir, "adjusted_hba1c_change.png"))
    viz_hosp(bin_out, os.path.join(args.visuals_dir, "hospitalization_rate_comparison.png"))
    viz_missingness(feat, os.path.join(args.visuals_dir, "missingness_summary.png"))
    viz_dq(dq, os.path.join(args.visuals_dir, "data_quality_issue_counts.png"))

    # --- chart-ready datasets for the React site ---
    t = feat["glp1_initiator"] == 1
    hb_bins = np.linspace(5.5, 13.5, 17)
    hb_centers = ((hb_bins[:-1] + hb_bins[1:]) / 2).round(2)
    hb_glp1, _ = np.histogram(feat.loc[t, "baseline_hba1c"].dropna(), bins=hb_bins, density=True)
    hb_comp, _ = np.histogram(feat.loc[~t, "baseline_hba1c"].dropna(), bins=hb_bins, density=True)
    ps_bins = np.linspace(0, 1, 21)
    ps_centers = ((ps_bins[:-1] + ps_bins[1:]) / 2).round(3)
    ps_glp1, _ = np.histogram(ps[t.values], bins=ps_bins, density=True)
    ps_comp, _ = np.histogram(ps[~t.values], bins=ps_bins, density=True)

    miss_vars = {"followup_hba1c": "Follow-up HbA1c", "baseline_hba1c": "Baseline HbA1c",
                 "baseline_bmi": "Baseline BMI"}
    missingness = [{"variable": lbl, "pct_missing": round(100 * feat[c].isna().mean(), 1)}
                   for c, lbl in miss_vars.items()]
    missingness.append({"variable": "Lost to follow-up", "pct_missing": round(100 * feat["lost_to_followup"].mean(), 1)})

    # --- assemble portfolio metrics ---
    metrics = {
        "headline": {
            "synthetic_patient_count": int(attrition.get("source_population", len(feat))),
            "final_analytic_cohort": int(len(feat)),
            "glp1_group_count": int(t.sum()),
            "comparator_group_count": int((~t).sum()),
            "primary_outcome": "12-month change in HbA1c (%)",
            "adjusted_hba1c_difference": hba1c["adjusted_ols_diff"],
            "hospitalization_rate_glp1": bin_out["hospitalization_12m"]["glp1"],
            "hospitalization_rate_comparator": bin_out["hospitalization_12m"]["comparator"],
            "data_quality_issues_detected": int(dq.get("total_issues_detected", 0)),
        },
        "outcomes": {
            "unadjusted_hba1c_diff": hba1c["unadjusted_diff"],
            "adjusted_hba1c_diff_ols": hba1c["adjusted_ols_diff"],
            "adjusted_hba1c_diff_ols_ci": hba1c["adjusted_ols_ci"],
            "adjusted_hba1c_diff_ipw": hba1c["adjusted_ipw_diff"],
            "adjusted_hba1c_diff_ipw_ci": hba1c["adjusted_ipw_ci"],
            "n_complete_case": hba1c["n_complete_case"],
            "achieved_under_7_glp1": bin_out["achieved_hba1c_under_7"]["glp1"],
            "achieved_under_7_comparator": bin_out["achieved_hba1c_under_7"]["comparator"],
            "ed_rate_glp1": bin_out["ed_visit_12m"]["glp1"],
            "ed_rate_comparator": bin_out["ed_visit_12m"]["comparator"],
            "discontinuation_glp1": bin_out["medication_discontinuation_12m"]["glp1"],
            "discontinuation_comparator": bin_out["medication_discontinuation_12m"]["comparator"],
        },
        "cohort_attrition": [
            {"step": k, "count": int(attrition.get(k, 0))} for k in
            ["source_population", "adults_18plus", "new_t2dm", "exclude_t1dm",
             "has_index_medication", "new_user", "final_analytic_cohort"]],
        "baseline_characteristics": base.to_dict(orient="records"),
        "smd_balance": balance.to_dict(orient="records"),
        "balance": {
            "max_smd_before": round(float(balance["before"].max()), 3),
            "max_smd_after": round(float(balance["after"].max()), 3),
        },
        "missingness": missingness,
        "data_quality": [c for c in dq.get("checks", [])],
        "baseline_hba1c_hist": {
            "centers": hb_centers.tolist(),
            "glp1": [round(float(v), 3) for v in hb_glp1],
            "comparator": [round(float(v), 3) for v in hb_comp]},
        "propensity_hist": {
            "centers": ps_centers.tolist(),
            "glp1": [round(float(v), 3) for v in ps_glp1],
            "comparator": [round(float(v), 3) for v in ps_comp]},
        "sensitivity": sens,
        "methods_used": [
            "SQL/Python cohort construction (new-user design)",
            "Standardized mean differences",
            "Multivariable linear regression adjustment",
            "Propensity score estimation (logistic regression)",
            "Inverse-probability-of-treatment weighting (IPW)",
            "Complete-case and subgroup sensitivity analyses",
        ],
        "synthetic_data_disclaimer": (
            "All data and results are synthetic, generated for a portfolio simulation. "
            "They contain no PHI, are not derived from any proprietary EHR data, "
            "and are not clinical evidence or causal proof."),
    }

    metrics_path = os.path.join(args.analytics_dir, "portfolio_metrics.json")
    with open(metrics_path, "w") as f:
        json.dump(metrics, f, indent=2)
    log.info("  wrote %s", metrics_path)

    write_results_summary(os.path.join(args.reports_dir, "results_summary.md"), metrics)

    log.info("Analysis complete. Unadjusted HbA1c diff %.3f -> adjusted (OLS) %.3f, (IPW) %.3f",
             hba1c["unadjusted_diff"], hba1c["adjusted_ols_diff"], hba1c["adjusted_ipw_diff"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
