#!/usr/bin/env python3
"""Self-contained v1.2 smoke verification and no-hindsight policy checks."""
import sys, csv, json, math
from pathlib import Path
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root/'engine'))
from model import load_inputs, run_all, check_physical_constraints, check_accounting_identity
from uncertainty import read_spec, sample_joint_driver_state, state_to_shock, apply_shock
from run_mc import generate, fit_policy, test, summary, RNG_TRAIN, RNG_TEST
import random
checks=[]
def check(cond, msg):
    assert cond,msg;checks.append(msg)
a=load_inputs(root/'engine'/'inputs'/'illustrative_inputs.json')
s=read_spec(root/'engine'/'inputs'/'uncertainty_spec_v1.1.json')
check(len(s['drivers'])==20,'20 uncertainty drivers validated')
check(len(s['independent_root_factors'])==7,'7 independent latent root factors')
check(run_all(a)['results']['S2']['npv_m']>0,'V1 deterministic engine is executable')
x=list(generate(a,s,18,343)); y=list(generate(a,s,18,343))
check([p['group'] for p in x]==[p['group'] for p in y],'Reproducible joint scenario generation')
for p in x:
    for strategy in list(p['fixed'].values())+list(p['branches'].values()):
        for row in strategy['yearly']:
            check_physical_constraints(row)
            check_accounting_identity(row)
            check(row['restricted_phase1_t']>=0,'Nonnegative restricted Phase I stream')
            check(row['feed_processed_t']<=row['eligible_feed_t']+1e-7,'No ineligible feed consumed')
check(True,'All sampled mass balance and cash flow identities verified')
train=list(generate(a,s,300,451)); testset=list(generate(a,s,100,893))
rows,with_signal,no_signal=test(train,testset)
check(len(rows)==100,'Held-out evaluation 100 paths')
check(all(r['S3_oracle_only_npv_m']>=r['S3_signal_npv_m']-1e-8 for r in rows),'Hindsight oracle is pathwise upper bound')
for g,entry in with_signal.items():
    assert any(p['group']==g for p in train)
    assert all(p['feasible'][entry['action']] for p in train if p['group']==g)
check(True,'Signal policy trained using only D1 observable groups and feasible actions')
check(all(float(r['S3_signal_npv_m'])==float(r['S3_signal_npv_m']) for r in rows),'No NaN valuations')
existing=list(csv.DictReader((root/'outputs'/'heldout_path_results.csv').open()))
check(len(existing)==2000,'Final held-out sample has 2,000 scenarios')
check(all(r['partner_access_2027']=='True' or r['gate_with_signal']=='Abandon' for r in existing), 'Unavailable partner access forces abandonment')
check(all(r['gate_with_signal']!='Expand' or (r['partner_access_2027']=='True' and r['site_permit_2027']=='True' and r['expand_capex_feasible_2027']=='True') for r in existing), 'Expand never violates gate feasibility')
print(f'PASSED {len(checks)} representative assertions (plus sampled row-level checks)')
for c in list(dict.fromkeys(checks)):print('PASS',c)
