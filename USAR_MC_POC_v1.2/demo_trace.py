#!/usr/bin/env python3
"""Read-only scenario trace for USAR-DQ-001 v1.2.
Place this file beside run_mc.py, then run `python demo_trace.py --path 1`.
Requires prior standard run (`python run_mc.py --train 5000 --test 2000`).
This is a presentation/verification aid; it does NOT calibrate probability inputs.
"""
import argparse
import csv
import json
from itertools import islice
from pathlib import Path
from run_mc import generate, RNG_TEST
from engine.model import load_inputs
from engine.uncertainty import read_spec

ROOT=Path(__file__).resolve().parent

def fmt(x, n=2):
    return f'{x:,.{n}f}'

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--path',type=int,default=1,help='0-indexed held-out scenario (default: 1)')
    parser.add_argument('--year',type=int,default=2028,help='year to inspect material/financial bridge (default: 2028)')
    args=parser.parse_args()
    if args.path<0 or args.year<2027 or args.year>2036:
        parser.error('Require --path >=0 and --year between 2027 and 2036')
    saved_path=ROOT/'outputs'/'heldout_path_results.csv'
    policy_path=ROOT/'outputs'/'policy.json'
    if not saved_path.exists() or not policy_path.exists():
        parser.error('Run `python run_mc.py --train 5000 --test 2000` first')
    with saved_path.open(encoding='utf-8',newline='') as f:
        saved=next(islice(csv.DictReader(f),args.path,args.path+1),None)
    if saved is None:
        parser.error('Path index exceeds existing held-out results')
    base=load_inputs(ROOT/'engine'/'inputs'/'illustrative_inputs.json')
    spec=read_spec(ROOT/'engine'/'inputs'/'uncertainty_spec_v1.1.json')
    state=next(islice(generate(base,spec,args.path+1,RNG_TEST),args.path,args.path+1))
    policy=json.loads(policy_path.read_text(encoding='utf-8'))
    group=str(state['group'])
    if group not in policy['signal_policy']:
        # In original engine unseen buckets fall back to baseline policy.
        training_bucket=policy['baseline_policy'].get(str(state['known']))
    else:
        training_bucket=policy['signal_policy'][group]
    action=saved['gate_with_signal']
    actual=state['branches'][action]
    assert abs(actual['npv_m']-float(saved['S3_signal_npv_m']))<1e-6,'Saved result differs from reproduced path: rerun full MC.'
    assert state['feasible'][action], 'Chosen policy action violates eligibility'
    print('\nUSAR-DQ-001 v1.2 | END-TO-END SCENARIO TRACE | ILLUSTRATIVE ONLY')
    print(f'Held-out path #{args.path} | Evaluation seed {RNG_TEST}')
    print(f'2027 gate observable group: {group}')
    print('  Partner access: ',state['known'][0], '| Site permit:',state['known'][1], '| Expand capex feasible:',state['known'][2])
    print('  2027 technical and commercial signals:',*state['signals'])
    print('  Selected gate action:',action)
    if training_bucket:
        print('  Policy fit from independent training sample:',training_bucket['count'],'paths')
        for k,v in training_bucket['means'].items():
            feas='feasible' if state['feasible'][k] else 'INFEASIBLE'
            print(f'    {k:7s}: estimated forward PV at gate ${v:,.2f}M ({feas})')
    print('\nRealized path drivers (unknown at 2027 unless separately observed):')
    for key in ('RECOVERY_OWN','OWN_DELAY','PARTNER_DELAY','COMPETITOR_ENTRY','COMPETITOR_YEAR','PREMIUM_USDKG'):
        print(f'  {key:20s}: {state["drivers"].get(key,"n/a")}' if key in state['drivers'] else f'  {key:20s}: not included in compact trace')
    print('\nPathwise outcomes applying the identical scenario to each strategy:')
    for s in ('S0','S1','S2'):
        val=state['fixed'][s]
        print(f'  {s:10s}: NPV ${val["npv_m"]:>8.2f}M | qualified sales {val["total_sales_t"]:>7.1f} t | peak funding ${val["peak_funding_need_m"]:>7.2f}M')
    for s in ('Expand','Hold','Abandon'):
        val=state['branches'][s]
        feas='feasible' if state['feasible'][s] else 'INFEASIBLE at gate'
        print(f'  S3 {s:7s}: NPV ${val["npv_m"]:>8.2f}M | {feas}')
    print('  S3 selected  : NPV $'+fmt(actual['npv_m'])+'M')
    print(f'\nYEAR {args.year} | S3/{action}: PHYSICAL AND FINANCIAL BRIDGE')
    a=next(r for r in actual['yearly'] if r['year']==args.year)
    physical=('restricted_phase1_t','third_party_eligible_t','affiliate_eligible_t','eligible_feed_t','effective_input_capacity_t','feed_processed_t','recovered_oxide_t','qualified_sales_t','qualified_demand_t')
    for k in physical:print(f'  {k:33s} {fmt(a[k]):>12s} t')
    financial=('realized_price_per_kg','revenue_m','third_party_feed_cost_m','affiliate_opportunity_cost_m','processing_cost_m','delivery_cost_m','fixed_route_cost_m','reservation_fee_m','qualification_cost_m','other_cash_cost_m','ebitda_m','cash_tax_m','capex_m','change_in_working_capital_m','net_salvage_m','residual_value_m','total_fcf_m','pv_fcf_m')
    for k in financial:print(f'  {k:33s} {fmt(a[k]):>12s}'+(' $/kg' if k=='realized_price_per_kg' else ' $M'))
    print('\nInvariants:')
    print('  processed <= eligible feed?',a['feed_processed_t']<=a['eligible_feed_t']+1e-8)
    print('  processed <= effective capacity?',a['feed_processed_t']<=a['effective_input_capacity_t']+1e-8)
    print('  qualified sales <= recovered oxide?',a['qualified_sales_t']<=a['recovered_oxide_t']+1e-8)
    print('  Qualified sales <= demand?',a['qualified_sales_t']<=a['qualified_demand_t']+1e-8)
    print('  Phase I offtake encumbrance excluded from eligible feed: verified structurally in engine/model.py')
    print('\nThis utility only reads original model inputs and saved policy/paths; it writes no files.\n')

if __name__=='__main__': main()
