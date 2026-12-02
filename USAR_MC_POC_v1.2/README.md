# USAR-DQ-001: Conditional Strategy / Monte Carlo Proof of Principle — v1.2

**Date:** November 17, 2026. **Status:** Demonstration, not forecast or valuation advice.

This package extends the already validated deterministic v1.0 and illustrative uncertainty v1.1 models without probability calibration. It is intended for an **employment application Decision Quality case study** demonstrating material-flow integrity, joint risk propagation, common-random-number comparison, a 2027 information gate, and coherent executive output.

## Reproduce

Requires Python 3.10+ standard library for calculations. Optional `matplotlib` was used only to make `outputs/strategy_comparison.png`, which is already included.

From the package root:

```bash
python run_mc.py --train 5000 --test 2000
python verify_poc.py
```

Training seed `2026111701`; held-out evaluation seed `2026111702`. Runtime depends on local CPU.

Expected outputs:

- `outputs/executive_strategy_summary.csv`: mean NPV, 5th/50th/95th outcome percentiles, negative-NPV frequency, funding and delivery metrics
- `outputs/heldout_path_results.csv`: each paired draw, feasibility flags, gate choice, NPV and output metrics for all strategies
- `outputs/policy.json`: 2027 stage-gate action by *observable* signals and known constraints, with conditional expected future PV estimates from training scenarios
- `outputs/value_of_information_demo.json`: signal-vs-no-signal mean benefit and hindsight diagnostic
- `outputs/run_metadata.json`, `outputs/run_log.txt`, `outputs/validation_log.txt`, `outputs/inherited_tests.log`
- `outputs/strategy_comparison.png`: executive graphic
- `EXECUTIVE_BRIEF.md`: application-quality executive explanation and limitations

## Decisions and risk

- S0 Defer: no incremental cash flow
- S1 Own now: capital committed up front; **new v1.2 failure assumption** sets owned output and terminal residual to zero if 2027 site authorization fails, while committed spending remains exposed
- S2 Partner/reserve: assumes access can fail and reserved capacity can be lost
- S3 Hybrid: Q4 2027 Expand/Hold/Abandon; S3 policy fitted using independent training scenarios and observable information only

The simulated factor state has 20 marginals sharing 7 latent risk factors, plus event-year schedule effects. **Annual financial trajectories arise from fixed path-level drivers plus commissioning and competitor-entry dates.** This intentionally does *not* claim a fully dynamic annual stochastic process. A later advanced model could add annual innovations and learning updates; not needed for the current application proof of principle.

## Policy information boundary

At the 2027 gate, the demonstration assumes observable: (i) partner access status, (ii) site permission, (iii) whether available vendor pricing is within the expansion capex limit, and (iv) noisy binary technical/commercial signals. The signals are generated using shared risk roots with independent noise. **They are not 2028–2036 outcomes**. The policy chooses an action using average forward PV from separate training paths conditioned on the observed signal category; a completely different held-out sample evaluates the strategy.

The reported value of information is **incremental value from the two additional noisy signals**, given other gate feasibility information is already available. It omits research/pilot costs beyond existing model expenses and is an illustrative scenario-model EVSI approximation, not empirical EVSI.

The oracle policy may use realized forward PV and is intentionally labeled **hindsight-only unattainable upper bound**.

## Hard model boundaries

- Excludes Serra Verde Phase I offtake-encumbered stream from unrestricted inputs; legal/product rights remain separate from nominal physical production. Actual offtake price recovery formulas do not enter NPV.
- Single homogeneous normalized oxide-equivalent stream, not a detailed chemical specification / multi-element or product-specific ledger.
- Illustrative probability distributions, costs, premiums, commissioning and approval processes are not calibrated to USAR project data.
- No financing/covenant, inventory, customer-specific acceptance, real legal gate or tax-jurisdiction model.
- S1 site failure represents *one plausible downside assumption*, not a signed obligation.
- Scenarios are shared across strategy alternatives and use the same realizations for paired comparison.
- All dollar results are USD millions, in real 2026 dollars, discounted to December 31, 2026.

## Verification

`verify_poc.py` passes its checks for common scenario sampling, deterministic reproducibility, financial/mass invariants, feasibility, held-out validation and hindsight bounds. The 47 original v1.0/v1.1 regression tests also pass (see `outputs/inherited_tests.log`). Sensitivity to synthetic probability assumptions is much larger than numerical Monte Carlo sampling error.

## Evidence classification

- **F / O:** Public disclosures on existing USAR asset and material-flow / offtake restrictions (external source evidence to be separately cited in case study)
- **T:** Management announced project targets, which should not become model outputs by default
- **A:** Every illustrative project-level economic and stochastic numerical input, including assumed signal reliability and permit visibility
- **H:** Strategy preference and bottleneck hypotheses tested by this hypothetical model

**Model evidence is internally verified, not externally calibrated.** This distinction should be explicitly stated on the application brief and in interviews.
