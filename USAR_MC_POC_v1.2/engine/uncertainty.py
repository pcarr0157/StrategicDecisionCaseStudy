#!/usr/bin/env python3
"""USAR-DQ-001 UQ v1.1: auditable *uncertainty specification and stress testing*.

Standard library only. Sampling functions generate illustrative JOINT DRIVER INPUTS,
not a calibrated Monte Carlo valuation or an implementable stage-gate policy.
The Q4-2027 locked-gate stress table observes access/permitting only; future
realizations cannot be passed into the gate decision.
"""
from __future__ import annotations
import copy
import csv
import json
import math
import random
from pathlib import Path
from statistics import NormalDist
from model import load_inputs, evaluate, select_s3_gate, validate_inputs

ROOT = Path(__file__).resolve().parent
SPEC_DEFAULT = ROOT / 'inputs' / 'uncertainty_spec_v1.1.json'
ROOT_NORMAL = NormalDist()


def read_spec(path: Path = SPEC_DEFAULT) -> dict:
    spec = json.loads(Path(path).read_text(encoding='utf-8'))
    validate_spec(spec)
    return spec


def validate_spec(spec: dict) -> None:
    factors = set(spec['independent_root_factors'])
    ids = set()
    for d in spec['drivers']:
        assert d['id'] not in ids, f'duplicate driver id {d["id"]}'
        ids.add(d['id'])
        load = d['latent_loadings']
        if not set(load) <= factors:
            raise ValueError('Undeclared root factor')
        sq = sum(float(v)**2 for v in load.values())
        if sq > 1 + 1e-10:
            raise ValueError(f'Latent driver variance >1: {d["id"]} {sq}')
        par = d['parameters']
        if d['distribution'] == 'triangular':
            if not par['min'] < par['mode'] < par['max']:
                raise ValueError('Invalid triangular support')
        elif d['distribution'] == 'categorical':
            if len(par['values']) != len(par['probabilities']) or not par['values']:
                raise ValueError('Bad categorical arrays')
            if not math.isclose(sum(par['probabilities']),1.,abs_tol=1e-10) or any(p<0 for p in par['probabilities']):
                raise ValueError('Bad category probabilities')
        elif d['distribution'] == 'bernoulli':
            if not 0 <= par['p_true'] <= 1: raise ValueError('Bad Bernoulli p')
        else:
            raise ValueError(f'Unsupported marginal: {d["distribution"]}')
    expected = {'FEED_GROSS','FEED_RIGHTS','FEED_SPEC','RECOVERY_OWN','RECOVERY_PARTNER',
                'ACCEPT_OWN','ACCEPT_PARTNER','OWN_DELAY','PARTNER_DELAY','PREMIUM_USDKG',
                'DEMAND_MULT','COMPETITOR_ENTRY','COMPETITOR_YEAR','PARTNER_GATE','PARTNER_CAP',
                'PARTNER_DISRUPTION','CAPEX_MULT','PARTNER_TOLL_MULT','OWN_UTIL_MULT','SITE_GATE'}
    if ids != expected:
        raise ValueError('Specification and adapter driver IDs differ: '+str(ids.symmetric_difference(expected)))


def latent_correlations(spec: dict) -> tuple[list[str],list[list[float]]]:
    """Guaranteed PSD: L L^T + diagonal independent residual variances."""
    ds = spec['drivers']
    ids = [d['id'] for d in ds]
    m = []
    for i,di in enumerate(ds):
        row=[]
        for j,dj in enumerate(ds):
            v = sum(float(di['latent_loadings'].get(k,0)) * float(dj['latent_loadings'].get(k,0))
                    for k in spec['independent_root_factors'])
            row.append(1. if i==j else v)
        m.append(row)
    return ids,m


def triangular_inverse(u: float, low: float, mode: float, high: float) -> float:
    f=(mode-low)/(high-low)
    if u <= f: return low + math.sqrt(u*(high-low)*(mode-low))
    return high - math.sqrt((1-u)*(high-low)*(high-mode))


def marginal_inverse(d: dict, u: float):
    par=d['parameters']
    u = max(0., min(1., u))
    if d['distribution']=='triangular':
        return triangular_inverse(u, par['min'],par['mode'],par['max'])
    if d['distribution']=='bernoulli':
        return bool(u > 1. - par['p_true'])
    cumulative = 0.
    for v,p in zip(par['values'],par['probabilities']):
        cumulative+=p
        if u < cumulative+1e-12: return v
    return par['values'][-1]


def sample_joint_driver_state(spec: dict, rng:random.Random) -> tuple[dict,dict]:
    """Draw ONE path-level latent state; no annual AR(1) is claimed yet.

    Shared root-factor draws create cross-driver and cross-strategy dependencies.
    Observed transformed-driver Pearson correlations need not equal latent values.
    """
    roots={k:rng.gauss(0.,1.) for k in spec['independent_root_factors']}
    drivers={}
    latent={}
    for d in spec['drivers']:
        l=d['latent_loadings']
        residual_sd=math.sqrt(max(0.,1.-sum(v*v for v in l.values())))
        z=sum(v*roots[k] for k,v in l.items())+residual_sd*rng.gauss(0.,1.)
        latent[d['id']]=z
        drivers[d['id']]=marginal_inverse(d,ROOT_NORMAL.cdf(z))
    return drivers, {'root_z':roots,'driver_z':latent}


def route_records(a:dict):
    for s in (a['strategies']['S1'],a['strategies']['S2']):
        for route in s['routes']:
            yield route
    for branch in a['strategies']['S3']['branches'].values():
        for route in branch['routes']:
            yield route


def route_kind(r:dict) -> str:
    return 'partner' if 'partner' in r['id'] else 'owned'


def clip(x, lo=0.,hi=1.): return max(lo,min(hi,x))


def state_to_shock(state:dict, spec:dict) -> dict:
    return {
     'feed_multiplier':state['FEED_GROSS'], 'rights_multiplier':state['FEED_RIGHTS'],
     'spec_multiplier':state['FEED_SPEC'],
     'owned_recovery_delta':state['RECOVERY_OWN']-.91,
     'partner_recovery_delta':state['RECOVERY_PARTNER']-.88,
     'owned_acceptance_delta':state['ACCEPT_OWN']-.92,
     'partner_acceptance_delta':state['ACCEPT_PARTNER']-.90,
     'owned_delay_years':state['OWN_DELAY'], 'partner_delay_years':state['PARTNER_DELAY'],
     'premium_delta_kg':state['PREMIUM_USDKG'], 'demand_multiplier':state['DEMAND_MULT'],
     'competitor_entry_year':state['COMPETITOR_YEAR'] if state['COMPETITOR_ENTRY'] else None,
     'partner_access_at_gate':state['PARTNER_GATE'],
     'partner_capacity_multiplier':state['PARTNER_CAP'],
     'partner_disruption_year':spec['partner_disruption_impact']['illustrative_year'] if state['PARTNER_DISRUPTION'] else None,
     'capex_multiplier':state['CAPEX_MULT'],'partner_toll_multiplier':state['PARTNER_TOLL_MULT'],
     'owned_util_multiplier':state['OWN_UTIL_MULT'],'site_permitted_at_gate':state['SITE_GATE']
    }


def apply_shock(a:dict, shock:dict, spec:dict) -> dict:
    """Apply coherent structural stress to a COPY of deterministic inputs.

    No contract-encumbered volume is added to eligible feed. Partner fees
    continue after loss of physical output (an explicit hypothetical assumption).
    """
    b=copy.deepcopy(a)
    fm=shock.get('feed_multiplier',1.)
    rm=shock.get('rights_multiplier',1.)
    sm=shock.get('spec_multiplier',1.)
    dm=shock.get('demand_multiplier',1.)
    pm=shock.get('premium_delta_kg',0.)
    comp=shock.get('competitor_entry_year')
    for yr,m in b['market'].items():
        y=int(yr)
        for k in ('third_party_gross_t','affiliate_unencumbered_gross_t'): m[k]*=fm
        for k in ('third_party_rights_fraction','affiliate_rights_fraction'): m[k]=clip(m[k]*rm)
        for k in ('third_party_spec_fraction','affiliate_spec_fraction'): m[k]=clip(m[k]*sm)
        m['qualified_demand_t']*=dm
        m['non_china_premium_per_kg']=max(0.,m['non_china_premium_per_kg']+pm)
        if comp is not None and y>=comp:
            m['qualified_demand_t']*=spec['competing_supply_conditional_impact']['qualified_demand_multiplier_additional']
            m['non_china_premium_per_kg']=max(0.,m['non_china_premium_per_kg']+spec['competing_supply_conditional_impact']['premium_usd_per_kg_additional'])
    b['partner_access_assumed']=shock.get('partner_access_at_gate',b['partner_access_assumed'])
    b['site_permitted_assumed']=shock.get('site_permitted_at_gate',b['site_permitted_assumed'])
    capm=shock.get('capex_multiplier',1.)
    for s in (b['strategies']['S1'],b['strategies']['S2']):
        for y in s['capex_m']: s['capex_m'][y]*=capm
    for y in b['strategies']['S3']['common_capex_m']:
        b['strategies']['S3']['common_capex_m'][y]*=capm
    for branch in b['strategies']['S3']['branches'].values():
        for y in branch['capex_m']: branch['capex_m'][y]*=capm
    own_delay=shock.get('owned_delay_years',0)
    partner_delay=shock.get('partner_delay_years',0)
    if any(int(x)!=x or x<0 or x>2 for x in (own_delay,partner_delay)):
        raise ValueError('Only 0-2 year integer delays supported')
    # Delay depreciation in accordance with shifted in-service dates, not cash capex timing.
    for s in (b['strategies']['S1'], *b['strategies']['S3']['branches'].values()):
        for spent_year, service_year in s.get('capex_service_year',{}).items():
            if service_year>=2029: s['capex_service_year'][spent_year]+=own_delay
    disrupting=shock.get('partner_disruption_year')
    for r in route_records(b):
        kind=route_kind(r)
        if kind=='owned':
            r['recovery_fraction']=clip(r['recovery_fraction']+shock.get('owned_recovery_delta',0.))
            r['qualified_acceptance_fraction']=clip(r['qualified_acceptance_fraction']+shock.get('owned_acceptance_delta',0.))
            r['utilization_by_operating_year']=[clip(x*shock.get('owned_util_multiplier',1.)) for x in r['utilization_by_operating_year']]
            r['start_year']+=own_delay
        else:
            r['recovery_fraction']=clip(r['recovery_fraction']+shock.get('partner_recovery_delta',0.))
            r['qualified_acceptance_fraction']=clip(r['qualified_acceptance_fraction']+shock.get('partner_acceptance_delta',0.))
            r['capacity_input_tpa']*=shock.get('partner_capacity_multiplier',1.)
            r['variable_cost_per_input_t']*=shock.get('partner_toll_multiplier',1.)
            r['start_year']+=partner_delay
            if not b['partner_access_assumed']:
                r['utilization_by_operating_year']=[0.]
            elif disrupting is not None:
                # Convert ramp schedule to explicit yearly profile, then apply service outage.
                old=r['utilization_by_operating_year']
                total_years=r['end_year']-r['start_year']+1
                r['utilization_by_operating_year']=[old[min(i,len(old)-1)] * (spec['partner_disruption_impact']['capacity_multiplier_from_event_year'] if r['start_year']+i>=disrupting else 1.) for i in range(total_years)]
    validate_inputs(b)
    return b


def evaluate_stress(base:dict, shock:dict, spec:dict) -> dict:
    a=apply_shock(base,shock,spec)
    # D1 decision is chosen on known access/site plus baseline forecasts, not
    # realized 2028-2036 state; prevents a perfect-foresight gate in main metrics.
    decision_view=copy.deepcopy(base)
    decision_view['partner_access_assumed']=a['partner_access_assumed']
    decision_view['site_permitted_assumed']=a['site_permitted_assumed']
    locked,_=select_s3_gate(decision_view)
    oracle,_=select_s3_gate(a)  # hindsight upper-bound diagnostic only
    results={code:evaluate(a,code,locked if code=='S3' else '') for code in ('S0','S1','S2','S3')}
    upper=evaluate(a,'S3',oracle)
    return {'locked_gate':locked,'oracle_gate':oracle,
            'oracle_npv_m':upper['npv_m'],
            'optionality_hindsight_gap_m':max(0.,upper['npv_m']-results['S3']['npv_m']),
            'results':results,
            'feasible_S1_site':a['site_permitted_assumed'],
            'feasible_S2_partner':a['partner_access_assumed']}


STRESS_SCENARIOS={
 'Base':{},
 'Supply-quality squeeze':{'feed_multiplier':.78,'spec_multiplier':.94,'rights_multiplier':.90,'owned_recovery_delta':-.06,'partner_recovery_delta':-.04,'owned_acceptance_delta':-.07,'partner_acceptance_delta':-.05},
 'Execution and qualification setback':{'owned_delay_years':2,'partner_delay_years':1,'owned_acceptance_delta':-.12,'partner_acceptance_delta':-.08,'capex_multiplier':1.25,'owned_util_multiplier':.85},
 'Competitor-led market compression':{'competitor_entry_year':2029,'premium_delta_kg':-7.,'demand_multiplier':.90},
 'Scarcity and counterparty stress':{'premium_delta_kg':14.,'feed_multiplier':.84,'partner_capacity_multiplier':.75,'partner_disruption_year':2031},
 'Partner access unavailable at gate':{'partner_access_at_gate':False},
 'Coordinated technical and commercial upside':{'demand_multiplier':1.25,'owned_recovery_delta':.025,'owned_acceptance_delta':.03,'feed_multiplier':1.10,'premium_delta_kg':6.}
}


def write_spec_outputs(dest:Path, base:dict, spec:dict) -> None:
    dest.mkdir(parents=True,exist_ok=True)
    names,corr=latent_correlations(spec)
    with (dest/'latent_correlation_matrix.csv').open('w',newline='') as f:
        w=csv.writer(f); w.writerow(['driver']+names)
        for name, row in zip(names,corr): w.writerow([name]+[f'{v:.6f}' for v in row])
    summary=[]; gate=[]
    for name,shock in STRESS_SCENARIOS.items():
        out=evaluate_stress(base,shock,spec)
        gate.append({'scenario':name,'locked_gate':out['locked_gate'],'oracle_gate_hindsight_only':out['oracle_gate'],
                     'locked_gate_npv_m':out['results']['S3']['npv_m'],
                     'oracle_npv_hindsight_upper_bound_m':out['oracle_npv_m'],
                     'hindsight_gap_not_evsi_m':out['optionality_hindsight_gap_m'],
                     's1_site_feasible':out['feasible_S1_site'],'s2_partner_feasible':out['feasible_S2_partner']})
        for code,r in out['results'].items():
            summary.append({'scenario':name,'strategy':code,'gate_locked_to_D1_information':out['locked_gate'] if code=='S3' else '',
                            'incremental_npv_m':round(r['npv_m']-out['results']['S0']['npv_m'],6),
                            'qualified_sales_t':round(r['total_sales_t'],2),'first_sales_year':r['first_sales_year'] or '',
                            'peak_funding_m':round(r['peak_funding_need_m'],3),
                            'feasibility_caveat':('site permit unavailable' if code=='S1' and not out['feasible_S1_site']
                                                  else 'partner access unavailable' if code=='S2' and not out['feasible_S2_partner'] else '')})
    for file,rows in [('stress_scenario_results.csv',summary),('scenario_gate_audit.csv',gate)]:
        with (dest/file).open('w',newline='') as f:
            w=csv.DictWriter(f,fieldnames=rows[0].keys()); w.writeheader(); w.writerows(rows)
    (dest/'stress_definitions.json').write_text(json.dumps(STRESS_SCENARIOS,indent=2)+'\n',encoding='utf-8')
    print('Wrote',len(summary),'strategy-scenario rows; latent correlation',len(names),'x',len(names))
    for name in STRESS_SCENARIOS:
        group=[r for r in summary if r['scenario']==name]
        print(name, 'locked gate', next(g['locked_gate'] for g in gate if g['scenario']==name),
              'NPV',[(r['strategy'],round(r['incremental_npv_m'],1)) for r in group])


if __name__=='__main__':
    base=load_inputs(); spec=read_spec()
    write_spec_outputs(ROOT/'outputs'/'uncertainty',base,spec)
