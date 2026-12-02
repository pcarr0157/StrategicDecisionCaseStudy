# USAR-DQ-001 | Compressed executive comparison (v1.2)

**Status:** Working proof-of-principle, 17 November 2026. All project-level probability and cost assumptions are synthetic **(A)**; none is a USAR capital budget, management forecast or empirical risk estimate.

## Decision and business context

Select incremental ex-China processing strategy for a single homogeneous oxide-equivalent opportunity: S0 Defer, S1 Own now, S2 Reserve partner capacity or S3 Stage/hybrid with Q4 2027 Expand/Hold/Abandon gate. Value measure: real-2026 incremental consolidated unlevered NPV through 2036. Feasibility considers source rights, product specifications, commissioning, customer acceptance, site, capital and partner access.

**Evidence boundary:** Serra Verde Phase I production covered by US SIIE offtake is separately identified and *excluded from unrestricted project feedstock and revenue.* Actual physical recovery cannot be equated to contract settlement recovery. The synthetic project is not an appraisal of any announced USAR project.

## Method

- Original deterministic engine v1.0 and joint uncertainty-driver specification v1.1 used unchanged except for an *explicit illustrative site-failure exposure treatment* for S1: committed expenditures remain exposed, owned throughput is zero, and no owned terminal residual is assigned if gate permission fails.
- Twenty uncertain drivers share seven common normal risk factors. Each sampled path includes linked recovery, rights, qualified acceptance, delay, competitor market entry, partner access, CAPEX and premium effects. Calendar events alter later annual physical and financial cash flows.
- Each sampled path is applied identically to all strategies and all three potential S3 actions. Monte Carlo uses **5,000 training** and **2,000 independent held-out evaluation** paths with fixed seeds.
- At Q4 2027 the gate may observe partner access, site permit, affordability under a hypothetical firm vendor bid, and two *noisy binary* technical/commercial pilot signals. The signals were constructed as noisy proxies of shared risk factors—not observations of realized future outcomes. Conditional action choice maximizes *estimated future value from training paths*; held-out outcomes are separately evaluated.
- The current model uses path-level shocks and delayed start years with annual cash-flow propagation, **not** a full AR(1)/state-space annual stochastic process, and it does not model inventories or element-specific flow balances.

## Illustrative held-out results

| Strategy | Mean NPV ($M) | 5th percentile ($M) | 95th percentile ($M) | P(NPV<0) | P(earliest sales by 2030) |
|---|---:|---:|---:|---:|---:|
| S0  Defer | 0.0 | 0.0 | 0.0 | 0.0% | 0.0% |
| S1  Own now | -5.1 | -124.9 | 67.0 | 47.9% | 78.1% |
| S2  Partner | 38.5 | -27.6 | 92.9 | 16.0% | 87.3% |
| S3  Stage/hybrid | 22.8 | -10.1 | 59.1 | 18.8% | 87.3% |

S2 Partner ranks first in mean NPV, but it is vulnerable to partner access losses. The S3 conditional policy does not dominate S2 under the illustrative probability assumptions; the simulation deliberately permits this outcome. The S1 build exposes more committed capital to joint delays and site failure.

**Q4 2027 gate actions (2,000 held-out paths):** {'Hold': 1448, 'Expand': 298, 'Abandon': 254}.

**Information-value demonstration:** mean improvement from the noisy technical and commercial gate signals over a policy using only observed gate feasibility = **$0.474M** of initial-date NPV. The normal-approximation simulation-only 95% Monte Carlo uncertainty band for this paired estimate is **[$0.089M, $0.859M]**. This does *not* reflect uncertainty in the assumed probability models or the cost of acquiring signals. It is not a real-world decision EVSI estimate.

A hindsight oracle with full knowledge of future outcomes scores **$2.992M** above the realizable synthetic signal policy; this is a diagnostic upper bound, **not** available decision value. The v1.1 locked-gate stress cases used no such oracle advantage.

**Conditional timing example (not causal estimate):** Across paths with no owned commissioning delay, S1 mean NPV was +$17.6M; with two years of delay it was −$52.4M. Partner mean NPV was +$42.5M and +$30.7M respectively. These groups differ in other correlated drivers, so the contrast is an illustrative joint-risk exposure, not the pure causal effect of delay.

## Decision interpretation

The working explanation is: *Partner capacity can be economically preferable to immediate ownership when its lower capital exposure outweighs access uncertainty; staged commitment can protect downside but is not intrinsically superior.* Pilot and commercial information is valuable only when it changes a feasible gate decision enough to justify its collection cost.

**Immediate limitations:** uncalibrated probabilities, assumed 2027 availability of observed permit/bid/signal information, homogeneous product, no customer-specific contracts, omitted financing restrictions and tax-jurisdiction effects, capital cost stranding assumption for S1, and no validation against realized USAR project operating data. Probability conclusions and dollar outputs must be described as sensitivity demonstrations, not forecasts.

## Executive recommendation (conditional, not management advice)

For the *illustrative* opportunity, S2 provides highest expected monetary value; S3 retains conditional option value but reduces expected monetary return under the base distributions. Before any actual commitment, verify contractual product rights and substitution mechanisms, procurement options, vendor and site readiness, customer acceptance evidence, physical recovery, investment envelopes and timing dependencies. **No actual USA Rare Earth capital recommendation follows from this synthetic comparison.**
