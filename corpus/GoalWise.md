# goalwise

Multistage stochastic optimisation for priority-based, multi-goal household investing in India
(M.Sc. Decision & Computing Sciences research project).

> **Disclaimer.** This is a planning and research tool, not personalised financial advice.

Status: **Stages 1-5 complete:** data, scenarios, optimisation model, baselines and rolling out-of-sample backtest,
and the FastAPI + Next.js web app. **Stage 6 (paper support) is not built yet.**

## Quick start

```powershell
pip install -r requirements.txt
python scripts/stage1_report.py          # downloads once, caches to data/, writes results/stage1/
python scripts/stage1_report.py --offline  # never touches the network
python -m pytest -q
```

Nothing outside `src/data` loaders calls the network. Raw downloads go to `data/raw/`, cleaned tables
to `data/processed/` (Parquet). `build_dataset(cfg, allow_download=False)` reads the cache only.

## Data

| Asset | Fund (MFapi.in scheme code) | Fund history | Proxy used before the fund exists |
|---|---|---|---|
| Equity | HDFC Nifty 50 Index Fund, Regular, Growth (`101525`) | Apr 2006 | BSE Sensex price index + 1.3%/yr assumed dividends (Yahoo, via `yfinance`) |
| Debt | ICICI Prudential Short Term Fund, Regular, Growth (`101758`) | Apr 2006 | Overnight call-money rate (FRED `IRSTCI01INM156N`), carry-only, calibrated on the overlap |
| Gold | Quantum Gold ETF (`107693`) | Feb 2008 | COMEX gold (`GC=F`) x USD/INR (FRED `DEXINUS`) |

Scheme codes, plan type (`regular`/`direct`) and proxies are set in `config.yaml`. Direct-plan NAVs only
start in Jan 2013, which is why Regular plans are the default.

Conventions: monthly returns from month-end levels; annual = Indian financial year (Apr-Mar) labelled
by its **start** year (`2008` = 1 Apr 2008 to 31 Mar 2009); inflation is March-to-March so it lines up
with the return year. Incomplete years are dropped.

Known data issues handled in code: MFapi does not adjust NAV history for unit splits (Quantum Gold ETF
had a 50:1 split on 2021-12-20) - `adjust_unit_splits` detects and fixes them and the pipeline warns.

### Files you need to provide

| What | Where | Why |
|---|---|---|
| MoSPI CPI (general, education, health, housing) | `data/raw/cpi/cpi_*.xlsx` (eSankhyiki table downloads; or `mospi_cpi.csv`, template `mospi_cpi_TEMPLATE.csv`) | Goal-specific inflation. Supplied: base-2024 *Current* (Jan 2025-Oct 2026) and base-2012 *Group* level (Jan 2013-Dec 2025), chained over 2025. Without them only the general index (OECD/FRED, to Mar 2025) is available. |
| CPI-IW sub-indices (optional, **not supplied**) | `data/raw/cpi/cpi_iw.csv` | Would extend sub-indices back before the MoSPI series starts (2013). The Labour Bureau (labourbureau.gov.in) publishes CPI-IW by group; whether its tables break out education and medical care as sub-groups, and over which years and bases (2001=100, then 2016=100, which must be linked), was not verified here, and the downloads are interactive, so this stays manual. Before 2013 the sub-indices fall back to general CPI plus a spread. |
| India 10-year G-sec yield, monthly (optional, **not supplied**) | `data/raw/proxies/india_10y_yield.csv` (`date,value`, in %) | Would let the debt proxy use a duration model instead of carry-only before 2006. No free source covers 1997-2005 monthly: FRED `INDIRLTLT01STM` (OECD) starts Dec 2011 and FRED `INTGSBINM193N` (IMF) starts Jan 2005, both after or just before the Apr 2006 fund. Dropping a file that starts later than the proxy sample would *shorten* the history, so do not use those two. |
| SRS abridged life tables | `data/raw/lifetable/life_table_srs_2020_24.csv` | **ORGI SRS Based Abridged Life Tables 2020-24, India (published May 2026), total / male / female**, extracted from `SRS-Abridged_Life_Tables_2020-2024.pdf` (kept beside it) by `scripts/extract_srs_lifetable.py`, which also reproduces the 2016-20 CSV exactly from its PDF. Checked against the published life expectancies: e0 70.6 / 68.7 / 72.8 (test tolerance 0.4, the loader counts whole years lived so it sits about half a year lower). The app uses this table; the **2016-20** table (`life_table_srs_2016_20.csv`) is kept because the Stage 4 results below were produced with it. 85+ is extended with a fitted Gompertz hazard. The synthetic `life_table_srs_placeholder.csv` is kept only for tests. |

MoSPI: `read_esankhyiki` parses the portal's base-2024 (`division`) and base-2010/2012 (`group`/`subgroup`) table layouts. Known source quirks: the housing index has no values for Dec 2018-Sep 2019 (filled log-linearly, noted in the pipeline warnings) and jumps 6% in Jun 2013, which inflates FY2013 housing inflation. The portal's base-2024 *Back* series holds the general index only. `src/data/cpi.py` also has a CSV loader (`read_cpi_csv`) and an API helper (`fetch_mospi_api` +
`parse_mospi_records`). The API helper is **unverified** - the API documentation could not be read
programmatically, so the CSV route is the supported one.

## Stage 2: scenarios

```powershell
python scripts/stage2_report.py     # offline; writes results/stage2/ (tables, figures, console_output.txt)
```

* `src/scenarios/joint.py` - monthly `[equity, debt, gold, infl_*]` table on the common months; optional
  `train_end` so backtests fit only on past data; `augment_debt_proxy` restores the volatility the carry-only
  debt proxy lacks.
* Sub-index inflation (`subindex_mode: spread`, default): education / health / housing exist only from 2013, so the
  long sample is kept and each missing month is filled as `general + spread`, with the spread resampled in 12-month
  runs from 2013+ history (months with |spread| > 4pp, e.g. the Jun 2013 housing jump, are excluded from the pool).
  Imputed spreads are independent of asset returns - a simplification. `strict` keeps 2013+ only.
* `bootstrap.py` - circular block bootstrap of monthly data compounded to annual scenarios (`block_months: 12`
  resamples whole historical years). Optional `target_annual_mean` imposes forward-looking mean returns.
* `regime.py` - Gaussian hidden-Markov model fitted by EM (no external HMM library); states ordered by equity variance.
* `generators.py`, `tree.py` - scenario tree with configurable branching (`[5,4,3,3,3]` = 540 leaves), per-node
  moment matching (mean exact; covariance exact once a node has more children than series, otherwise best
  rank-`(n-1)` fit; skewness/kurtosis are not matched), and non-branching stages (`1`) for long horizons.
* `arbitrage.py` - per-node LP test for one-period arbitrage, a long-only dominance test, and an optional
  minimal repair. Use at least 3 children per branching stage (3 assets): matched 3+-child nodes were arbitrage-free
  in every test and report run; 2-child nodes always admit an arbitrage (and in the real-data trees every one had a
  dominated asset). The repair removes the arbitrage but shifts expected returns by about 3 points (debt up, gold
  down), so it is off by default.
* Caveat for Stage 3: a stage with 1 child gives the optimiser perfect foresight of that year, so such stages
  must be handled with shared (non-anticipative) decisions or a fixed policy, not free allocation.

## Stage 3: optimisation model

```powershell
python scripts/stage3_report.py     # offline; writes results/stage3/
```

`src/model/`: `goals.py` (Goal, Household, TaxRates, ModelParams, retirement corpus, life-table hazards),
`dtree.py` (scenario tree x random-goal events, per-goal payment schedules), `stochastic.py` (Pyomo model, HiGHS),
`report.py` (first-stage plan, funding probabilities, "gives way first"), `plan.py` (`optimise`, VSS, `shift_goals`),
`io.py` (YAML case loader). Example case: `data/inputs/example_household.yaml`.

Model in one paragraph. Decisions at every node: money added and holdings per goal sub-portfolio and asset,
transfers between sub-portfolios, the fraction of each due amount that is paid, and (FLEXIBLE goals) a binary for
the year of payment. Constraints: wealth balance, no short selling or borrowing, surplus limit, equity cap, tax on
realised gains, and a soft Rockafellar-Uryasev CVaR limit on the shortfall *fraction* of each high-priority goal.
Objective: expected priority-weighted funded fractions minus shortfall, postponement and CVaR-violation penalties
(plus a tiny reward for terminal wealth so unspent surplus is not left arbitrary).

Modelling choices to state in the paper:
* **Horizon.** The tree covers the first `len(branching)` years. Needs beyond it (and retirement corpora) are
  credited at the leaves as the funded fraction of their discounted, inflated need; Stage 4 re-optimises yearly
  (rolling horizon) so only today's decision is used.
* **Timing.** Surplus of year `t` is available at time `t`, before that year's goals are paid.
* **RANDOM goals** occur at most once; the tree branches on occurrence (nodes grow by about `t + 1` per random goal).
  Non-occurrence leaves get a reserve credit weighted by P(event within `reserve_years`).
* **Tax** is a flat rate on the gain share `1 - 1/P` (price index since the root) of every sale: a conservative
  bound (new lots are over-taxed), no exemptions or loss set-off.
* **Retirement** is a corpus = survival-weighted PV of inflation-linked withdrawals (the death age is averaged here;
  Stage 4 simulates death ages for evaluation).
* **Binaries** make the MIP slow on large trees; `mip_gap` (1% default) and `time_limit` bound it, and
  `binary_postponement=False` gives the LP relaxation (payment in instalments).
* **VSS** = RP - EEV; EV = single mean path with random goals at expected cost; EEV fixes the first stage at the EV plan.

## Stage 4: baselines and rolling out-of-sample backtest

```
python scripts/stage4_report.py            # full run, about 70 min on 14 workers (main 15, stress 4, sensitivities 49); writes results/stage4/
python scripts/stage4_report.py --quick    # 2 starts x 2 draws, about 2 min; writes results/stage4_quick/
python scripts/stage4_households.py        # the six households in data/inputs/households/, about 30 min; writes results/stage4_households/
python scripts/stage4_households.py --specs fixed,blend50 --tag blend50   # half-blended SP vs 60/40 (use --specs fixed,prior --tag prior for the long-run view)
python scripts/stage4_households.py --dir households_cashflow   # households with loans, EPF/PPF and pay changes
```

**Design.** One household (`data/inputs/backtest_household.yaml`: age 50, five goals, priorities 1.5-3) is simulated
over 10-year windows starting in each FY 2008-2016, with realised annual returns and inflation applied. Each
(strategy, start, event draw) is an independent path; paths of different strategies with the same start and draw see
identical RANDOM-goal events (common random numbers). 10 draws per start in the main comparison, 5 in the sensitivities.

| Strategy | Rule |
|---|---|
| Fixed 60/40 | whole surplus into one pool, 60% equity / 40% debt, rebalanced yearly |
| Age glide path | equity = (100 - age)/100 clipped to [20%, 80%], rest debt |
| Per-goal SIP plans | one account per goal; SIP from an assumed return (10/8/6.5% by horizon) and 6% inflation; scaled down pro rata if above the surplus; never re-computed |
| Per-goal SIP (annual re-plan) | same, but every year recomputed from current balances so freed-up savings go to the goals still ahead |
| Rolling SP | each year: refit the scenario generator on data up to that March only, build a [6,5,4] tree (`backtest.branching`), solve the Stage 3 model, apply the first-stage decision |

**Settlement rule (all strategies).** A goal is paid pro rata from its account (the pool, or its own SIP account) after
tax; if short, the affordable part is paid; FLEXIBLE goals are postponed while their window allows (the SP chooses
postponement itself). RETIREMENT is evaluated as a corpus check at its year (the corpus is not consumed).
Metrics: per-goal full-funding rate (given the goal was needed), mean funded fraction, CVaR(90%) of the shortfall
fraction, priority-weighted funding score, share of paths with all high-priority goals funded, real terminal wealth,
turnover, tax paid. The standard error of a paired difference is taken **across start years** (overlapping windows
are strongly dependent, so 9 starts, not 90 paths, is the effective sample).

**Outputs** (`results/stage4/`): `strategy_table`, `goal_table`, `by_start`, `paired_vs_baselines`, `stress_*`,
`sensitivity_*` (CSV), long per-path tables, `backtest_overview.png`, `stress_tests.png`, `sensitivity.png`,
`console_output.txt`.

**Look-ahead and other caveats (read before reporting numbers).**
* Only the scenario generator is strictly out of sample. The debt proxy was calibrated on the full-sample fund
  overlap, and the general-CPI splice factor uses all years.
* Sub-index inflation (education, health, housing) exists only from 2013; before that realised sub-index inflation
  falls back to general CPI, so goal-specific inflation matters little for 2008-2012 starts.
* The historical bootstrap is gold-heavy (gold had a very strong run), so the SP tilts to gold (about 50% of weight on
  average). `backtest.prior_means` and the "prior-mean returns" variant show the effect of tempering this.
* The life table is the official ORGI SRS India table (all persons, not sex-specific or health-adjusted): 2020-24 in the app, 2016-20 for the Stage 4 results in this section. The Stage 3 note that Stage 4 would simulate death ages is not implemented:
  RETIREMENT is a corpus check, not a stream of withdrawals.
* Tax in the engine is average-cost with flat rates (equity 12.5%, debt 30%, gold 12.5%); no exemptions or loss set-off.
* One household, one set of goals: results show behaviour on this case, not general superiority of any strategy.

**Does a bigger re-optimisation tree close the gap to 60/40?** No. The API experiment found that a 36-future tree gives a
seed-dependent first-stage split, so the default re-optimisation tree is now `[6,5,4]` (120 futures; `backtest.branching`
in `config.yaml`). Three runs of the rolling SP, 9 starts x 10 draws:

| | `[4,3,3]`, placeholder life table | `[6,5,4]`, placeholder life table | **`[6,5,4]`, real SRS life table (final, `results/stage4/`)** |
|---|---|---|---|
| Weighted funding score (60/40: 0.987) | 0.957 | 0.951 | **0.945** |
| Paired difference vs 60/40 (SE across starts) | -0.030 (0.012) | -0.036 (0.011) | **-0.041 (0.012)** |
| Home down payment fully funded / Retirement fully funded (60/40: 100% / 67%) | 29% / 77% | 11% / 72% | **11% / 72%** |
| Yearly turnover | 0.12 | 0.16 | **0.15** |
| Stress start FY2007 / FY2019 score (60/40: 0.968 / 1.000) | 0.912 / 1.000 | 0.905 / 1.000 | **0.899 / 1.000** |

(Earlier runs are kept in `results/stage4_prev_tree433_placeholder_lifetable/` and `results/stage4_tree654/`.) Sampling
noise in the small tree is therefore not what holds the SP below 60/40, and neither is the life table: the rolling SP
scores about 4 points below fixed 60/40 and is behind it on every one of the 9 start years (win rate 0). It sacrifices the
low-priority Home goal (fully funded in 11% of paths against 100% for 60/40) to protect Retirement (72% against 67%) and
to keep all high-priority goals funded in every path, which is the priority trade-off the model is built to make. The
sensitivity variants, now run on the larger tree, show which assumptions close the gap: equal priorities score 0.982 and
prior-mean returns 0.990 (default 0.944); the CVaR limits and level barely matter (0.947-0.951) and neither does a single
CPI (0.948).

**Solver failures and the fallback.** With `[6,5,4]` the exact solve sometimes finds no feasible integer solution in the
30 s limit. The earlier run answered that by using 60/40 for the year, which biases the SP toward 60/40. The policy now
re-solves once with continuous postponement (an LP, solved exactly) and only then falls back to 60/40. In the final main run
that rescued 8 years and none fell back to 60/40 (0 optimiser failures in 450 paths). In the sensitivity runs 47 years
were rescued and 5 (all at year 0, not in the main table) still fell back to 60/40, which can only pull those variants
slightly toward 60/40. The script prints both counts.

**Six different households.** The example household is one case. `scripts/stage4_households.py` repeats the comparison for
the six households in `data/inputs/households/` (young saver, mid-career with two education goals and early retirement,
near-retiree, comfortable, long horizon with a small surplus, underfunded), each with the same starts, 10-year windows,
`[6,5,4]` re-optimisation tree and 5 event draws per start (225 paths per household). Output: `results/stage4_households/`.
The rolling SP was run three ways, which differ only in the return assumption behind its scenarios (`results/stage4_households_blend50/`
and `results/stage4_households_prior/` hold the other two). Priority-weighted funding score (1 = every goal fully funded when needed):

| Household | Fixed 60/40 | SP, historical | SP, half blend | **SP, long-run view** |
|---|---|---|---|---|
| Comfortable | 1.000 | 0.999 | 1.000 | 1.000 |
| Long horizon, low surplus | 1.000 | 1.000 | 1.000 | 1.000 |
| Mid-career, tight | 0.845 | 0.831 | 0.847 | **0.857** |
| Near-retiree | 0.958 | 0.949 | 0.949 | 0.958 |
| Underfunded | 0.649 | 0.630 | 0.634 | 0.631 |
| Young saver | 0.992 | 0.998 | 0.999 | 0.999 |
| **Average score** | **0.907** | 0.901 | 0.905 | **0.907** |
| Average share of paths with every high-priority goal funded | 0.759 | 0.748 | 0.789 | **0.811** |
| Average worst-10% shortfall (lower is better) | 0.172 | 0.151 | 0.136 | **0.135** |

* **Why the historical SP trails 60/40: the sample, not the model.** In the bootstrapped history (2000-2026) gold returned
  15.7% a year with 17.8% volatility, equity 15.7% with 24.8%, and the two are correlated at -0.19. Gold dominates equity
  in that sample, so a risk-averse optimiser rightly leans on gold (about 25% equity, 50-70% gold at the first step), and
  then equity does better out of sample. We checked the alternatives: multiplying the reward for leftover wealth by 500 or
  switching the CVaR limit off barely moves the allocation. What moves it is the return assumption, as the table shows.
* **More weight on the long-run assumption did better, monotonically.** Average score 0.901 -> 0.905 -> 0.907 (60/40:
  0.907); high-priority funding 0.748 -> 0.789 -> 0.811 (60/40: 0.759); worst-case shortfall 0.151 -> 0.136 -> 0.135 (60/40:
  0.172). The long-run view (equity 11%, debt 7%, gold 7% a year; `scenarios.prior_annual_mean`) keeps the sample's
  volatility and correlations and replaces only the mean returns. Mid-career-tight is the clearest win (+0.012 over 60/40,
  SE 0.007; every high-priority goal funded in 82% of paths against 56%).
* **It is level with 60/40, not clearly better.** Averaged over households the long-run SP ties 60/40 on score; no
  household is more than about two standard errors from zero. The one household where it clearly trails is the
  underfunded one (-0.018, SE 0.008): its medical goal is funded in 17% of paths against 54% for 60/40, and it ends with
  about half the terminal wealth. It beats the two per-goal SIP strategies in every household (by 0.06 to 0.31).
* **Default in the app.** `return_view` has three values: `historical`, `blended` (the default, halfway) and `longrun`.
  The default was changed from the historical sample to the half blend because the historical setting was the worst of
  the three. The long-run figures are my assumptions, not data, and they were set before these runs but not independently
  of the earlier example-household runs, so treat the improvement as a hypothesis worth testing on real households.
* **Caveats.** Six households and 9 overlapping start years are a small sample, and I built the households myself. The
  young-saver results include yearly solves where the optimiser failed and the policy used 60/40 for the year (8 in the
  historical run, 5 in the half blend, 4 in the long-run view), so its small edge over 60/40 is partly 60/40 itself. Other
  failures: mid-career 1 and underfunded 2 (historical), underfunded 2 and near-retiree 1 (half blend), underfunded 2 and
  near-retiree 1 (long-run). The young-saver household was re-run on its own after the first run was interrupted, with the same
  code and seeds. The blended runs used `--specs fixed,blend50` and `--specs fixed,prior` (`--tag` picks the folder).

### Are 9 windows too few? A proxy-era supplement (14 December 2026)

The main comparison has 9 overlapping 10-year windows (starts FY2008-2016). To see whether the ranking depends on that choice, the same code was run
for five earlier starts, FY2002-2006 (`python scripts/stage4_report.py --starts 2002,2003,2004,2005,2006 --tag proxyera --skip-sens --skip-stress`, 219 s,
`results/stage4_proxyera/`; 10 event draws per start, same strategies, same `[6,5,4]` tree). **Limits:** before 2008 the realised returns come from
the proxy series (Sensex plus an assumed 1.3% dividend, COMEX gold times USD/INR, and a carry-only debt proxy), not from real funds, sub-index
inflation falls back to general CPI, and the generator for FY2002 is fitted on only five years of data. These starts also overlap the later ones, so they are
not independent evidence.

| Priority-weighted funding score | Fixed 60/40 | Age glide path | Rolling SP | SIP (re-plan) | SIP plans |
|---|---|---|---|---|---|
| FY2008-2016 starts (9, the headline) | 0.987 | 0.986 | 0.945 | 0.778 | 0.557 |
| FY2002-2006 starts (5, proxy era) | 0.984 | 0.985 | **0.989** | 0.801 | 0.600 |
| All 14 starts | 0.986 | 0.985 | 0.961 | 0.786 | 0.572 |

Reading: it does **not** change the conclusion. The plan is far ahead of the per-goal SIP baselines in every start, level with the simple mixes in the five
earlier starts (all near 1.0, because those were good equity years: Rolling SP minus 60/40 is +0.005, tied on 74% of paths), and behind them in the
FY2008-2016 starts, with the largest gaps for plans starting in FY2008 (-0.078), FY2009 (-0.060), FY2011 (-0.095) and FY2012 (-0.078). Over all 14 starts
the plan ranks 3rd of 5, 0.025 (standard error 0.010 across starts) behind fixed 60/40, and is level or ahead in 6 of the 14 starts. The old explanation
still stands: the optimiser funds the high-priority goals on every path but gives up the home down payment's funding in the harder windows (see the
sections below). The supplement adds evidence that the result is not an artefact of the start-year range, not evidence that the method beats a fixed mix.

### Does a larger weight on leftover wealth close the gap to 60/40? (no)

The optimiser ends with less wealth than a fixed 60/40 mix because `wealth_tiebreak` (default 0.001) makes it nearly indifferent to money left over once the
goals are covered. To test whether that weight is the cause, the six households were re-run with it at 0.05 and 0.25 (`--specs fixed,wealth05` / `wealth25`,
long-run return view, same starts and draws). Median final wealth in today's lakh, and the share of runs that fund every high-priority goal:

| household | 60/40 | default | 0.05 | 0.25 | HP funded: 60/40 / default / 0.05 / 0.25 |
|---|---|---|---|---|---|
| comfortable | 218.5 | 184.4 | 187.0 | 185.8 | 1.00 / 1.00 / 1.00 / 1.00 |
| long_horizon_low_surplus | 16.6 | 7.5 | 7.2 | 6.8 | 1.00 / 1.00 / 1.00 / 1.00 |
| mid_career_tight | 29.4 | 27.1 | 28.6 | 26.5 | 0.56 / 0.82 / 0.73 / 0.80 |
| near_retiree | 215.1 | 145.1 | 145.7 | 145.7 | 1.00 / 1.00 / 1.00 / 1.00 |
| underfunded | 12.5 | 6.8 | 6.8 | 6.8 | 0.04 / 0.04 / 0.04 / 0.04 |
| young_saver | 30.3 | 22.0 | 22.0 | 21.8 | 0.96 / 1.00 / 1.00 / 1.00 |

Raising the weight 250 times changes final wealth by a few lakh at most and moves the average equity share by 0.06 or less in either direction, so the weight is not what keeps
the optimiser below 60/40 on leftover wealth, and the default stays at 0.001. Goal scores are within 0.02 of each other in every household (60/40 is ahead only in `underfunded`, 0.65 against 0.63), and the optimiser funds all high-priority goals
as often as 60/40 or more often in every household (0.82 against 0.56 in `mid_career_tight`). So the lower final wealth is money left over after the goals, not goals missed.
The cause is isolated in the next section.

### What the leftover-wealth gap to 60/40 is, and what does not close it

On the median, the optimiser ends the 10-year backtest with 8% to 55% less leftover wealth than fixed 60/40 in all six households (long-run view table above), while funding the goals as often or more often. Three things were tested on `near_retiree`, `comfortable`, `mid_career_tight` and `underfunded` (5 draws per start, long-run view, `results/stage4_households_diag/`):

| | Goal score (60/40) | High-priority goals all funded (60/40) | Median leftover wealth, Rs lakh (60/40) |
|---|---|---|---|
| Default optimiser | 0.958 / 0.857 / 0.631 / 1.000 (0.956 / 0.844 / 0.649 / 1.000) | 1.00 / 0.82 / 0.04 / 1.00 (1.00 / 0.56 / 0.04 / 1.00) | 145 / 27 / 7 / 184 (215 / 29 / 12 / 219) |
| **CVaR limit switched off** | 0.956 / 0.857 / 0.663 / 1.000 | 1.00 / 0.76 / 0.13 / 1.00 | 145 / 30 / 7 / 178 (**no change in wealth**) |
| Wealth reward 5 (5,000 times the default) | 0.949 / 0.817 / 0.627 / 0.999 | 1.00 / 0.56 / 0.07 / 1.00 | 179 / 45 / 13 / 230 |
| Wealth reward 50 | 0.824 / 0.688 / 0.589 / 0.738 | 0 / 0 / 0 / 0 | 202 / 76 / 13 / 343 |

(Households in the order near_retiree / mid_career_tight / underfunded / comfortable.) What this shows:

* **It is not the tail-risk limit.** Removing it leaves leftover wealth unchanged.
* **It is not under-investing.** The optimiser invests the whole surplus every year. Its lower "contributed" total in some households is goals it pays straight out of that year's surplus, in lumps the size of the goal (the differences are multiples of about Rs 10 lakh); the money still reaches the goal.
* **It is the mix the optimiser holds** (20% to 40% equity in the safe households, against 60%), and a bigger wealth reward moves it only by giving up goals: reward 5 loses the high-priority protection in `mid_career_tight` (every high-priority goal funded in 82% of paths becomes 56%, the same as 60/40), and reward 50 funds no high-priority goal at all.

**A second solve that puts goals first** (`growth_stage` in `ModelParams`, off by default): after the normal solve, with every payment held at or above its first-solve value and the goal objective within a tolerance of its best, maximise expected wealth at the leaves. In a single solve on `near_retiree` a 2% tolerance moves equity from 40% to 76% for 8% more expected leaf wealth and 0.8 points more expected shortfall. In the rolling backtest (`--specs fixed,prior,growth2`, 3 households, 2 draws per start, `results/stage4_households_growth/`) it did **not** close the gap:

| | Fixed 60/40 | Default optimiser | Goals first, then growth (2%) |
|---|---|---|---|
| Goal score: near_retiree / mid_career_tight / comfortable | 0.957 / 0.861 / 1.000 | 0.958 / 0.863 / 1.000 | 0.962 / 0.866 / 1.000 |
| Median leftover wealth, Rs lakh | 215 / 29 / 218 | 151 / 28 / 181 | 159 / 29 / 181 |
| Average equity share | 0.60 / 0.58 / 0.60 | 0.38 / 0.80 / 0.32 | 0.46 / 0.85 / 0.65 |

It keeps every goal outcome (high-priority funding 1.00 / 0.89 / 1.00, the same as the default) but wealth rose only 5%, 2% and 0% (`comfortable` doubled its equity share and ended with the same median wealth), it raised turnover (in one `comfortable` path 0.13 a year against 0.05 for the default and 0.01 for 60/40, with tax of Rs 9.3 lakh against 7.5 and 4.6 on about Rs 2.7 crore) and added about 10 seconds to each solve, so it is **not** enabled in the app.

**What the remaining gap is.** By start year the differences go both ways: in `comfortable` the default beats 60/40 in 2 of the 9 start years (and ties in a third) and the growth version in 3, and loses by up to Rs 50 lakh in the others (equity rallied for the 2012 to 2016 starts, which a 60% equity mix held throughout). The mean paired difference is -17 lakh (about 2.7 standard errors over the start years) for the default and -16 lakh (about 2 standard errors) for the growth version. Those 9 windows overlap and share one market history, so this is evidence that the optimiser trails 60/40 on leftover wealth in this history, not a measured loss of expected wealth. The model is built to fund goals, not to maximise what is left, and on the evidence above, asking it to do more of the latter costs goals. State it that way and do not report the wealth gap as fixed.


## Stage 5: web app (FastAPI + Next.js)

```
python -m uvicorn src.api.main:app --port 8000     # API (docs at http://localhost:8000/docs)
cd web && npm install && npm run dev                # app at http://localhost:3000
```

The browser only talks to the Next.js server, which proxies `/api/*` to FastAPI (`BACKEND_URL`, read when `next build` runs, so set it before building; default
`http://127.0.0.1:8000`). Offline: the API reads the Stage 1 data cache and the Stage 4 result tables.

| Endpoint | |
|---|---|
| `GET /api/health` | liveness |
| `GET /api/defaults` | example household and goals, limits, disclaimer, life-table placeholder flag (false with the supplied SRS table), `rates`, `data_as_of` and `stale_rates` |
| `POST /api/plans` | validates the request (422 with readable messages), queues a solve, returns `{id}` (202) |
| `GET /api/plans/{id}` | poll: `queued / running / done / error / cancelled`, elapsed time, and the result when done |
| `DELETE /api/plans/{id}` | cancel: a queued plan never runs; a running one is abandoned and its result discarded |
| `GET /api/plans/{id}/export?format=xlsx\|csv` | the finished plan as an Excel workbook, or a zip of CSV files (both carry the inputs and the disclaimer) |
| `GET /api/backtest` | the Stage 4 tables (`results/stage4/*.csv`) plus the caveats |
| `POST /api/ai/intake` | optional assistant: plain-words description to a draft form (503 when no assistant is switched on) |
| `POST /api/ai/explain` | plain-words summary of a finished plan; the code-written summary is served even without an assistant |

A plan result holds today's decision (amount to invest, overall equity/debt/gold split, tax on rebalancing), per-goal
funding probabilities and shortfall statistics (expected and CVaR), which goal gives way first, the postponement plan,
a wealth fan chart, optionally the value of the stochastic solution, and warnings.

**Design notes.**
* Solves can take a while, so the API is job-based (in-memory store: results are lost on restart, which is fine for a
  research tool; a multi-user deployment would need a real queue). Plans are solved in up to `GOALWISE_WORKERS` solver
  processes at once (default: a quarter of the cores, at most 4; 1 solves inside the API process). See "Speed" below.
* Requests are bounded (at most 10 goals, a tree of at most 150 leaves and 4 stages, time limit up to 600 s).
* The scenario generator is built once per process, on first use (about 3 s here, once the data cache is on disk).
* The planning-tool disclaimer is in a banner on every page, on the About page and in every API result and the
  backtest payload.
* The per-goal sub-portfolios of the model are an accounting device (money can move between them at almost no cost),
  so the app shows only the overall asset split, not how much sits "in" each goal.
* Goals whose due date or postponement window falls beyond the scenario tree are valued with the terminal credit; the
  app labels them "beyond tree" and says so when a flexible goal's payment is deferred past the tree.
* **Tree size matters.** Measured on the example household (8 random seeds, then 4): with the 36-future tree `[4,3,3]` the
  suggested equity share ranged from 0% to 47% and debt from 21% to 83% (standard deviations 16 and 21 points) just by
  changing the seed; with `[6,5,4]` (120 futures, about 10 s per plan) the split was stable to 1-2 points. The API
  therefore defaults to `[6,5,4]` and warns when a request has fewer than 100 futures. The Stage 4 rolling backtest
  now uses `[6,5,4]` too.
* **Stability check.** An optional setting (0-4 extra solves, or the "Check stability" button on the results page)
  re-solves the plan on differently drawn futures (seeds `seed + 1000k`) and reports how far today's asset split and each
  goal's funding chance move. A split that moves by more than 10 points is flagged "varies" and added to the warnings.
* **What if.** Up to three one-step changes (invest 20% more or less, a goal a year earlier or later, retire two years
  earlier or later) are solved on the same simulated futures and compared with the current plan.
* **Verdict and fix list.** The results page opens with a plain verdict (goals on track, the most exposed goal, this year's
  investment, which goal is cut first in the worst 10% of futures). When a goal is below the 90% line, "Find ways to fix
  this" (`web/lib/fixes.ts`, `web/components/FixPlan.tsx`) takes the most important goal that is not on track and solves up
  to four single changes on the same futures, one after another (the server runs one plan at a time, about 20 s each, without
  the extra diagnostics): invest 25% more, move that goal two years later (or retire two years later), aim 15% lower, raise
  the yearly step-up by 2 points. They are ranked by goals on track, then progress toward the line, then total funding
  chance; a change that helps by lowering another goal says so. "Apply and re-solve" writes the change into the inputs, solves
  the full plan and keeps an Undo on the editor page. On the default household with a saved session, the best changes took
  Retirement from 36% to about 100% (invest 25% more, or a 2-point higher step-up) and 95% (retire two years later). One
  household, one run: it shows the mechanism works, not how large the effects usually are.
* **Saved plans and sharing.** Named plans are kept in the browser (at most 20); "Copy share link" puts the inputs in the
  URL fragment (`#plan=...`), which is never sent to the server, and opening such a link loads them. There are no accounts: saved plans live only in
  that browser on that machine (clearing site data deletes them) and do not sync across devices; the share link is the way to move one.
* **Exports.** Excel (Summary, Goals, Give way order, Postponement, Wealth fan, First-year holdings, Stability, Value of
  stochastic solution, Inputs, Notes) and CSV-in-zip, generated from the stored result, so they match the screen.
* **Solver information.** Each result reports the solver status, final MIP gap and solve time. The gap is only known at the
  end: HiGHS is called through a blocking interface, so the progress screen shows phases and elapsed time, not a live gap.
* **Speed.** One solve of the default tree (6 x 5 x 4 = 120 futures, about 30,000 variables) takes 10 to 14 s on a quiet
  laptop and up to about twice that when other programs are busy; 60 futures take about 8 s, 36 about 3 s. Almost all of it
  is the first LP relaxation inside HiGHS (7 of 9.7 s in one run). What was done: (1) plans run in separate solver processes,
  because HiGHS keeps global state and two threads solving in one process crash it (tested: it exits without a message), so
  the fix list's four what-if plans are sent together and finish in about 14 s instead of 40 to 55; (2) the same inputs asked
  twice are answered from a 32-plan cache (plans are seeded, so the answer would be identical; the result says `cached`);
  (3) the page now says how long a plan usually takes. What was tried and did not help: HiGHS simplex, scaling and
  edge-weight options (the default was the best), and the interior-point method without crossover (4 s against 8 s on the
  relaxation, but it ends at a slightly different, non-vertex answer and the plan uses the integer solve). A fast "preview"
  on fewer futures was rejected: the first-stage split moves too much with the number of futures (36 futures: 32% equity,
  52% debt, 17% gold; 120 futures: 35%, 21%, 44%), so showing it first and then replacing it would mislead. Making a single
  solve much faster would mean changing the model (one account per goal and asset at each of 583 nodes), which was not done.
  Each solver process holds a copy of the model and the data (a few hundred MB); set `GOALWISE_WORKERS` lower on a small host.
* **Abuse limits.** Per client address, `GOALWISE_RATE_PER_MIN` (default 20) plans a minute (429 with `Retry-After`), and
  `GOALWISE_MAX_ACTIVE` (default 25) plans queued or running at once (503 with `Retry-After`). 0 turns a limit off.
  Behind a proxy the address is taken from `X-Forwarded-For`.
* Request validation is stricter than the schema alone: goal names must be unique, a retirement goal's year is derived
  from the retirement age (and checked against it), at least one goal needs a positive priority, and NaN/Infinity are
  rejected with a readable 422.
* **Loans, EPF/PPF/NPS, pay changes and an emergency fund** (all optional, off by default, so the validated model and the
  Stage 4 results are unchanged without them). They enter the model through one function, `Household.surplus_at(t)`,
  which every constraint, the terminal credit and the exports already use: a loan takes `12 x EMI` out of the money
  available in each of its remaining years; an account (`FixedAccount`) takes its contribution out (unless it is already
  deducted from pay, as EPF usually is) and returns `payout_share x balance` as cash in its payout year, tax-free; a pay
  change multiplies the money available over a window of years. If loans and contributions exceed the money available
  in some year the request is rejected (422) with the year and the shortfall. The emergency fund is a reserve
  (`months x monthly expenses`, in today's prices, indexed to the path's general inflation) that must be held in debt at
  every node of the tree; it is a soft constraint, with a penalty of `emergency_penalty` (10) times the top goal priority,
  so an impossible reserve produces a reported shortfall instead of an infeasible model. The results page shows the money
  available each year, the account payouts and how well the reserve is covered (today, weakest future, average).
  Tested by hand-calculated cases, scale invariance and the API/export tests. **The rolling backtest supports loans,
  accounts and pay changes** (not the reserve): each year the optimiser re-plans with `Household.shifted(k)`, which
  re-times every cash flow to "years from now" (an account carries its accumulated balance forward; a property test
  checks `h.shifted(k).surplus_at(t) == h.surplus_at(k + t)` for every k and t), and the engine never lets a strategy
  spend more than the money available that year. `data/inputs/households_cashflow/` has two such households, run with the
  historical-sample SP (`results/stage4_households_cashflow/`, 225 paths each, no optimiser failures): with a home loan, a
  career break and a promotion the SP ties 60/40 (1.000 against 1.000); with a car loan, a PPF payout and an EPF it scores
  0.948 against 0.963 (-0.015, SE 0.005), the same history-driven shortfall seen elsewhere, and beats both SIP strategies by
  0.07 to 0.48. Not
  modelled: prepaying a loan, tax on NPS annuities or on payouts above the limits, and a reserve held anywhere but debt
  (the backtest rejects a household with a reserve, because only the optimiser would be bound by it).
* **Retirement drawdown check** (`src/model/drawdown.py`). The plan treats retirement as a corpus to hold on the first
  withdrawal day: withdrawal times a life-table factor. That is an *average*. The check simulates the retirement itself,
  drawing a death age from the life table and yearly returns and inflation from the plan's own bootstrap, withdrawing a
  constant real amount at the start of every year alive, and counts how often the money runs out first. On the
  retirement goals of three of the test households, living off exactly the planned corpus (40/50/10 equity/debt/gold,
  rebalanced yearly) ran out before death in 16-24% of simulated lives; 109-122% of the planned corpus gave 90% confidence
  and 122-135% gave 95%. The app shows this as a table with every plan that has a retirement goal (setting
  `retirement_check`, on by default), adds a warning when the planned corpus is below the 90% level, and exports a
  "Retirement check" sheet. Assumptions: fixed retirement weights, no pension or annuity income, no tax, no bequest motive,
  all-persons life table.
* Tests (`tests/test_api.py`, `tests/test_jobs.py`) use a synthetic generator, so they run offline and without the data cache.

**UX design.**
* Three-step wizard (Household, Goals, Review & run) with a sticky "plan at a glance" summary and goal timeline; on
  phones the summary collapses to a bottom action bar.
* Inline validation that mirrors the API limits and reveals problems only after a step is left or a run is attempted;
  amounts show lakh/crore read-outs; plain-language labels with short help pop-overs for technical terms (CVaR,
  branching, priority, cost inflation).
* Inputs are saved in the browser (`localStorage`), with a one-click return to the example case. Saved data is
  sanitised on load (wrong types, unknown goal types, hand edits), and an error page offers to clear it, so a bad value
  can never lock the page.
* Each field shows its error as soon as it is left, not only when the step is finished.
* While a plan runs, the app shows named phases, elapsed time and queue position, and lets you cancel and keep editing.
* Status is always conveyed in text as well as colour; keyboard skip link, ARIA labels on charts, reduced-motion and
  print styles are included.

**Docker.** `docker compose up --build` (from this folder) builds the API (`Dockerfile.api`, runtime dependencies in
`requirements-api.txt`; one API process on purpose because the job store is in-process, which solves plans in `GOALWISE_WORKERS` solver processes) and the web app (`web/Dockerfile`,
with `BACKEND_URL` fixed at build time) and serves the app on http://localhost:3000. The image carries the cached data
(`data/raw`, `data/processed`, `data/inputs`, `data/rates.yaml`); refresh them with `python scripts/refresh_data.py` and rebuild.
**Verified on 14 Dec 2026** (Docker 29.6, Windows): both images build (API 974 MB, web 1.3 GB). The first run found a real bug, the API container
exited because `data/rates.yaml` was not copied into the image; it is now. After the fix the stack ran from the compose file (web on a different
host port): the API reports healthy, `/api/defaults` returns the data version through the web proxy, a plan solves in 6 s in the 2 solver workers,
the fund search and holdings valuation work from inside the container (outbound internet), the pages render, and the API log has no errors
(API about 385 MB in use, web about 93 MB). Not tested: a long uptime, several users at once, a machine other than this one.

**Known limits of the app.** The life table describes the whole Indian population; plans are held in memory (lost on
restart) and solved one at a time. EPF/PPF/NPS payouts are assumed tax-free, loans are never prepaid by the model and the
emergency fund is held only in debt; the rolling backtest supports loans, accounts and pay changes but not the emergency fund.

### Pages and how they connect

| Route | What it is |
|---|---|
| `/` | Landing page: five questions a first-time user asks, each leading to the right tool, plus a "which tool?" guide |
| `/learn` | New to investing: readiness check, steps, options, glossary |
| `/quick` | If I invest, what could I get? (4,000 simulated futures; real fund lookback) |
| `/decide` | Education loan, prepay a loan or invest, and lump sum against SIP |
| `/tools` | Instant calculators (SIP, tax regime, prepay or invest, FIRE, inflation) |
| `/plan` | The multi-goal planner (the optimiser). It used to be at `/` |
| `/backtest`, `/about` | The out-of-sample study; method and limits |

Old links keep working: `/?handoff=1` (a tool sending something into the planner) and `/#plan=...` (a shared plan) are redirected to `/plan` with the
query and fragment kept (`web/components/LegacyRedirect.tsx`). Quick Check, the SIP calculator, Decisions and the planner each carry a one-line note
(`web/components/WhichTool.tsx`) saying what they are for and where to go for a different question.

## Quick check (for students and first-time investors)

`/quick` in the web app answers "if I invest this much for this long, what might I get, and will I reach my goal?" without
the full planner. Enter a lump sum and/or a monthly amount, the years, and an optional target (in today's money).

* **Simulation** (`src/model/quickcheck.py`, `POST /api/quickcheck`): 4,000 futures from the same block bootstrap of Indian returns and
  inflation as the planner (default return view: blended). Five options on the same futures: cash, safe (debt), balanced (40/50/10),
  growth (70/20/10) and all equity. Shows a bad / typical / good case in today's money, the chance of ending below what you put in, a yes /
  maybe / unlikely verdict (at least 75% of futures reach the target = likely, 50-75% = possible), and the monthly amount needed
  for 50 / 75 / 90% confidence. That last number is exact, not a search: final wealth is linear in the amounts invested.
* **Real fund lookback** (`src/api/funds.py`, `GET /api/funds/search`, `POST /api/funds/lookback`): picks any Indian mutual fund through the free
  MFapi service (AMFI data) and shows what the same lump sum or SIP would be worth today, the yearly return (XIRR), and the worst fall.
  Only the search words and the scheme code are sent to MFapi; responses are cached for an hour. No exit load, tax or fees. It is a
  lookback, and the tool never recommends a fund.
* **My holdings, at today's prices** (`POST /api/funds/holdings`, panel "Fill this from my mutual funds" in the Full Plan household step): the
  user finds each fund, types the units held, and the server values them at the latest published price (MFapi `/latest`, one small call per
  fund, six at a time). The result fills "what you already have invested" (replace or add). Only scheme codes go to MFapi; units are multiplied
  and not stored. Equity / debt / gold is guessed from the category and name (`classify`), and when it is not clear (hybrid funds) the user
  chooses. A fund whose latest price is more than 10 days old (closed or merged; the search list includes some from 2013-14) is flagged,
  left out of the totals, and blocks the fill until removed. Dividend / payout plans are flagged because units are valued as Growth.
  Prices are published once a day, so this is yesterday's close, not a live quote. The cost-basis boxes are not touched.
  **Other investments** (fixed / recurring deposits, EPF/VPF, PPF, direct stocks, gold you would sell, NPS, other) have no price service, so the amount
  is typed from a statement; each has a default class (FD, EPF, PPF = debt; stocks = equity; gold = gold) the user can change, and NPS / other must be
  chosen. They are added to the same equity / debt / gold totals; the apply buttons stay off until every item is placed. Tests:
  `tests/test_holdings.py` (MFapi is faked, no network).
* **Monthly data refresh** (`src/data/refresh.py`, `python scripts/refresh_data.py [--dry-run]`): re-downloads the three fund price histories,
  rebuilds the simulation tables in a scratch copy, and swaps them in only if every check passes: the download can be read and has no bad
  prices, history did not shrink or get rewritten (over 2% of stored days differing by over 1%), no fund has stopped reporting (45 days),
  the rebuilt returns have no gaps after each asset starts and end no earlier than before, validation has no errors, and no existing
  month's return moved by more than 5 percentage points. If any check fails the old data is left exactly as it was (exit code 2). A swap
  keeps the previous files in `data/backups/` (newest 5) and rolls back if it is interrupted. `data/processed/manifest.json` records the
  data version (a hash of the returns and inflation tables), what changed, and when; `/api/defaults` and the About page show it, and the API
  says when newer data is on disk than the running server loaded (restart it to pick the new data up). **What it does not refresh:** inflation
  (MoSPI tables are downloaded by hand into `data/raw/cpi`, then `python scripts/stage1_report.py --offline`), the pre-fund proxy series
  (they only cover months before the funds existed), the life table, the rates in `data/rates.yaml`, and the saved backtest tables in
  `results/stage4` (a refresh does not re-run the backtest). Run it a few days after each month end. The first real run (14 Dec 2026)
  moved the stored prices from 4 to 11 Dec and reproduced the five simulation tables byte for byte, because December is not a complete month yet.
  To schedule it on Windows (not set up by default), from an elevated or normal PowerShell:

  ```powershell
  schtasks /Create /SC MONTHLY /D 5 /ST 09:00 /TN "goalwise data refresh" /TR "cmd /c cd /d C:\path\to\goalwise && python scripts\refresh_data.py >> data\refresh.log 2>&1"
  ```

  Tests: `tests/test_refresh.py` (a faked price service on a scratch copy of the data; failed downloads, shrunken or rewritten history, a
  stopped fund, a jumping month and an interrupted swap all leave the data untouched).

Limits: no tax or fees; monthly money is approximated as earning half of each year's return; one goal only (use the full plan for several).

* **Compare funds**: any fund you look back at can be added (up to 4) to a side-by-side table and overlay chart on the same amounts.
* **Start here page** (`/learn`): "Am I ready to invest?" checklist (emergency fund months, expensive debt, insurance; runs in the browser),
  eight steps to start, the main Indian options with pros and cons (no current rates quoted, since they change), common mistakes, official
  links (SEBI, AMFI, RBI, EPFO, NPS Trust, India Post) and a glossary. Education only; it never names products to buy.

### Decisions page (`/decide`)

* **Education loan** (`src/model/eduloan.py`, `POST /api/decide/education-loan`): EMI, interest that builds up during study and the break,
  total cost, EMI as a share of take-home pay by year (25% comfortable, 40% stretched, above that heavy: common lender rules of thumb),
  a stress table (pay 25% lower, rate 2 points higher, both), the effect of paying extra each month (loan prepayment: months and interest
  saved) and a rough Section 80E tax saving (old regime, interest only, 8 years). A plain calculation, no simulation. A "What would make it fit?" block
  works backwards from the 25% and 40% lines: the largest loan, the lowest starting pay and the shortest repayment term that fit (the EMI is
  proportional to the amount borrowed, so the first two are exact), a table of repayment terms against EMI and interest, and what paying the interest
  while studying does to the EMI and to the cash needed before repayment starts.
* **Prepay or invest** (`src/model/prepayvsinvest.py`, `POST /api/decide/prepay-vs-invest`): spare money each month goes either to the loan or to
  an investment mix. Both choices spend the same cash every month (the EMI plus the spare amount) and are compared on net worth when the loan's
  term would have ended, in today's money, on the same 4,000 futures. Prepaying clears the loan early and then invests the freed cash; investing
  keeps the loan to term. The output is how often investing finishes ahead, by how much it wins and loses, and the worst-tenth gap, with a plain
  verdict (investing at 65% or more, prepaying at 35% or less, otherwise "too close to call"). Tax on gains is one flat rate charged at the end;
  tax benefits on loan interest, floating rates and prepayment fees are left out and stated. On the blended view, for a 15-year loan with Rs 10,000
  a month spare and 12.5% tax on gains: at a 7% loan rate investing finishes ahead in about 70% of futures with a balanced or growth mix; at 8.75%
  it is near even (46% balanced, 57% growth); at 11% it falls to 15% (balanced) or 37% (growth); at 14% it is 2% to 15% for balanced and growth, 25% all equity.
  With a debt-only mix investing wins in 15% of futures at a 7% loan and in none from 8.75% up. A test checks that the two choices end exactly level when the mix earns the loan rate.
* **Lump sum or SIP** (`src/model/lumpvssip.py`, `POST /api/decide/lump-vs-sip`): the same sum invested all at once or moved in over 3, 6, 12 or 24
  months (the rest waits in a debt fund), simulated month by month on the same 4,000 futures. Shows how often the lump sum finishes ahead, by how
  much it wins or loses, and the chance of being below the starting amount after a year. With the blended return view the lump sum finishes ahead in
  roughly 57-66% of futures, rising with the length of the SIP. The page leads with a plain verdict (lump sum at 60% or more, SIP at 40% or less, otherwise
  "too close to call") and puts the price of staggering next to what it buys. A trade-off, so the verdict says how close it is.
* **Real-terms loss chance in the Quick check (corrected).** "Chance of ending below what you put in after inflation" used to compare the
  final value in today's money with the plain rupees paid in, which overstated the risk (78% for Rs 10,000 a month over 15 years, balanced mix).
  It now deflates what was put in as well, path by path, and the chart's "money put in" line is in today's money; the figure for that example is 10%.
  A test pins it: debt that earns exactly the inflation rate ends level with what was put in. Found by walking the pages as a first-time user.
* **Costs, tax and PPF/FD in the Quick check**: yearly fund cost (default 0.5%), tax on gains when cashing out (none, the post-July-2024 equity-fund rule of
  12.5% above Rs 1.25 lakh, or a flat rate) and a guaranteed-rate option (PPF/FD) at a rate the user enters (default 7.1%, the PPF rate for Oct-Dec 2026). The
  monthly amount needed for 50/75/90% confidence stays exact with tax, because wealth after tax is increasing and piecewise linear in the amount.
  Tax is applied the same way to every option except the fixed one, which is an approximation (debt and gold funds are taxed differently).

### Taking a result to an adviser

The tool plans and explains; it cannot give personal investment advice, which in India has to come from a SEBI-registered investment adviser.
The Quick check, all three Decisions calculators, the plan results and the Start-here page therefore end with an "adviser card" (`web/components/AdviserCard.tsx`):
a short summary of the result that can be printed or saved as PDF, how to check that someone is registered (ask for the INA number, search it yourself on
sebi.gov.in, match name and validity date, be wary of return promises), and seven questions to ask (how they are paid, why this product, total yearly cost,
what happens in a one-third fall, tax, review and exit). It does not recommend or rank any adviser.

The education-loan check also takes a bank processing fee (0-5% of the loan, paid up front). It is added to the interest as "interest plus fee" and is not
financed into the loan or part of the EMI. The loan rate is assumed constant; it does not model floating-rate paths.

### Data and rates: what is current and how it is kept so

- **Simulation data** runs to November 2026 (returns) and October 2026 (inflation); the life table is ORGI SRS 2020-24. These dates are shown on the About page and sent by `GET /api/defaults` (`data_as_of`).
- **Rates and tax rules** the app states or defaults to (PPF, EPF, equity gains tax and exemption, new-regime standard deduction and rebate, the education-loan interest rule, the repo rate) live in one file, `data/rates.yaml`, each with a value, the date it was confirmed, the period it applies to, a source link and how it was confirmed (`official` page, `secondary` news or advice site, or `assumption`). `python scripts/sync_rates.py` copies it into `web/lib/rates.ts` (a test fails if the copy is stale) and prints what needs another look; `--check` exits non-zero when a rate is past its review date (PPF after 31 Dec 2026, EPF after 31 Mar 2027, tax rules after FY 2026-27) or the data is more than four months old.
- **What was and was not verified (9 Dec 2026).** Read on the issuer's own page: the RBI repo rate (6.00%, raised 50 bps on 4 Dec 2026). **Not** readable on the issuer's own page (the Income Tax Department and Budget sites returned 403): the equity gains tax (12.5% above Rs 1.25 lakh), the new-regime standard deduction (Rs 75,000) and rebate (Rs 60,000), the old-regime standard deduction and the 8-year education-loan interest rule. These come from news and tax-advice sites and are marked as such in the app; confirm them with a tax adviser. The PPF (7.1% for Oct-Dec 2026) and EPF (8.25% for 2025-26) rates are also from news reports of the notifications.
- **Section 80E is now Section 129** of the Income-tax Act 2025 (in force from 1 April 2026), with the same 8-year window; the app says so. Other section numbers in the Tax Regime tool (80C, 24(b)) are from the 1961 Act and are renumbered too.
- Changing to the 2020-24 life table raises the e60 of women and of the all-persons table slightly and leaves men's flat (17.5 years in both reports); Stage 4 backtest results were not re-run.

### Optional AI assistant (local model, off by default)

Two helpers that need a local [Ollama](https://ollama.com) server: **Describe your situation** (a few sentences become a draft form
that you review before anything is loaded) and **Explain this in plain words** (a short summary of a finished plan). The model never
supplies a number the planner uses: every figure it returns must also be in your text, plain code reads the figures small models
got wrong (holdings, saving, retirement age and spending, debts), and a model-written summary is used only if every number in it is
in the results. Otherwise a code-written summary is shown and the page says why.

```
ollama pull qwen3:4b && ollama pull gemma3:4b
$env:GOALWISE_OLLAMA_URL = "http://127.0.0.1:11434"      # without this the assistant is off
python -m uvicorn src.api.main:app --port 8000
```

`GOALWISE_OLLAMA_MODEL` (reads descriptions, default `qwen3:4b`) and `GOALWISE_OLLAMA_EXPLAIN_MODEL` (writes summaries, default
`gemma3:4b`); name only the first and it does both jobs. Honest numbers, from my own 26 test descriptions plus 8 written after
the last fix and run once: `qwen3:4b` read 38 of 38 fields of the unseen cases correctly (a small sample, so "above about 91%", not
"100%"), `gemma3:4b` 36 of 38. A second, larger fresh set of 20 awkward descriptions (written on 14 December 2026 and run once on
unchanged code) is the better estimate: **74 of 84 fields right (88.1%), 1 invented figure, 13 of 20 cases fully right**. The causes
were found and fixed in plain-code readers (double-counted totals, "L" and "hazaar", "retire in N years", decimals ending a
sentence), after which the same set scores 81 of 84 (96.4%), but that figure is no longer unseen; the number check does not catch a sentence that misuses true numbers (one model wrote that a
retirement target "would last about 133% of the average lifespan"); Hindi was tried and removed (0 of 12 kept the goal names).
Needs about 6 GB of memory for the two models, takes about 15 to 20 s per description on CPU, English only, one request at a time, and
is off in the Docker setup unless you point it at your own Ollama. Details, tables and limits: `docs/ai-eval.md`.

### How it compares with other tools

`docs/comparison.md` compares goalwise with Indian calculators (Groww, INDmoney), global planners (Fidelity, ProjectionLab, Boldin, Empower)
and free simulators (FIRECalc, cFIREsim, Portfolio Visualizer), from each vendor's own public pages on 2026-12-09. ET Money and Kuvera could
not be read, so they are marked unverified. It is a feature comparison, not an accuracy test, and it lists where goalwise is weaker as well.

### Testing with real people and expert review

What has been checked so far is the author's and an AI assistant's walkthroughs of the pages, which found one wrong figure (the real-terms
loss chance in the Quick check) and several unclear labels. It is not user testing. `docs/user-test-kit.md` has the plan for the checks
that are still owed: five observed sessions (tasks, probes, a note sheet, a severity scale) and a one-hour expert review (a table of the
specific rules and claims to confirm, with the file each lives in), and how to report them without overclaiming.

Every result page ends with a "Was this result clear?" box (`web/components/FeedbackPrompt.tsx`, `POST /api/feedback`). It sends the page,
"clear: yes / partly / no", "would act: yes / maybe / no" and an optional comment of up to 500 characters. It does not send the numbers
entered or any address, and each answer is one line appended to `results/feedback.jsonl` (the file stops growing at 2 MB).
`python scripts/summarise_feedback.py` prints counts per page and the comments. With a handful of answers these are problems to look at,
not statistics.

### Debt proxy check against the real G-sec yield

`python scripts/check_debt_proxy.py` fetches India's 10-year yield from FRED (monthly, Dec 2011 onward; the only free automatic source) and compares two
models with the real ICICI short-term debt fund over 179 months (Dec 2011 - Oct 2026):

| model | mean a year | volatility a year | correlation with the fund |
|---|---|---|---|
| real debt fund | 7.47% | 1.77% | 1.00 |
| G-sec yield model (duration 1.58) | 7.46% | 0.99% | 0.56 |
| carry-only on the overnight rate (what the pre-2006 sample uses) | 7.39% | 0.49% | 0.22 |

The carry-only proxy gets the average return right but only about a quarter of the volatility, which is what `augment_debt_noise` in the config
puts back. The FRED yield is saved as `data/raw/proxies/india_10y_yield_FRED_2011plus.csv` and is deliberately not the file the pipeline reads
(`india_10y_yield.csv`): it starts in 2011, so using it alone would drop the 2000-2011 debt history. The 1997-2011 yield and the CPI-IW series
(Labour Bureau, for pre-2013 sub-index inflation) still have to be downloaded by hand: I found no stable machine-readable address for them (RBI DBIE is an interactive page; the IMF
interface I tried returned an error; the Labour Bureau site was not checked in depth). Put the full history in `india_10y_yield.csv` (date,value) and re-run Stage 1.

## Layout

```
config.yaml            funds, proxies, paths, CPI and life-table settings
src/data/              nav, proxies, cpi, lifetable, annualise, validate, pipeline, refresh
src/model/             goals, decision tree, Pyomo model, reporting (Stage 3)
src/backtest/          engine, policies, parallel runner, metrics (Stage 4)
src/api/               FastAPI service: schemas, scenario context, job store, endpoints, optional local-model assistant (Stage 5)
web/                   Next.js app: plan builder, backtest results, about (Stage 5)
scripts/               stage1_report.py, make_placeholder_lifetable.py, make_notebook.py
notebooks/             01_data_exploration.ipynb (generated; not executed)
tests/                 pytest suite (no network)
results/stage1/        tables and figures from the last report run
```

## Data licensing

Yahoo Finance data comes through the unofficial `yfinance` client and is for personal/research use;
check its terms before redistributing the cached files. MFapi.in, FRED and MoSPI data are free to use
with attribution to the source.
