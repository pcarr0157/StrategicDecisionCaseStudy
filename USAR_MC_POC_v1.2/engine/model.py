#!/usr/bin/env python3
"""USAR-DQ-001 deterministic model, v1.0 — STANDARD LIBRARY ONLY.

Illustrative project economics; NOT a representation of USAR management forecasts.
The Serra Verde Phase I product stream is contract-encumbered and EXCLUDED.
All financial amounts are USD millions, real 2026 dollars, except explicit $/t or $/kg.
Annual year-end cash flow; discount from 2026-12-31; terminal proceeds separate.
"""
from __future__ import annotations

import argparse
import copy
import csv
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
INPUT_DEFAULT = ROOT / 'inputs' / 'illustrative_inputs.json'
FIELDS = [
    'year', 'strategy', 'branch', 'restricted_phase1_t', 'third_party_eligible_t',
    'affiliate_eligible_t', 'eligible_feed_t', 'consumed_third_party_t',
    'consumed_affiliate_t', 'feed_processed_t', 'recovered_oxide_t',
    'qualified_sales_t', 'qualified_demand_t', 'undelivered_demand_t',
    'installed_input_capacity_tpa', 'effective_input_capacity_t',
    'realized_price_per_kg', 'revenue_m', 'third_party_feed_cost_m',
    'affiliate_opportunity_cost_m', 'processing_cost_m', 'delivery_cost_m',
    'fixed_route_cost_m', 'reservation_fee_m', 'qualification_cost_m',
    'other_cash_cost_m', 'ebitda_m', 'capex_m', 'tax_depreciation_m',
    'taxable_pre_nol_m', 'nol_open_m', 'nol_close_m', 'cash_tax_m',
    'working_capital_close_m', 'change_in_working_capital_m',
    'net_salvage_m', 'fcff_before_residual_m', 'residual_value_m',
    'total_fcf_m', 'discount_factor', 'pv_fcf_m', 'routes_detail_json',
]


def load_inputs(path: Path = INPUT_DEFAULT) -> dict:
    data = json.loads(Path(path).read_text(encoding='utf-8'))
    validate_inputs(data)
    return data


def validate_inputs(a: dict) -> None:
    yrs = list(range(a['start_year'], a['end_year'] + 1))
    if a['start_year'] != a['base_year'] + 1 or a['gate_year'] != a['start_year']:
        raise ValueError('base, start and gate years must retain v1.0 conventions')
    if set(map(int, a['market'])) != set(yrs):
        raise ValueError('Market row required for every modeled year')
    if not (0 <= a['discount_rate_real'] < 1 and 0 <= a['cash_tax_rate'] <= 1):
        raise ValueError('Invalid discount/tax rate')
    if not (0 <= a['working_capital_pct_revenue'] <= 1):
        raise ValueError('Invalid NWC percentage')
    if a['tax_depreciation_life_years'] < 1:
        raise ValueError('Depreciation life must be positive')
    for y, m in a['market'].items():
        for key, val in m.items():
            if val < 0:
                raise ValueError(f'{y} {key} negative')
            if key.endswith('_fraction') and not (0 <= val <= 1):
                raise ValueError(f'{y} {key} outside [0,1]')
    if set(a['strategies']) != {'S0', 'S1', 'S2', 'S3'}:
        raise ValueError('Four alternatives S0/S1/S2/S3 required')
    for code in ('S0', 'S1', 'S2'):
        validate_strategy(a['strategies'][code], a)
    s3 = a['strategies']['S3']
    if set(s3['branches']) != {'Expand', 'Hold', 'Abandon'}:
        raise ValueError('S3 must include Expand/Hold/Abandon')
    for code, branch in s3['branches'].items():
        combo = compile_strategy(a, 'S3', code)
        validate_strategy(combo, a)
        if any(int(y) <= a['gate_year'] for y in branch.get('capex_m', {})):
            raise ValueError('Gate branch may not alter pre-gate CAPEX')


def validate_strategy(s: dict, a: dict) -> None:
    years = set(range(a['start_year'], a['end_year'] + 1))
    for field in ('capex_m', 'qualification_m', 'other_cash_cost_m', 'net_salvage_m'):
        for y, v in s.get(field, {}).items():
            if int(y) not in years or v < 0:
                raise ValueError(f'invalid {field}: {y} {v}')
    for year, service in s.get('capex_service_year', {}).items():
        if year not in s.get('capex_m', {}) or service < int(year):
            raise ValueError('CAPEX must have a service date no earlier than expenditure')
    for r in s.get('routes', []):
        if not (a['start_year'] <= r['start_year'] <= r['end_year'] <= a['end_year']):
            raise ValueError('Route dates outside horizon')
        for f in ('recovery_fraction', 'qualified_acceptance_fraction'):
            if not (0 <= r[f] <= 1):
                raise ValueError(f'invalid {f}')
        if not r['utilization_by_operating_year']:
            raise ValueError('Missing utilization schedule')
        if any(not (0 <= u <= 1) for u in r['utilization_by_operating_year']):
            raise ValueError('Utilization must be fraction 0..1')
        for f in ('capacity_input_tpa', 'variable_cost_per_input_t',
                  'fixed_operating_cost_m_per_year', 'reservation_fee_m_per_year'):
            if r[f] < 0:
                raise ValueError(f'Invalid {f}')
    if s['residual_value_2036_m'] < 0:
        raise ValueError('Negative residual value')


def compile_strategy(a: dict, code: str, branch: str = '') -> dict:
    orig = a['strategies'][code]
    if code != 'S3':
        if branch:
            raise ValueError('Only S3 takes a branch')
        return copy.deepcopy(orig)
    if branch not in ('Expand', 'Hold', 'Abandon'):
        raise ValueError('Invalid S3 branch')
    b = copy.deepcopy(orig['branches'][branch])
    b['name'] = f"{orig['name']} / {branch}"
    for k in ('capex_m', 'capex_service_year', 'qualification_m'):
        common = orig['common_capex_service_year'] if k == 'capex_service_year' else (
            orig['common_capex_m'] if k == 'capex_m' else orig['common_qualification_m'])
        for year, val in common.items():
            if year in b[k]:
                raise ValueError('Common/gate cash flow collision')
            b[k][year] = val
    return b


def annual_depreciation(s: dict, a: dict, year: int) -> float:
    life = a['tax_depreciation_life_years']
    dep = 0.0
    for spent_year, amount in s['capex_m'].items():
        service_year = s['capex_service_year'][spent_year]
        if service_year <= year < service_year + life:
            dep += amount / life
    return dep


def route_capacity(route: dict, year: int) -> tuple[float, float]:
    if not (route['start_year'] <= year <= route['end_year']):
        return 0.0, 0.0
    age = year - route['start_year']
    utilizations = route['utilization_by_operating_year']
    u = utilizations[min(age, len(utilizations) - 1)]
    return route['capacity_input_tpa'], route['capacity_input_tpa'] * u


def permitted_supply(m: dict) -> dict:
    """Contractual rights and spec adjustment; Phase I is expressly excluded.

    Key legal assumption: Phase I SIIE-bound production cannot be diverted into
    incremental UNRESTRICTED project sales, absent separately verified terms.
    Model has no input that can count it as unrestricted supply.
    """
    third = m['third_party_gross_t'] * m['third_party_rights_fraction'] * m['third_party_spec_fraction']
    affiliate = (m['affiliate_unencumbered_gross_t'] * m['affiliate_rights_fraction']
                 * m['affiliate_spec_fraction'])
    return {'third_party': third, 'affiliate': affiliate,
            'restricted_phase1': m['restricted_phase1_t'], 'total': third + affiliate}


def route_allocations(m: dict, routes: list, year: int, supply: dict) -> list[dict]:
    """Select lowest direct processing cost per delivered tonne first.

    Feeds are a single homogenous normalised oxide-equivalent proxy. Qualified
    sales planning prevents producing excess inventory; inventory not modeled.
    """
    available_feed = supply['total']
    remaining_demand = m['qualified_demand_t']
    alloc = []
    active = [(r, *route_capacity(r, year)) for r in routes]
    active = [(r, nameplate, effective) for r, nameplate, effective in active if nameplate > 0]
    active.sort(key=lambda item: item[0]['variable_cost_per_input_t'] /
                max(item[0]['recovery_fraction'] * item[0]['qualified_acceptance_fraction'], 1e-12))
    for r, nameplate, effective in active:
        q_per_input = r['recovery_fraction'] * r['qualified_acceptance_fraction']
        limit_demand_input = remaining_demand / q_per_input if q_per_input > 0 else 0.0
        processed = max(0.0, min(available_feed, effective, limit_demand_input))
        output = processed * r['recovery_fraction']
        sales = output * r['qualified_acceptance_fraction']
        alloc.append({'route': r['id'], 'processed_t': processed, 'recovered_t': output,
                      'qualified_sales_t': sales, 'available_input_capacity_t': effective,
                      'installed_input_capacity_tpa': nameplate,
                      'processing_m': processed * r['variable_cost_per_input_t'] / 1e6,
                      'fixed_m': r['fixed_operating_cost_m_per_year'],
                      'reserve_m': r['reservation_fee_m_per_year']})
        available_feed = max(0.0, available_feed - processed)
        remaining_demand = max(0.0, remaining_demand - sales)
    return alloc


def allocate_feed_cost(m: dict, supply: dict, processed_t: float) -> dict:
    """Lowest economic-cost feed allocated first (affiliate opportunity cost).

    Affiliate price is FOREGONE net Group cash contribution of sale externally,
    not an internal transfer price; third-party price is incremental cash paid.
    """
    pools = [
        ('third_party', supply['third_party'], m['third_party_feed_cost_per_t']),
        ('affiliate', supply['affiliate'], m['affiliate_foregone_external_contribution_per_t']),
    ]
    pools.sort(key=lambda p: p[2])
    used = {'third_party': 0.0, 'affiliate': 0.0}
    remainder = processed_t
    for source, accessible, _ in pools:
        qty = min(remainder, accessible)
        used[source] = qty
        remainder -= qty
    if remainder > 1e-7:
        raise ArithmeticError('Allocated more feed than eligible')
    return {'third_party_t': used['third_party'], 'affiliate_t': used['affiliate'],
            'third_party_cost_m': used['third_party'] * m['third_party_feed_cost_per_t'] / 1e6,
            'affiliate_opportunity_cost_m': used['affiliate'] * m['affiliate_foregone_external_contribution_per_t'] / 1e6}


def evaluate(a: dict, code: str, branch: str = '') -> dict:
    s = compile_strategy(a, code, branch)
    yearly = []
    prior_nol = 0.0
    prior_nwc = 0.0
    cumulative_fcf = 0.0
    max_funding = 0.0
    for year in range(a['start_year'], a['end_year'] + 1):
        m = a['market'][str(year)]
        supply = permitted_supply(m)
        route_details = route_allocations(m, s['routes'], year, supply)
        feed_t = sum(z['processed_t'] for z in route_details)
        recovered_t = sum(z['recovered_t'] for z in route_details)
        q_sales = sum(z['qualified_sales_t'] for z in route_details)
        feed = allocate_feed_cost(m, supply, feed_t)
        p_kg = m['base_price_per_kg'] + m['non_china_premium_per_kg']
        revenue_m = q_sales * 1000 * p_kg / 1e6
        process_m = sum(z['processing_m'] for z in route_details)
        fixed_m = sum(z['fixed_m'] for z in route_details)
        reserve_m = sum(z['reserve_m'] for z in route_details)
        delivery_m = q_sales * m['delivery_cost_per_sale_t'] / 1e6
        qualification_m = s.get('qualification_m', {}).get(str(year), 0.0)
        other_cost_m = s.get('other_cash_cost_m', {}).get(str(year), 0.0)
        capex_m = s.get('capex_m', {}).get(str(year), 0.0)
        salvage_m = s.get('net_salvage_m', {}).get(str(year), 0.0)
        depreciation_m = annual_depreciation(s, a, year)
        ebitda_m = (revenue_m - feed['third_party_cost_m'] - feed['affiliate_opportunity_cost_m']
                    - process_m - delivery_m - fixed_m - reserve_m - qualification_m - other_cost_m)
        taxable_pre_nol_m = ebitda_m - depreciation_m
        if taxable_pre_nol_m >= 0:
            taxable_after_nol_m = max(0.0, taxable_pre_nol_m - prior_nol)
            nol_close_m = max(0.0, prior_nol - taxable_pre_nol_m)
        else:
            taxable_after_nol_m = 0.0
            nol_close_m = prior_nol - taxable_pre_nol_m
        tax_m = taxable_after_nol_m * a['cash_tax_rate']
        nwc_close_m = (0.0 if year == a['end_year'] else
                       a['working_capital_pct_revenue'] * revenue_m)
        delta_nwc_m = nwc_close_m - prior_nwc
        fcff_m = ebitda_m - tax_m - capex_m - delta_nwc_m + salvage_m
        residual_m = s['residual_value_2036_m'] if year == a['end_year'] else 0.0
        fcf_m = fcff_m + residual_m
        discount = 1 / (1 + a['discount_rate_real']) ** (year - a['base_year'])
        cumulative_fcf += fcf_m
        max_funding = max(max_funding, -cumulative_fcf)
        row = dict(year=year, strategy=code, branch=branch or '-',
                   restricted_phase1_t=supply['restricted_phase1'],
                   third_party_eligible_t=supply['third_party'],
                   affiliate_eligible_t=supply['affiliate'],
                   eligible_feed_t=supply['total'],
                   consumed_third_party_t=feed['third_party_t'],
                   consumed_affiliate_t=feed['affiliate_t'],
                   feed_processed_t=feed_t, recovered_oxide_t=recovered_t,
                   qualified_sales_t=q_sales, qualified_demand_t=m['qualified_demand_t'],
                   undelivered_demand_t=max(0.0, m['qualified_demand_t'] - q_sales),
                   installed_input_capacity_tpa=sum(z['installed_input_capacity_tpa'] for z in route_details),
                   effective_input_capacity_t=sum(z['available_input_capacity_t'] for z in route_details),
                   realized_price_per_kg=p_kg,
                   revenue_m=revenue_m, third_party_feed_cost_m=feed['third_party_cost_m'],
                   affiliate_opportunity_cost_m=feed['affiliate_opportunity_cost_m'],
                   processing_cost_m=process_m, delivery_cost_m=delivery_m,
                   fixed_route_cost_m=fixed_m, reservation_fee_m=reserve_m,
                   qualification_cost_m=qualification_m, other_cash_cost_m=other_cost_m,
                   ebitda_m=ebitda_m, capex_m=capex_m,
                   tax_depreciation_m=depreciation_m, taxable_pre_nol_m=taxable_pre_nol_m,
                   nol_open_m=prior_nol, nol_close_m=nol_close_m, cash_tax_m=tax_m,
                   working_capital_close_m=nwc_close_m,
                   change_in_working_capital_m=delta_nwc_m, net_salvage_m=salvage_m,
                   fcff_before_residual_m=fcff_m, residual_value_m=residual_m,
                   total_fcf_m=fcf_m, discount_factor=discount, pv_fcf_m=fcf_m * discount,
                   routes_detail_json=json.dumps(route_details, separators=(',', ':')))
        check_accounting_identity(row)
        check_physical_constraints(row)
        yearly.append(row)
        prior_nol = nol_close_m
        prior_nwc = nwc_close_m
    npv_m = sum(row['pv_fcf_m'] for row in yearly)
    first_sale = next((row['year'] for row in yearly if row['qualified_sales_t'] > 1e-8), None)
    first_positive_cum_year = None
    cum = 0.0
    for row in yearly:
        cum += row['total_fcf_m']
        if first_sale is not None and row['year'] >= first_sale and cum >= 0 and first_positive_cum_year is None:
            first_positive_cum_year = row['year']
    terminal_pv = yearly[-1]['residual_value_m'] * yearly[-1]['discount_factor']
    return {'strategy': code, 'branch': branch or '-', 'npv_m': npv_m,
            'pv_terminal_m': terminal_pv, 'pv_operating_project_m': npv_m-terminal_pv,
            'cumulative_fcff_m': sum(r['total_fcf_m'] for r in yearly),
            'total_capex_m': sum(r['capex_m'] for r in yearly),
            'total_sales_t': sum(r['qualified_sales_t'] for r in yearly),
            'peak_funding_need_m': max_funding, 'first_sales_year': first_sale,
            'simple_cash_payback_year': first_positive_cum_year,
            'yearly': yearly}


def check_physical_constraints(row: dict) -> None:
    tol = 1e-7
    if (row['feed_processed_t'] > row['eligible_feed_t'] + tol or
        row['feed_processed_t'] > row['effective_input_capacity_t'] + tol or
        row['qualified_sales_t'] > row['qualified_demand_t'] + tol or
        row['recovered_oxide_t'] > row['feed_processed_t'] + tol or
        row['qualified_sales_t'] > row['recovered_oxide_t'] + tol or
        abs(row['feed_processed_t'] - row['consumed_third_party_t'] - row['consumed_affiliate_t']) > tol):
        raise ArithmeticError(f"Mass/rights/demand violation: {row['strategy']} {row['year']}")
    if row['working_capital_close_m'] < -tol or row['cash_tax_m'] < -tol:
        raise ArithmeticError('Negative NWC or cash tax')


def check_accounting_identity(row: dict) -> None:
    cost_keys = ('third_party_feed_cost_m','affiliate_opportunity_cost_m',
                 'processing_cost_m','delivery_cost_m','fixed_route_cost_m',
                 'reservation_fee_m','qualification_cost_m','other_cash_cost_m')
    ebitda = row['revenue_m'] - sum(row[k] for k in cost_keys)
    fcff = (row['ebitda_m'] - row['cash_tax_m'] - row['capex_m']
            - row['change_in_working_capital_m'] + row['net_salvage_m'])
    if (abs(ebitda-row['ebitda_m']) > 1e-8 or
        abs(fcff-row['fcff_before_residual_m']) > 1e-8 or
        abs(fcff+row['residual_value_m']-row['total_fcf_m']) > 1e-8):
        raise ArithmeticError('Cash-flow bridge fails reconciliation')


def gate_feasible(a: dict, branch: str) -> tuple[bool, str]:
    if branch == 'Abandon':
        return True, 'always available after initial commitment'
    if not a['partner_access_assumed'] or not a['partner_compliance_assumed']:
        return False, 'partner access or compliance unverified'
    if branch == 'Expand':
        if not a['site_permitted_assumed']:
            return False, 'owned site not permitted'
        future_capex = sum(v for year, v in a['strategies']['S3']['branches']['Expand']['capex_m'].items()
                           if int(year) > a['gate_year'])
        if future_capex > a['max_incremental_gate_capex_m']:
            return False, 'remaining capital envelope insufficient'
    return True, 'illustrative assumed feasibility satisfied'


def select_s3_gate(a: dict) -> tuple[str, dict]:
    """Q4-2027 deterministic decision using inputs known/assumed at that date.

    Compare ONLY years 2028 onward; 2027 common costs are sunk and cancel.
    No simulated 2028+ observations or hindsight are used. This is NOT EVSI.
    """
    outcomes = {}
    feasible = []
    for branch in ('Expand', 'Hold', 'Abandon'):
        allowed, reason = gate_feasible(a, branch)
        result = evaluate(a, 'S3', branch)
        future_pv_at_gate_m = sum(r['total_fcf_m'] /
                                  (1 + a['discount_rate_real'])**(r['year'] - a['gate_year'])
                                  for r in result['yearly'] if r['year'] > a['gate_year'])
        outcomes[branch] = {'feasible': allowed, 'feasibility_basis': reason,
                            'future_npv_at_end_2027_m': future_pv_at_gate_m,
                            'whole_project_npv_m': result['npv_m']}
        if allowed:
            feasible.append((future_pv_at_gate_m, branch))
    selected = max(feasible, key=lambda item: item[0])[1]
    return selected, outcomes


def run_all(a: dict) -> dict:
    gate_choice, gate_evaluation = select_s3_gate(a)
    results = {s: evaluate(a, s, gate_choice if s == 'S3' else '')
               for s in ('S0','S1','S2','S3')}
    benchmark = results['S0']['npv_m']
    for result in results.values():
        result['incremental_npv_m'] = result['npv_m'] - benchmark
    return {'model_id': a['model_id'], 'gate_action': gate_choice,
            'gate_evaluation': gate_evaluation, 'results': results}


def contract_diagnostic_floor_share(index_price_kg: float, floor_price_kg: float,
                                    upside_share: float = 0.70) -> float:
    """ISOLATED algebra illustration, not realized Serra Verde basket payment.

    Does not model separation cost, annual escalation, element/payability weights,
    product forms, timing, or individual contract exceptions. Not used in project NPV.
    """
    if floor_price_kg < 0 or index_price_kg < 0 or not 0 <= upside_share <= 1:
        raise ValueError('Invalid floor/index/share')
    return floor_price_kg + upside_share * max(index_price_kg - floor_price_kg, 0)


def sensitivity(a: dict) -> list[dict]:
    cases = [
        ('Base', None),
        ('Eligible feed rights -20%', ('rights', .8)),
        ('Qualified demand -20%', ('demand', .8)),
        ('Non-China premium -$10/kg', ('premium', -10)),
        ('Variable processing cost +20%', ('opex', 1.2)),
        ('Commissioning +1 year', ('delay', 1)),
        ('Qualified acceptance -10 pp', ('acceptance', -.10)),
    ]
    all_cases = []
    for label, shock in cases:
        trial = copy.deepcopy(a)
        if shock:
            metric, v = shock
            if metric in ('rights', 'demand', 'premium'):
                for m in trial['market'].values():
                    if metric == 'rights':
                        m['third_party_rights_fraction'] *= v
                        m['affiliate_rights_fraction'] *= v
                    if metric == 'demand':
                        m['qualified_demand_t'] *= v
                    if metric == 'premium':
                        m['non_china_premium_per_kg'] += v
            else:
                candidates = [trial['strategies']['S1'], trial['strategies']['S2']]
                candidates += list(trial['strategies']['S3']['branches'].values())
                for s in candidates:
                    for route in s['routes']:
                        if metric == 'opex':
                            route['variable_cost_per_input_t'] *= v
                        if metric == 'delay':
                            route['start_year'] += v
                        if metric == 'acceptance':
                            route['qualified_acceptance_fraction'] = max(0, route['qualified_acceptance_fraction'] + v)
                    if metric == 'delay':
                        # Exactly one year, exactly once per asset service schedule.
                        # The pilot remains in-service on its original year.
                        for y, in_service in s.get('capex_service_year', {}).items():
                            if in_service >= 2029:
                                s['capex_service_year'][y] = in_service + v
        validate_inputs(trial)
        out = run_all(trial)
        for s in ('S0','S1','S2','S3'):
            all_cases.append({'shock': label, 'strategy': s, 's3_gate': out['gate_action'],
                              'incremental_npv_m': round(out['results'][s]['incremental_npv_m'], 6)})
    return all_cases


def write_reports(a: dict, out: dict, destination: Path) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    with (destination / 'annual_results.csv').open('w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        for result in out['results'].values():
            writer.writerows(result['yearly'])
    summary_keys = ('strategy','branch','incremental_npv_m','npv_m','pv_terminal_m',
                    'total_capex_m','total_sales_t','peak_funding_need_m',
                    'first_sales_year','simple_cash_payback_year')
    with (destination / 'strategy_summary.csv').open('w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=summary_keys)
        writer.writeheader()
        for result in out['results'].values():
            writer.writerow({k: result[k] for k in summary_keys})
    checks = sensitivity(a)
    with (destination / 'sensitivity.csv').open('w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=('shock','strategy','s3_gate','incremental_npv_m'))
        writer.writeheader()
        writer.writerows(checks)
    # Store small, auditable summary, not full route entries repeated twice.
    compact = {k:v for k,v in out.items() if k != 'results'}
    compact['results'] = {code: {k:v for k,v in r.items() if k != 'yearly'}
                          for code,r in out['results'].items()}
    compact['input_provenance'] = a['status']
    compact['contract_diagnostic_example_not_in_npv'] = {
        'Dy_floor_usd_per_kg': 575,
        'example_index_usd_per_kg': 800,
        'shared_upside_fraction_illustrative': .70,
        'algebra_only_before_separation_cost': contract_diagnostic_floor_share(800, 575)
    }
    (destination / 'results.json').write_text(json.dumps(compact, indent=2), encoding='utf-8')


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--inputs', type=Path, default=INPUT_DEFAULT)
    parser.add_argument('--outdir', type=Path, default=ROOT / 'outputs')
    args = parser.parse_args()
    a = load_inputs(args.inputs)
    res = run_all(a)
    write_reports(a, res, args.outdir)
    print('USAR-DQ-001 deterministic v1.0 — illustrative only')
    print('Q4-2027 S3 gate:', res['gate_action'])
    for key, r in res['results'].items():
        print(f"{key}: ΔNPV ${r['incremental_npv_m']:,.3f}m | "
              f"sales {r['total_sales_t']:,.1f} t | CAPEX ${r['total_capex_m']:,.1f}m | "
              f"peak funding ${r['peak_funding_need_m']:,.2f}m")
    for branch, value in res['gate_evaluation'].items():
        print(f"  Gate {branch}: feasible={value['feasible']}, "
              f"future value at gate=${value['future_npv_at_end_2027_m']:,.3f}m")
    print('Files:', args.outdir)


if __name__ == '__main__':
    main()
