# Visuals

PNG charts exported by [`src/export_visuals.py`](../src/export_visuals.py) from
the **synthetic** analysis outputs. They are used in the reports, the Power BI
walkthrough, and (re-rendered as live charts) on the portfolio site.

All figures are produced from synthetic data and are illustrative only.

| File | Description |
| --- | --- |
| `cohort_attrition_funnel.png` | Cohort attrition from source population to analytic cohort |
| `baseline_hba1c_distribution.png` | Baseline HbA1c distribution by exposure group |
| `propensity_score_distribution.png` | Propensity score overlap between groups |
| `smd_balance_before_after.png` | Standardized mean differences before/after weighting |
| `adjusted_hba1c_change.png` | Unadjusted vs. adjusted 12-month HbA1c change |
| `hospitalization_rate_comparison.png` | 12-month hospitalization rate by group |
| `missingness_summary.png` | Missingness by key variable |
| `data_quality_issue_counts.png` | Counts of detected data-quality issues by type |

Regenerate with:

```bash
python src/export_visuals.py --curated-dir data/curated --analytics-dir data/analytics --visuals-dir visuals
```
