# StrategicDecisionCaseStudy

## USAR strategic decision case study

Paul Carr · Decision Quality · Monte Carlo demonstration v1.2

How should USA Rare Earth secure processing capacity under uncertain feedstock availability? The model compares strategies on shared simulated paths and evaluates a conditional decision using information available in 2027.

This independent demonstration uses synthetic project economics and probabilities. Results illustrate decision methods and do not represent company forecasts or investment advice.

## Read the analysis

- [Executive brief](docs/USAR_Executive_Brief_v1.2.pdf)
- [Executive Decision Quality case study](docs/USAR_Executive_DQ_Case_Study_2026-11-19.pdf)
- [Feedstock supplement](docs/USAR_Executive_Brief_Feedstock_Supplement.pdf)
- [Tornado and escalation sensitivity](docs/USAR_Tornado_and_Escalation_Sensitivity.pdf)

## Reproduce the comparison

Use Python 3.10 or newer. Run in a working copy because the simulation writes to outputs.

```sh
cd USAR_MC_POC_v1.2
python -m unittest discover -s engine/tests
python run_mc.py --train 5000 --test 2000
python verify_poc.py
python demo_trace.py
```

See the [model documentation](USAR_MC_POC_v1.2/README.md), [walkthrough](USAR_MC_POC_v1.2/END_TO_END_DEMO_GUIDE.md) and [strategy results](USAR_MC_POC_v1.2/outputs/executive_strategy_summary.csv).
