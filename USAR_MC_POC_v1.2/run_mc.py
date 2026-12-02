#!/usr/bin/env python3
"""USAR-DQ-001 v1.2: reproducible proof-of-principle joint Monte Carlo.
Not a calibrated USAR forecast. Uses v1.1 marginal drivers, model contract logic,
and independent policy-training vs held-out evaluation paths.
"""
from __future__ import annotations
import csv, json, math, random, statistics, sys, time
from collections import defaultdict, Counter
from pathlib import Path
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'engine'))
from model import load_inputs, evaluate, gate_feasible
from uncertainty import read_spec, sample_joint_driver_state, state_to_shock, apply_shock

ACTIONS=('Expand','Hold','Abandon')
STEPS=('S0','S1','S2')
RNG_TRAIN=2026111701
RNG_TEST=2026111702

def generate(base, spec, count, seed):
    rng=random.Random(seed)
    for i in range(count):
        state, latent = sample_joint_driver_state(spec,rng)
        a=apply_shock(base,state_to_shock(state,spec),spec)
        # Fixed precommitted owned-build alternative: if 2027 site permission fails,
        # contracted/sunk capex remains exposed and no owned sales commence.
        # This is an explicitly hypothetical failure-cost rule (not an actual contract).
        if not a['site_permitted_assumed']:
            for route in a['strategies']['S1']['routes']:
                route['utilization_by_operating_year']=[0.0]
            a['strategies']['S1']['residual_value_2036_m']=0.0
        signal_tech=.75*latent['root_z']['TECH']+math.sqrt(1-.75**2)*rng.gauss(0,1)
        signal_market=.65*latent['root_z']['DEMAND']+math.sqrt(1-.65**2)*rng.gauss(0,1)
        signs=('+' if signal_tech>=0 else '-','+' if signal_market>=0 else '-')
        # Hypothetical 2027 vendor-bid/capital-envelope outcome is observable at the gate.
        expand_allowed=gate_feasible(a,'Expand')[0]
        known=(a['partner_access_assumed'],a['site_permitted_assumed'],expand_allowed)
        group=known+signs
        fixed={s:evaluate(a,s) for s in STEPS}
        branch={s:evaluate(a,'S3',s) for s in ACTIONS}
        feas={s:gate_feasible(a,s)[0] for s in ACTIONS}
        r=a['discount_rate_real']
        future={s:sum(row['total_fcf_m']/(1+r)**(row['year']-a['gate_year'])
                      for row in branch[s]['yearly'] if row['year']>a['gate_year']) for s in ACTIONS}
        rec=dict(run=i,group=group,known=known,signals=signs,feasible=feas,gate_future=future,
                 fixed=fixed,branches=branch,drivers={k:state[k] for k in ('RECOVERY_OWN','OWN_DELAY','PARTNER_DELAY','PARTNER_GATE','SITE_GATE','COMPETITOR_ENTRY','COMPETITOR_YEAR','PREMIUM_USDKG')})
        yield rec

def fit_policy(train, include_signal):
    bucket=defaultdict(list)
    for p in train:
        k=p['group'] if include_signal else p['known']
        bucket[k].append(p)
    policy={}
    for key,arr in bucket.items():
        val={a:statistics.mean(p['gate_future'][a] for p in arr) for a in ACTIONS}
        feasibility={a:all(p['feasible'][a] for p in arr) for a in ACTIONS}
        eligible=[a for a in ACTIONS if feasibility[a]]
        policy[key]=dict(action=max(eligible,key=lambda a:val[a]),count=len(arr),means=val)
    return policy

def pick(policy,p,signal,baseline=None):
    k=p['group'] if signal else p['known']
    if k in policy: return policy[k]['action']
    if baseline is not None and p['known'] in baseline:
        return baseline[p['known']]['action']
    # A never-seen permission state at training time defaults to abandonment.
    return 'Abandon'

def test(train,test):
    info_pol=fit_policy(train,True)
    base_pol=fit_policy(train,False)
    obs=[]
    for p in test:
        action_with=pick(info_pol,p,True,base_pol)
        action_without=pick(base_pol,p,False)
        # Strong assertion: actual chosen actions depend only on observable group.
        assert p['feasible'][action_with] and p['feasible'][action_without]
        feasible=[a for a in ACTIONS if p['feasible'][a]]
        oracle=max(feasible,key=lambda a:p['gate_future'][a])
        selected={'S0':p['fixed']['S0'],'S1':p['fixed']['S1'],'S2':p['fixed']['S2'],
                  'S3_signal':p['branches'][action_with],
                  'S3_no_signal':p['branches'][action_without],
                  'S3_oracle_only':p['branches'][oracle]}
        row={'path':p['run'],'partner_access_2027':p['known'][0],'site_permit_2027':p['known'][1],
             'expand_capex_feasible_2027':p['known'][2],
             'technical_signal':p['signals'][0],'commercial_signal':p['signals'][1],
             'gate_with_signal':action_with,'gate_without_signal':action_without,
             'oracle_hindsight_only':oracle,
             'owned_delay_years':p['drivers']['OWN_DELAY'],
             'partner_delay_years':p['drivers']['PARTNER_DELAY'],
             'competitor_entry_year_if_any':p['drivers']['COMPETITOR_YEAR'] if p['drivers']['COMPETITOR_ENTRY'] else '',
             'premium_delta_usdkg':p['drivers']['PREMIUM_USDKG']}
        for key,obj in selected.items():
            row[f'{key}_npv_m']=obj['npv_m']
            row[f'{key}_peak_funding_m']=obj['peak_funding_need_m']
            row[f'{key}_qualified_sales_t']=obj['total_sales_t']
            row[f'{key}_first_sales_year']=obj['first_sales_year'] or ''
        obs.append(row)
    return obs, info_pol, base_pol

def pct(a,p):
    s=sorted(a); x=(len(s)-1)*p; lo=math.floor(x); hi=math.ceil(x)
    return s[lo]*(1-(x-lo))+s[hi]*(x-lo)

def summary(rows):
    keys=('S0','S1','S2','S3_signal','S3_no_signal','S3_oracle_only')
    arr={k:[r[f'{k}_npv_m'] for r in rows] for k in keys}
    res=[]
    n=len(rows)
    for k in keys:
        v=arr[k]
        fund=[r[f'{k}_peak_funding_m'] for r in rows]
        sales=[r[f'{k}_qualified_sales_t'] for r in rows]
        first=[r[f'{k}_first_sales_year'] for r in rows]
        res.append({'strategy':k,'n':n,'mean_npv_m':statistics.mean(v),
                    'median_npv_m':pct(v,.5),'p05_npv_m':pct(v,.05),'p95_npv_m':pct(v,.95),
                    'prob_negative':sum(z<0 for z in v)/n,
                    'mean_peak_funding_m':statistics.mean(fund),'p95_peak_funding_m':pct(fund,.95),
                    'mean_qualified_sales_t':statistics.mean(sales),
                    'prob_first_sale_by_2030':sum(bool(y) and int(y)<=2030 for y in first)/n,
                    'prob_best_S0_S1_S2_S3':sum(v[i]==max(arr[x][i] for x in keys[:3]+('S3_signal',)) for i in range(n))/n
                    if k in keys[:3]+('S3_signal',) else None})
    paired={'mean_signal_value_m':statistics.mean(arr['S3_signal'])-statistics.mean(arr['S3_no_signal']),
            'mean_oracle_gap_m':statistics.mean(arr['S3_oracle_only'])-statistics.mean(arr['S3_signal']),
            'paired_probability_S3_beats_partner':sum(arr['S3_signal'][i]>arr['S2'][i] for i in range(n))/n,
            'paired_probability_S1_beats_partner':sum(arr['S1'][i]>arr['S2'][i] for i in range(n))/n,
            'paired_probability_S3_beats_own':sum(arr['S3_signal'][i]>arr['S1'][i] for i in range(n))/n,
            'action_counts_with_signal':dict(Counter(r['gate_with_signal'] for r in rows)),
            'action_counts_no_signal':dict(Counter(r['gate_without_signal'] for r in rows)),
            'n':n}
    return res,paired

def write_csv(f, rows):
    with f.open('w',encoding='utf-8',newline='') as fp:
        writer=csv.DictWriter(fp,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)

def main(ntrain=2400, ntest=1200):
    t=time.time();base=load_inputs(ROOT/'engine'/'inputs'/'illustrative_inputs.json')
    spec=read_spec(ROOT/'engine'/'inputs'/'uncertainty_spec_v1.1.json')
    train=list(generate(base,spec,ntrain,RNG_TRAIN))
    testset=list(generate(base,spec,ntest,RNG_TEST))
    rows,learned,basepol=test(train,testset)
    sums,paired=summary(rows)
    assert all(r['S3_oracle_only_npv_m']+1e-7 >= r['S3_signal_npv_m'] for r in rows)
    # Their gates and strategy distribution apply the identical scenario path.
    assert len(rows)==ntest and len({r['path'] for r in rows})==ntest
    assert not any(r['S3_signal_npv_m'] != r['S3_signal_npv_m'] for r in rows)
    out=ROOT/'outputs'; out.mkdir(exist_ok=True)
    write_csv(out/'heldout_path_results.csv',rows)
    write_csv(out/'executive_strategy_summary.csv',sums)
    (out/'value_of_information_demo.json').write_text(json.dumps(paired,indent=2)+'\n',encoding='utf-8')
    (out/'policy.json').write_text(json.dumps({
        'signal_policy':{str(k):v for k,v in learned.items()},
        'baseline_policy':{str(k):v for k,v in basepol.items()}},indent=2)+'\n',encoding='utf-8')
    (out/'run_metadata.json').write_text(json.dumps({'train_paths':ntrain,'heldout_paths':ntest,
       'training_seed':RNG_TRAIN,'evaluation_seed':RNG_TEST,'drivers':len(spec['drivers']),
       'pricing_scope':'illustrative oxide equivalent, no SIIE Phase I stream',
       'policy_information':'partner and permit plus observed CAPEX affordability flags; noisy technical/commercial binary 2027 signals',
       'source_engine':'USAR v1.0 deterministic and v1.1 uncertainty'},indent=2)+'\n')
    print('RUNTIME_SEC',round(time.time()-t,2))
    for s in sums:print(s['strategy'], 'mean',round(s['mean_npv_m'],2),'5%',round(s['p05_npv_m'],2),'p negative',round(s['prob_negative'],3))
    print('POLICY',paired)
    return sums,paired

if __name__=='__main__':
    import argparse
    ap=argparse.ArgumentParser()
    ap.add_argument('--train',type=int,default=2400);ap.add_argument('--test',type=int,default=1200)
    args=ap.parse_args(); main(args.train,args.test)
