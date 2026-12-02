# USAR-DQ-001 | End-to-end demonstration — companion guide

**Prepared November 17, 2026.** Based on a direct inspection and rerun of the exact `USAR_MC_Proof_of_Principle_v1.2.zip` package. This guide and the optional `demo_trace.py` are presentation aids, not changes to the validated computational engine. All project-level economics and probabilities are synthetic, not USAR forecasts.

## Setup (Windows PowerShell)

Open a terminal in USAR_MC_POC_v1.2. Both run_mc.py and demo_trace.py are included. Use Python 3.10 or newer.

## Live run / verification command card

```powershell
python -m unittest discover -s engine/tests -v
python engine/model.py --outdir outputs/deterministic_recheck
python run_mc.py --train 5000 --test 2000
python verify_poc.py
python demo_trace.py --path 1 --year 2028
python demo_trace.py --path 3 --year 2028
```

Run these from the package root. `demo_trace.py` is the only added companion script; the other commands are part of the unmodified original v1.2 package. The full v1.2 reproduction requires the 2,000 held-out scenarios; do not run `verify_poc.py` after a shortened run unless restoring a full one first.

## Observe and explain

### Stage 1 — Deterministic baseline

`python engine/model.py` recovers: S0 $0.000M, S1 $53.774M, S2 $77.373M, S3 $57.761M; deterministic 2027 gate selects Expand. These are illustrative NPVs, not forecasts. Inspect `outputs/deterministic_recheck/annual_results.csv` to see the annual material and cash-flow bridge and `sensitivity.csv` for one-factor stresses.

### Stage 2 — Joint risk and common scenarios

`run_mc.py` imports `engine/model.py` and `engine/uncertainty.py`; draws 20 input drivers via seven latent factors; creates path-level shocks, delays and entry dates; and evaluates *the same sampled conditions* across S0/S1/S2 plus S3 Expand/Hold/Abandon. Independent seeds split training and evaluation: 2026111701 / 2026111702.

### Stage 3 — Nonanticipative gate

`outputs/policy.json` contains policy tables trained on 5,000 scenarios. The gate sees partner access, site authorization, capex-envelope feasibility and two noisy technical/commercial signals, not later actual annual outcomes. `outputs/heldout_path_results.csv` shows the resulting gate action for each unseen evaluation scenario.

### Stage 4 — Trace scenario 1 (positive signals)

`python demo_trace.py --path 1 --year 2028`:

- Observed gate state: partner available / site allowed / capex feasible / technical + / commercial +.
- Conditional training values at the 2027 gate: Expand $51.63M, Hold $47.23M, Abandon −$0.90M; choose Expand.
- In its realized evaluation path, S1 $55.34M, S2 $54.16M, S3 Expand $56.38M, S3 Hold $30.55M.
- 2028 physical trace (tons, normalized illustrative product): restricted Phase I 2,150.00 (excluded); eligible feed 548.76; processed 259.83; recovered 227.38; qualified sales 202.24.
- 2028 financial trace: revenue $25.72M; EBITDA $5.88M; capex $42.52M; free cash flow −$40.55M.

The gate must be justified using *training-estimated* forward value, not the realized held-out path's outcomes.

### Stage 5 — Trace scenario 3 (partner inaccessible)

`python demo_trace.py --path 3 --year 2028`:

- Partner unavailable; Expand and Hold both infeasible.
- Gate chooses Abandon; this still has a negative $9.96M whole-project NPV because earlier common expenditures have already been incurred.
- In the same path, S1 loses $20.76M and S2 loses $27.61M. The staged gate preserves relative value but does *not* make prior expenditures disappear.

### Stage 6 — Executive comparison

After the full standard run, `outputs/executive_strategy_summary.csv` reports:

| Strategy | Mean NPV ($M) | 5th percentile ($M) | P(NPV negative) |
|---|---:|---:|---:|
| S0 | 0.0 | 0.0 | 0.0% |
| S1 | −5.1 | −124.9 | 47.85% |
| S2 | +38.5 | −27.6 | 16.0% |
| S3 (signal policy) | +22.8 | −10.1 | 18.75% |

`outputs/value_of_information_demo.json` gives +$0.474M simulated mean improvement from noisy additional 2027 signals relative to the baseline gate-information-only policy, and +$2.992M unattainable hindsight gap above the signal policy. These are distinct quantities. The $0.474M is before costs to acquire signals and is not an empirical EVSI estimate.

## What to verify / explain in an interview

- **Rights, material and unit integrity:** `restricted_phase1_t` never enters `eligible_feed_t`; inputs are one synthetic oxide-equivalent stream, not independently tracked chemical elements; process yields differ from contractual price formulas.
- **Engineering / accounting checks:** Processed feed cannot exceed eligible feed or available effective capacity; recovered oxide cannot exceed processed feed; accepted output cannot exceed recovered oxide or demand; EBITDA and free cash flow reconcile each year.
- **Fair comparison:** One shared simulated scenario feeds *all* strategies. Paired differences are more informative than comparing independently generated runs.
- **Time and causality:** Commissioning delays and competitor entry years affect subsequent years. These are path-level shared draws with calendar propagation, not a fully time-varying stochastic state model.
- **No hindsight:** Model chooses gate action using training-set estimates given observable 2027 signals and constraints. Full future path is available only for evaluating out-of-sample choices and constructing a labeled oracle diagnostic.
- **Boundary:** Illustrative model, not a calibrated project feasibility study, contracted quantity forecast, or USAR investment recommendation.

## Important practical cautions

- The existing `outputs/strategy_comparison.png` and `EXECUTIVE_BRIEF.md` are **static included artifacts**. Running `run_mc.py` updates CSV/JSON outputs, but **does not regenerate those two presentation files**. Do not modify inputs and then display stale chart/text as current results.
- `verify_poc.py` is written to check that the existing evaluation CSV has 2,000 rows. Full-run reproduction is the standard readiness test.
- The original package's saved two key CSV outputs were reproduced **byte-for-byte** in a fresh extracted copy using Python 3.13.5. The v1.0/v1.1 regression suite ran 47 tests successfully, and `verify_poc.py` completed all its checks.
- This presentation helper reads package inputs, policy and path data; it does not modify original scripts or write to output files.
