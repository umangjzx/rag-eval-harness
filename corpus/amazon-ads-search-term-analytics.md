# Amazon Ads Search-Term Analytics

This project analyzes Amazon Ads search-term performance data and answers two related but
distinct questions:

1. **"Which search terms are converting vs. wasting money?"** — a trained ML classifier
   (Hero / Potential / Others) for raw, daily click-log exports.
2. **"Which search terms perform best?"** — a transparent, rule-based composite score for
   weekly-attributed/rollup exports, with no ML training involved.

These live side by side because they were built for two genuinely different shapes of data (see
[Which system do I use?](#which-system-do-i-use) below) — one is not a replacement for the other.

---

---

## New: `adsintel` (statistically honest decisions + API)

`python -m adsintel export.csv [--target-acos 0.3] [--backtest]`, or `python -m adsintel.api` (FastAPI, `/docs`).
Takes the same exports as System 2 (`searchterm, spend, revenue, clicks, units`; raw `camp_sku_st_*` names are mapped).

**What it fixes.** The usual "wasted spend" rule is *spend > 0 and zero orders*. With a few clicks that flags
good terms: a term converting at the break-even rate still shows zero orders in a handful of clicks. `adsintel`
works out each term's break-even conversion rate (`CPC / (AOV x target ACOS)`) and only says **NEGATE** once the chance
of seeing that many clicks with no orders at break-even is under `alpha` (default 5%). Before that it says **WATCH**
and tells you how many more clicks it needs. Converting terms get **REDUCE_BID** or **SCALE** only when the Wilson
confidence bound on their conversion rate is clearly below or above break-even; bid changes are capped (-50% / +30%) and use a
shrunk conversion rate so lucky terms do not dominate.

**Measured (synthetic data with known true conversion rates, 5 seeds, 400 terms, 28 days; decide on days 1-14,
judge on days 15-28):**

| Rule | Terms flagged | Truly unprofitable | Profitable terms wrongly flagged | Orders forgone later |
|---|---|---|---|---|
| Zero orders in the first half (old rule) | ~255 | 78% | ~56 | ~74 |
| `adsintel` NEGATE | ~8 | 100% | 0 | ~3 |

The old rule saves more spend (~34,000 vs ~6,600 in the later half) because it flags far more, but it throws away ~25x more orders and
cuts dozens of profitable terms. `adsintel` is deliberately conservative; with only 28 days most zero-order terms are
**WATCH** rather than proven waste. This is synthetic data (no real export is shipped), so treat the numbers as a
demonstration of the method, not of your account; run `--backtest` on your own export for the real answer.

**Brief agent.** `/analyze` returns a short brief. It is rule-written by default; set `LLM_PROVIDER` (`ollama`, `groq`,
`gemini`, `openrouter`) plus `LLM_API_KEY` to have a model reword it. The model only sees aggregate counts, and its text is
rejected unless it keeps every number. Endpoints: `GET /health`, `POST /analyze`, `POST /backtest`. 15 tests in `tests/test_adsintel.py`,
GitHub Actions CI, slim Dockerfile.

Limits: assumes conversion rates are stable over the window; orders above clicks (attribution-modelled data) are capped at clicks;
the legacy ML scripts below are unchanged.

## Table of contents

- [Which system do I use?](#which-system-do-i-use)
- [Quick start](#quick-start)
- [Repository layout](#repository-layout)
- [System 1: ML Classifier Pipeline](#system-1-ml-classifier-pipeline)
- [System 2: Composite Scoring System](#system-2-composite-scoring-system)
- [Data schemas](#data-schemas)
- [Testing](#testing)
- [Known data-quality caveats](#known-data-quality-caveats)
- [Maintenance notes](#maintenance-notes)

---

## Which system do I use?

| | System 1: ML Classifier | System 2: Composite Scorer |
|---|---|---|
| **Entry point** | `ST_Classification_NEW.py` (or `ST_Classification_Fast.py` for huge files) | `top_searchterms_scored.py` (or `top_searchterms_by_revenue.py` for a simpler view) |
| **Data shape it needs** | Raw, per-day rows; genuine zero-conversion rows must exist (real "wasted spend") | Any grain (daily or weekly), attributed/rolled-up data is fine |
| **What it produces** | Hero / Potential / Others labels via a trained LightGBM/RandomForest classifier, plus a performance-score regressor | A transparent 0–1 composite score (revenue + profitability + conversion + engagement + durability), no training |
| **Use it when** | You have raw daily Search Term Report data with real zero-sale rows to learn from | Your export is weekly/attributed, pre-aggregated, or you don't want to retrain a model on every run |
| **Example files it was verified against** | `PALM.csv`, `palm6months.csv`, `THM1M.csv`, `THM6months.csv` | `THM2months.csv`, `thm2YRSconsolidated.csv` — but also works on the raw family above via column aliasing |

**Why not just always use the ML classifier?** It was tried directly on `THM2months.csv` and
`thm2YRSconsolidated.csv` first. Those exports turned out to have **zero rows with `spend > 0 &
revenue == 0`** and a **fractional (non-integer) units/clicks/impressions** pattern — i.e. no
genuine "wasted spend" case exists in the data, and volume figures look attribution-modeled, not
raw click/purchase counts. Training a classifier to find "rare wasted-spend outliers" on data
that structurally has none produces meaningless results. The composite scorer was built
specifically for that data shape instead — plain, auditable arithmetic rather than a model
trying to learn a pattern that isn't there.

The composite scorer was later generalized (via column aliasing, see
[Data schemas](#data-schemas)) to also run on the raw click-log family, and cross-validated
against the ML classifier's independent judgment — see
[Cross-validation results](#cross-validation-ml-classifier-vs-composite-scorer) below.

---

## Quick start

All four entry-point scripts require the CSV path as an explicit command-line argument — none of
them have a hardcoded default file or fall back to an interactive prompt. Pass a bare filename if
you're already in the project folder, or a full path (e.g. `"D:\umang\umang\PALM.csv"`) otherwise.

```bash
# One-time setup
pip install -r requirements.txt   # sentence-transformers pulls in torch; only needed for
                                   # --text-feature-mode embeddings (System 1)

# System 2 (composite scorer) — works on any of this project's CSVs, in-memory or streamed
python top_searchterms_scored.py THM2months.csv
python top_searchterms_scored.py THM6months.csv          # auto-streams (file > 300MB)
python top_searchterms_scored.py PALM.csv --goal growth   # different business-goal weighting

# System 1 (ML classifier) — needs raw daily data with real zero-conversion rows
python ST_Classification_NEW.py PALM.csv
python ST_Classification_Fast.py THM1M.csv                # staged variant for huge files

# Run the test suite
python -m pytest tests/ -v
```

---

## Repository layout

```
ST_Classification_NEW.py       System 1: full ML classifier pipeline (see below)
ST_Classification_Fast.py      System 1, staged/streaming variant for very large files
ST_Classification_Colab.ipynb, ST_Classification_Palm6months.ipynb
                                Notebook variants of System 1 for Colab

top_searchterms_scored.py      System 2: composite scorer (the main entry point)
top_searchterms_by_revenue.py  System 2: simpler single-metric (revenue) ranking
searchterm_common.py           Shared helpers used by both System 2 scripts

tests/                         pytest suite (test_pure_functions.py, test_searchterm_common.py)
requirements.txt                Pinned dependencies
CHANGES.md                     Detailed, dated changelog of every fix/feature with before/after
                                numbers and reasoning — read this for the history of *why*
                                things are built the way they are

*.csv                          Raw datasets (see Data schemas) and generated outputs
models_<name>/                 Persisted System 1 artifacts per dataset (see below)
runs/                          Per-run output+model snapshots from System 1 (see below)
venv/                          Python virtual environment
```

---

## System 1: ML Classifier Pipeline

**File:** `ST_Classification_NEW.py`, class `EnhancedSearchtermClassifierV2`.

### What it does, end to end

`run_complete_analysis()` is the orchestrator; it calls, in order:

1. **`fetch_data_from_db(csv_file)`** — loads the CSV, restricting to `_WANTED_COLUMNS` (only the
   columns any downstream step actually uses — skips unused impressions/clicks/campaign-level/
   SKU-level columns present in the raw export).
2. **`preprocess_data(df)`** — normalizes column-name aliases (`camp_sku_st_*` ↔
   `total_camp_sku_st_*`), cleans text fields, strips `asin="..."` auto-targeting artifacts
   (`_clean_keyword_text`), and computes `acos`/`roas` with a **three-way split** instead of a
   naive zero-fill:
   - `has_sales` (sales > 0): genuine ACOS = cost/sales
   - `wasted_spend` (cost > 0, sales == 0): ACOS = a data-driven penalty constant, *worse* than
     any real ACOS (not 0 — 0 would misleadingly read as "perfect efficiency")
   - `no_activity` (cost == 0, sales == 0): ACOS = 0, meaning "nothing happened," not "perfect"
3. **`add_sku_history_features(df)`** — for each `advertisedsku`, computes cumulative
   purchases/sales/cost/ROI from **strictly earlier** `ad_date`s only (cumsum-through-today minus
   today's own contribution) — a genuine leading indicator with no same-day/future leakage. This
   was the single largest verified accuracy improvement in the project (see CHANGES.md).
4. **`calculate_segment_match_scores(df)`** / **`create_enhanced_text_features(df)`** — segment
   token-overlap/fuzzy-match scores (if `segment1..5` columns exist) and TF-IDF+SVD (or,
   optionally, sentence-embedding+SVD — see below) text features. Both use a
   dedupe-then-map approach (score each *unique* combination once, map back onto every row)
   rather than per-row computation, for performance on large files.
5. **`create_seasonal_features(df)`** — month/quarter/data-driven festival-window flags.
6. **`calculate_keyword_similarity(df)`** — fuzzy match between `keyword` and `searchterm`
   (also dedupe-then-map).
7. **`encode_categorical_features(df)`** — label-encodes searchterm/SKU/ASIN/keyword/matchtype.
8. **`tune_purchase_scale_and_train(df)`** — trains the performance regressor (LightGBM if
   available, else GradientBoostingRegressor via RandomizedSearchCV), tuning how much weight
   purchases vs. sales get in the regression target.
9. **`calculate_performance_score(df)`** — normalizes the regressor's raw predictions into a
   0–1 score using a **persisted reference mean/std** captured at training time (not
   recomputed per batch — otherwise the same underlying prediction would map to a different
   score every run, breaking run-over-run comparability).
10. **`classify_searchterms(df)`** — assigns `Hero` / `Potential` / `Others` via
    **`build_ground_truth_labels()`**, defined from raw business metrics only
    (`purchases >= 3 & roi > 0.5` for Hero, etc.) — deliberately **independent of
    `performance_score`**, so the later threshold calibration isn't circular.
11. **`train_classifier(df)`** — trains the Hero/Potential/Others classifier (LightGBM if
    available, else RandomForest) via `RandomizedSearchCV` scored on `f1_macro` (not accuracy,
    which is dominated by the ~89% "Others" majority class). Uses a **time-based train/test
    split** (earliest ~80% of dates train, most recent ~20% test) so same-searchterm rows from
    different dates never leak across the split.
12. **`calibrate_classifier_hero_threshold(X_test, y_test, clf)`** — finds the Hero-probability
    threshold that maximizes F1 on the **genuinely held-out** test split (previously used an
    internal cross-validation that silently reshuffled train+test together, reintroducing the
    same leakage the time-based split exists to prevent — fixed; see CHANGES.md).
13. **`save_results`**, **`generate_wasted_spend_negatives`**,
    **`generate_positive_performance_candidates`** — the three output reports (below).
14. **`persist_artifacts()`** — pickles the trained regressor/classifier/encoders/vectorizer.

### Business logic: Hero / Potential / Others

Defined once, in `build_ground_truth_labels()`:

```python
hero_mask = (purchases >= 3) & (roi > 0.5)
potential_mask = (~hero_mask) & ((purchases >= 1) | (has_spend & (roi > -0.3)))
# everything else -> Others
```

### The three output reports

| Report | Method | What it shows |
|---|---|---|
| `<prefix>_results.csv` | `save_results()` | Every row with its `performance_score`, `searchterm_type`, and raw metrics |
| `<prefix>_wasted_spend_negative_keyword_candidates.csv` | `generate_wasted_spend_negatives()` | Searchterms with real cost, zero sales, dataset-wide — negative-keyword candidates, ranked by cost |
| `<prefix>_positive_performance_candidates.csv` | `generate_positive_performance_candidates()` | Hero/Potential searchterms with real sales, ranked by revenue, flagged `promote_to_exact_candidate` when not already 100% EXACT match — the mirror image of the wasted-spend report |

### Per-run output/model folders

Every `run_complete_analysis()` call creates `runs/<output_prefix>_<timestamp>/` containing that
run's `_results.csv`/`_summary.csv`/both candidate reports, **plus a `models/` snapshot** — a
full copy of that run's trained artifacts. The stable `models_<name>/` path (e.g. `models_PALM/`)
is still updated in place as the "latest" artifacts, so anything relying on that fixed path keeps
working; the per-run folder just adds a self-contained history you can look back at.

### Configuration (constructor / CLI)

| Constructor param | CLI flag | Default | Meaning |
|---|---|---|---|
| `csv_file` | positional | **required — no default, no prompt** | Input CSV path |
| `persist_dir` | `--persist-dir` | `models_<csv_basename>` | Where trained artifacts are saved/loaded |
| `output_prefix` | `--output-prefix` | `enhanced_v2_<csv_basename>` | Prefix for output CSVs |
| `runs_dir` | `--runs-dir` | `runs` | Parent folder for per-run snapshots |
| `text_feature_mode` | `--text-feature-mode` | `tfidf` | `tfidf` (fast default) or `embeddings` (sentence-transformer semantic embeddings, opt-in — heavier, requires the `sentence-transformers` package) |
| `embedding_model_name` | `--embedding-model` | `all-MiniLM-L6-v2` | Only used when `text_feature_mode=embeddings` |
| `use_sales_as_feature` | — | `False` | Whether the regressor can see raw sales/purchases (avoids trivially reconstructing its own target) |
| `random_state` | — | `42` | Reproducibility seed |

`train_classifier(df, use_lgb=True)` and `tune_purchase_scale_and_train(df, use_lgb=True)` both
default to LightGBM when installed (checked via the module-level `LGB_AVAILABLE` flag), falling
back to RandomForest/GradientBoostingRegressor otherwise.

### `ST_Classification_Fast.py` — staged variant for huge files

Class `FastSearchtermClassifier`. Same business logic (ACOS/ROI three-way split, Hero/Potential/
Others rule, TF-IDF+SVD, LightGBM-or-fallback models) but restructured into three explicit
passes (`fit()` → `score_and_stage()` → `label_and_summarize()` → `write_final_results()`) that
stage intermediate results to a parquet file instead of holding everything in memory at once —
used for `THM1M.csv` (2.1GB). CLI flags: `--sample-size` (rows sampled for training, default
500,000), `--chunksize` (rows per streaming pass, default 200,000), plus `--persist-dir`/
`--output-prefix` matching System 1's convention.

---

## System 2: Composite Scoring System

**Files:** `top_searchterms_scored.py` (main), `top_searchterms_by_revenue.py` (simpler view),
`searchterm_common.py` (shared helpers).

### Why a separate, non-ML system

Built after directly inspecting `THM2months.csv`/`thm2YRSconsolidated.csv` and finding: 0% of
rows have `spend > 0 & revenue == 0` (no wasted-spend signal to detect), ~98–99% of rows already
show ROI > 0.5, and units/clicks/impressions are fractional (non-integer) — all consistent with
an attribution-modeled export, not raw click-stream data. A composite of transparent, auditable
metrics answers "which search terms perform best" directly, without an ML classifier pretending
to find a pattern (rare wasted spend / rare winners) that this data doesn't structurally contain.

### `searchterm_common.py` — shared building blocks

| Function | Purpose |
|---|---|
| `clean_text(series)` | Lowercase/strip + strip `asin="..."` artifacts (independent implementation from System 1's `_clean_keyword_text`, same idea) |
| `is_junk_searchterm(series)` | Flags non-actionable searchterm values: single characters (`q`), pure-symbol/wildcard values (`*`), and the `unknown` placeholder — found directly in a quality check where `q` ranked in the top 8.5% of `thm2YRSconsolidated.csv` despite not being a real keyword |
| `resolve_column_aliases(df)` | Renames `camp_sku_st_sales30d/cost/purchases30d/clicks/impressions` (or the `total_camp_sku_st_*` variant) to canonical `revenue/spend/units/clicks/impressions` — the ONLY fallback tier used; coarser `total_campaign_*`/`sku_*` columns are deliberately never used since they describe the wrong grain (whole-campaign/whole-SKU, not "this searchterm") |
| `load_and_clean(csv_file)` | Full in-memory loader: alias resolution → required-column validation (clear error listing exactly what's missing, not a raw KeyError) → date parsing → text cleaning → numeric coercion |
| `stream_aggregate_by_searchterm(csv_file, chunksize=1_000_000)` | Memory-bounded loader for files too large to fit in RAM (built for `THM6months.csv`, 9.6GB/16.2M rows against ~3GB available RAM): reads in chunks, accumulates a `(searchterm, week_start)` numeric table via repeated concat+groupby (bounded by unique combinations seen, not row count) and a dict-of-sets for text context columns. Returns the same `(grp, weekly)` shape the in-memory path produces, so every downstream function works identically either way. |
| `add_trend_and_consistency(df, ranked, value_col)` / `add_trend_and_consistency_from_weekly(weekly, ranked, value_col)` | Computes `trend_label` (growing/flat/declining/insufficient_history, via linear fit slope, needs ≥3 active weeks) and `consistency_label` (one_off/spiky/consistent, via concentration in the single best week) |
| `joined_unique(s)` | `', '.join(sorted(unique values))` — used for campaign/ad-group/keyword/matchtype context columns |

### `top_searchterms_scored.py` — the composite score, step by step

1. **Load** — `load_and_clean()` (in-memory) or `stream_aggregate_by_searchterm()` (auto-selected
   when the file is > 300MB, or forced via `--stream`/`--no-stream`).
2. **`aggregate_by_searchterm(df)`** — sums revenue/spend/units/clicks/impressions per
   searchterm; collects campaign/ad-group/matchtype/keyword/SKU context as joined-unique strings;
   also carries `campaignid`/`adgroupid`/`keywordid` (action-layer context, never used in
   scoring — needed to push a bid change or harvest action back through the Ads API without a
   separate name-to-ID lookup).
3. **`add_ratio_metrics(grp)`** — `roi`, `roas`, `acos`, and (when clicks/impressions exist)
   `engagement_ratio`/`conversion_ratio` — deliberately **not** named `ctr`/`cvr`: this export's
   impressions/clicks/units don't obey `impressions ≥ clicks ≥ conversions` (checked directly:
   9% of rows have `clicks > impressions`; median conversion ratio is 1.15, i.e. "converts" above
   100% of clicks) — these are attribution-modeled ratios, not literal bounded rates.
4. **`add_shrinkage(grp)`** — empirical-Bayes shrinkage pulls each ratio metric toward the
   global, volume-weighted average by an amount proportional to how little volume backs it (a
   searchterm with one lucky low-spend conversion gets pulled hard toward the average; one with
   real volume keeps its own number). The "prior strength" is the **90th percentile** of that
   ratio's own volume (spend/clicks/impressions) across all searchterms — not the median, which
   this dataset's extreme long tail (70% of searchterms have < 1 total click) would make far too
   weak to matter.
5. **`add_eligibility(grp, min_clicks=5, min_spend=10.0)`** — a hard floor before scoring at all:
   below the minimum volume, or flagged by `is_junk_searchterm`, a searchterm is kept in the
   output (never silently dropped) but excluded from ranking — `composite_score` is `NaN` and
   `eligible_for_ranking` is `False`.
6. **`add_trend_and_consistency_from_weekly(...)`** — see above.
7. **`add_harvest_flag(grp)`** — `True` when eligible, converting at/above the eligible-only
   median `shrunk_roas`, and discovered via a non-EXACT match type (Amazon's own broad/auto
   targeting found a real winner not yet locked into its own EXACT-match keyword).
8. **`add_composite_score(grp, profile, target_roas)`** — the final weighted score:
   - **Revenue**: log-scale min-max (not percentile rank — this dataset's revenue is extremely
     skewed, and percentile rank alone would compress the #1 all-time earner and the #50th into
     nearly the same score just because both sit near the top of the distribution)
   - **Profitability**: anchored to an **absolute** `target_roas` (default 4.0x = 25% ACOS, or
     pass `--target-roas`/`--target-acos`), not the dataset's own average — this dataset's
     average ROAS (13.6x) is itself inflated by the attribution-noise long tail, so a genuinely
     excellent real-world performer (e.g. 8.5x ROAS / ~12% ACOS) would otherwise be scored as
     "below average" for no real business reason
   - **Conversion / engagement / durability**: percentile rank among eligible searchterms only

### Weight profiles (`--goal`)

| Profile | Revenue | Profitability | Conversion | Engagement | Durability | Use for |
|---|---|---|---|---|---|---|
| `default` | 0.35 | 0.30 | 0.20 | 0.10 | 0.05 | General-purpose |
| `growth` | 0.45 | 0.15 | 0.15 | 0.15 | 0.10 | Scaling/market share, tolerate higher spend |
| `profitability` | 0.15 | 0.45 | 0.25 | 0.05 | 0.10 | Margin protection |
| `awareness` | 0.10 | 0.05 | 0.10 | 0.55 | 0.20 | New-product visibility, tolerate low/no ROAS |
| `harvest` | 0.20 | 0.20 | 0.40 | 0.10 | 0.10 | Finding auto/broad discoveries to promote |

### Configuration (CLI)

| Flag | Default | Meaning |
|---|---|---|
| `csv_file` (positional) | **required — no default** | Input CSV path |
| `--goal` | `default` | Weight profile (table above) |
| `--output` | `<basename>_scored_<goal>.csv` | Output path |
| `--min-clicks` | `5` | Eligibility floor (falls back to `--min-spend` if no clicks column) |
| `--min-spend` | `10.0` | Eligibility floor fallback (₹) |
| `--target-roas` | `4.0` | Absolute profitability benchmark (overrides `--target-acos`) |
| `--target-acos` | — | Alternative to `--target-roas`, e.g. `0.25` = 25% |
| `--top-n-preview` | `20` | Console preview row count |
| `--stream` / `--no-stream` | auto (>300MB) | Force chunked or in-memory loading |

### `top_searchterms_by_revenue.py` — the simpler view

Same loading/cleaning/trend-consistency machinery, but ranks purely by `total_revenue` (with
`roi`/`roas`/`acos` as extra columns) — no shrinkage, eligibility floor, or composite weighting.
Junk searchterms (`is_junk_searchterm`) are kept but always sorted after real searchterms
regardless of revenue. CLI: `csv_file`, `--output`, `--top-n-preview`.

### Cross-validation: ML classifier vs. composite scorer

Independently checked by comparing the composite scorer's top-50 picks against System 1's
Hero/Potential/Others labels (using each searchterm's *best* tier across all its SKU pairings,
since the ML classifier labels per searchterm×SKU, not per searchterm alone):

| Dataset | Composite top 50 | ML classifier's independent verdict |
|---|---|---|
| PALM.csv | 26 Hero + 24 Potential | **0** labeled "Others" (wasted spend) |
| palm6months.csv | 39 Hero + 11 Potential | **0** labeled "Others" |
| THM1M.csv | 8 Hero + 42 Potential | **0** labeled "Others" |

Zero searchterms the ML classifier calls wasted spend ever appear in the composite scorer's top
50, across all three datasets — strong agreement between two independently-built systems.

---

## Data schemas

### Family A — raw click-log data (`PALM.csv`, `palm6months.csv`, `THM1M.csv`, `THM6months.csv`)

Grain: one row per (campaign, SKU, searchterm[, date]). Key columns:
`ad_date, campaignid, campaignname, adgroupname, adgroupid, keywordid, matchtype, keyword,
searchterm, advertisedsku, advertisedasin, camp_sku_st_cost, camp_sku_st_impressions,
camp_sku_st_clicks, camp_sku_st_costperclick, camp_sku_st_purchases30d, camp_sku_st_sales30d`
(or the `total_camp_sku_st_*` variant). Also carries coarser `total_campaign_*`/`sku_*` rollups
that are **deliberately never used** (wrong grain — see `resolve_column_aliases`).

### Family B — weekly-attributed data (`THM2months.csv`, `thm2YRSconsolidated.csv`)

Grain: one row per (searchterm, SKU[, keyword, matchtype, campaign, ad group], week).
Columns: `week_start, searchterm, advertisedsku, advertisedasin, keywordid, campaignid,
adgroupid, keyword, matchtype, campaignname, adgroupname, impressions, clicks, units, revenue,
spend`. `THM2months.csv`'s first cut lacked `impressions/clicks/campaignid/adgroupid/keywordid`
entirely — System 2 degrades gracefully when these are absent (redistributing composite-score
weight proportionally across whatever components are available).

System 2 works on **either family** — Family A via `resolve_column_aliases()`, Family B natively.
System 1 (the ML classifier) is built for Family A only.

---

## Testing

```bash
python -m pytest tests/ -v
```

- **`tests/test_pure_functions.py`** — System 1's deterministic logic: `_clean_keyword_text`,
  `extract_searchterm_tokens`, `build_ground_truth_labels` (including the Hero-takes-precedence-
  over-Potential ordering), the prior-SKU cumulative math in `add_sku_history_features`
  (same-day/future exclusion, cold-start flagging), and the wasted-spend/positive-performance
  report filters.
- **`tests/test_searchterm_common.py`** — System 2's shared helpers: `clean_text`,
  `is_junk_searchterm`, `resolve_column_aliases`.

All tests run in well under a second — no CSV loading or model training required, since they
target the pure/deterministic pieces directly.

---

## Known data-quality caveats

- **Family B's units/clicks/impressions are attribution-modeled, not raw counts.** Checked
  directly: 9% of rows have `clicks > impressions`, median conversion ratio is 1.15. Metrics
  derived from them (`engagement_ratio`, `conversion_ratio`) are valid *relative* signals for
  ranking, not literal bounded rates — don't present them to a stakeholder as a percentage CTR/CVR.
- **Junk searchterm values exist in the data** (`*`, single letters like `q`) — likely
  auto-targeting rollup artifacts from the export, not real customer queries. Filtered out of
  ranking by `is_junk_searchterm()`, but still present in the raw source files.
- **Unrequested-column ambiguity in Family A**: `total_cost`/`total_impressions`/etc. (no
  `camp_sku_st_` prefix) appear in the raw files alongside the correct-grain `camp_sku_st_*`
  columns — their exact meaning was never confirmed, so they're deliberately never used as a
  fallback (see `resolve_column_aliases`'s docstring).
- **This machine's available RAM (~3.3GB of 15.8GB total) is smaller than `THM6months.csv`
  (9.6GB)** — hence the streaming path in `stream_aggregate_by_searchterm`. If you move to a
  machine with more RAM, `--no-stream` still works but isn't necessary.

---

## Maintenance notes

- **Adding a new raw column alias** (Family A variant or a new source system entirely): extend
  `COLUMN_ALIASES` in `searchterm_common.py`. Keep the "only map from the confirmed-correct
  grain" discipline — don't add a fallback to a coarser rollup column just to make a file load;
  fail clearly instead (the `REQUIRED_COLUMNS` check already does this).
- **Adding a new composite-score weight profile**: add an entry to `WEIGHT_PROFILES` in
  `top_searchterms_scored.py` — components are automatically redistributed if some (e.g.
  conversion/engagement) aren't available for a given file.
- **Retraining cadence for System 1**: every `run_complete_analysis()` call fully retrains from
  scratch — there's currently no "load persisted model, score new data only" mode. If you want
  stable week-over-week comparisons without a full retrain each time, that would be the next
  logical addition (see CHANGES.md's discussion of `performance_score` stability for the related
  fix already made — persisted reference mean/std instead of per-batch normalization).
- **`CHANGES.md`** is the authoritative history of every fix and feature in this project, each
  entry with the exact problem, mechanism, fix, and verified before/after numbers — read it
  before assuming *why* something is built a particular way.
