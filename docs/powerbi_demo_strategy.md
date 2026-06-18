# Executive Dashboard and Demo Strategy

This document explains how Power BI fits into the synthetic RWE GLP-1 cohort
study, what the executive dashboard contains, and why the public portfolio site
is intentionally decoupled from live cloud compute. The full report design and
example DAX live in [`../powerbi/README.md`](../powerbi/README.md).

> **Synthetic data only.** Every figure here is generated programmatically for a
> portfolio simulation. There is no PHI, no real patients, and no Truveta or
> other proprietary data. Results are illustrative, not clinical evidence.

---

## 1. Why Power BI is used

The project has three presentation tiers, each chosen for a different audience:

- **Static figures + the React portfolio site** — public, always-on, zero-cost
  to serve, safe for anonymous traffic.
- **Power BI** — an **interactive executive layer** for guided walkthroughs with
  a sponsor or hiring manager: drill into the cohort funnel, slice baseline
  characteristics, toggle outcomes, and inspect propensity-score balance live.
- **Azure (Data Lake + Synapse Serverless SQL)** — the scale-out backend,
  activated only when a live-lake demo is explicitly requested.

Power BI bridges the gap between flat screenshots (no interactivity) and live
cloud (cost and governance overhead). It runs on **small, pre-aggregated import
extracts** produced by the Python analysis layer, so it is fast, self-contained,
and incurs no query cost during a walkthrough. All statistics are computed
upstream in SQL/Python; Power BI only visualizes the curated summary tables.

## 2. Planned dashboard pages

Seven pages, ordered as an executive narrative:

1. **Executive summary** — headline KPIs: final cohort (15,710), arm sizes,
   adjusted 12-month HbA1c difference (−0.21%, 95% CI −0.24 to −0.17),
   hospitalization rates (8.4% vs 9.7%), and post-weighting balance quality.
2. **Cohort attrition** — funnel from the 50,000-patient source population
   through eligibility and new-user criteria to the analytic cohort.
3. **Baseline characteristics** — the "Table 1" comparing arms, with SMD
   highlighting (e.g., obesity 73.4% vs 53.1%) that motivates adjustment.
4. **Outcomes** — 12-month hospitalization, ED visits, medication
   discontinuation, and % achieving HbA1c < 7, plus a sensitivity forest plot.
5. **Propensity score balance** — Love plot (max |SMD| ≈ 0.43 before, ≈ 0.01
   after) and a propensity-score overlap histogram for common support.
6. **Data quality** — validation checks, issue counts, and missingness
   (follow-up HbA1c, lost to follow-up).
7. **Methods appendix** — new-user/target-trial design, regression, propensity
   scoring, IPW, sensitivity analyses, and the synthetic-data disclaimer.

## 3. Why static screenshots are used publicly

The public React site embeds **static exports** — the PNG figures the Python
layer writes to `visuals/`, and where useful, cropped Power BI page snapshots.
The public site never holds a live Power BI or Azure connection. Static exports
are reproducible (regenerated from the same `data/analytics/` tables that drive
Power BI), versioned in the repo, cheap to serve, and immune to cloud state —
they cannot break when a demo environment is torn down or a credential rotates.

## 4. How the live demo works

A live interactive demo is **provisioned just-in-time and torn down after**:

1. **Activate cloud only if a live-lake demo is requested** — bring up Azure
   Data Lake + Synapse Serverless (pay-per-query, no idle cluster cost).
2. **Refresh the curated extracts** from the Synapse SQL views into the report.
3. **Walk the seven pages live** — all interaction is served from the in-memory
   import, so it is instant and incurs no per-click cloud cost.
4. **Tear down** the Azure resources, returning cost to zero. The report keeps
   the last refreshed snapshot for offline replay.

For most walkthroughs no cloud is needed: the committed extracts already drive
every page. There is no always-on connection and no standing scheduled refresh
pointed at live compute — refresh is an explicit, demo-scoped action.

## 5. What hiring managers should take from this

- **Cost control** — cloud runs only during a demo, then is torn down; the
  report itself runs on kilobyte-scale import extracts with zero query cost.
- **Governance** — nothing public is wired to a data backend; only reviewed,
  synthetic, aggregate output is ever published.
- **Maintainability** — static exports stay up regardless of cloud state, so the
  portfolio never depends on a live environment to be presentable.
- **Decoupling** — the public site is intentionally separated from live cloud
  compute. The right tool serves each tier: static figures for the public, an
  interactive Power BI layer for executive walkthroughs, and Azure activated
  only on demand. This mirrors how a real analytics team balances
  interactivity, cost, and risk.

---

*Synthetic data only — not for clinical use. No PHI. No proprietary or Truveta
data.*
