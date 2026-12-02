"""Independent arithmetic/constraint tests for illustrative USAR-DQ-001 v1.0."""
import copy
import math
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from model import (allocate_feed_cost, annual_depreciation, check_accounting_identity,
                   check_physical_constraints, compile_strategy, contract_diagnostic_floor_share,
                   evaluate, gate_feasible, load_inputs, permitted_supply, route_capacity,
                   route_allocations, run_all, select_s3_gate, sensitivity,
                   validate_inputs)


class ModelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.a = load_inputs()
        cls.out = run_all(cls.a)

    def test_01_baseline_exactly_zero(self):
        r = self.out['results']['S0']
        self.assertAlmostEqual(r['npv_m'], 0, places=10)
        for row in r['yearly']:
            self.assertEqual(row['qualified_sales_t'], 0)
            self.assertEqual(row['total_fcf_m'], 0)

    def test_02_all_strategies_have_full_years(self):
        for res in self.out['results'].values():
            self.assertEqual([r['year'] for r in res['yearly']], list(range(2027, 2037)))

    def test_03_physical_mass_capacity_and_demand_reconcile(self):
        for res in self.out['results'].values():
            for row in res['yearly']:
                check_physical_constraints(row)
                self.assertGreaterEqual(row['eligible_feed_t'], row['feed_processed_t'] - 1e-9)
                self.assertGreaterEqual(row['recovered_oxide_t'], row['qualified_sales_t'] - 1e-9)

    def test_04_noneligible_phase1_not_counted_as_supply(self):
        test = copy.deepcopy(self.a)
        test['market']['2032']['restricted_phase1_t'] += 1_000_000
        changed = run_all(test)
        for code in ('S0', 'S1', 'S2', 'S3'):
            self.assertAlmostEqual(changed['results'][code]['npv_m'],
                                   self.out['results'][code]['npv_m'], places=8)
        r = changed['results']['S2']['yearly'][5]
        self.assertGreater(r['restricted_phase1_t'], 1_000_000)
        self.assertLess(r['eligible_feed_t'], 2000)

    def test_05_zero_rights_prevents_supply(self):
        test = copy.deepcopy(self.a)
        for m in test['market'].values():
            m['affiliate_rights_fraction'] = 0
            m['third_party_rights_fraction'] = 0
        res = evaluate(test, 'S1')
        self.assertEqual(res['total_sales_t'], 0)
        self.assertLess(res['npv_m'], 0)
        self.assertTrue(all(row['feed_processed_t'] == 0 for row in res['yearly']))

    def test_06_fee_charged_when_plant_idle(self):
        test = copy.deepcopy(self.a)
        for m in test['market'].values():
            m['qualified_demand_t'] = 0
        res = evaluate(test, 'S2')
        yr2028 = res['yearly'][1]
        self.assertEqual(yr2028['qualified_sales_t'], 0)
        self.assertAlmostEqual(yr2028['reservation_fee_m'], 3.2)
        self.assertAlmostEqual(yr2028['fixed_route_cost_m'], 1.2)

    def test_07_annual_accounting_bridge(self):
        for res in self.out['results'].values():
            for row in res['yearly']:
                check_accounting_identity(row)
                self.assertAlmostEqual(row['pv_fcf_m'], row['discount_factor']*row['total_fcf_m'])

    def test_08_present_value_independently_recomputed(self):
        r = self.out['results']['S2']
        manually = sum(z['total_fcf_m']/(1.11)**(z['year']-2026) for z in r['yearly'])
        self.assertAlmostEqual(manually, r['npv_m'], places=9)

    def test_09_sales_kg_to_million_conversion(self):
        row = self.out['results']['S2']['yearly'][1]
        expected = row['qualified_sales_t'] * 1000 * row['realized_price_per_kg'] / 1e6
        self.assertAlmostEqual(row['revenue_m'], expected, places=10)
        self.assertAlmostEqual(1 * 1000 * 100 / 1e6, 0.1)

    def test_10_no_sales_before_commissioning(self):
        own = self.out['results']['S1']['yearly']
        self.assertEqual(own[0]['qualified_sales_t'], 0)
        self.assertEqual(own[1]['qualified_sales_t'], 0)
        self.assertGreater(own[2]['qualified_sales_t'], 0)
        partner = self.out['results']['S2']['yearly']
        self.assertEqual(partner[0]['qualified_sales_t'], 0)
        self.assertGreater(partner[1]['qualified_sales_t'], 0)

    def test_11_utilization_uses_first_year_ramp(self):
        route = self.a['strategies']['S1']['routes'][0]
        self.assertEqual(route_capacity(route, 2028), (0, 0))
        installed, effective = route_capacity(route, 2029)
        self.assertEqual(installed, 940)
        self.assertAlmostEqual(effective, 940 * .58)
        self.assertAlmostEqual(route_capacity(route, 2035)[1], 940 * .88)

    def test_12_gate_identical_sunk_before_choice(self):
        first = [evaluate(self.a, 'S3', b)['yearly'][0] for b in ('Expand','Hold','Abandon')]
        self.assertTrue(all(abs(r['total_fcf_m'] - first[0]['total_fcf_m']) < 1e-9 for r in first))
        self.assertEqual(first[0]['capex_m'], 7)
        self.assertEqual(first[0]['qualification_cost_m'], 2.5)

    def test_13_gate_argmax_only_feasible_future_values(self):
        gate, table = select_s3_gate(self.a)
        feasible = [k for k,v in table.items() if v['feasible']]
        self.assertEqual(gate, max(feasible, key=lambda k: table[k]['future_npv_at_end_2027_m']))
        self.assertEqual(gate, 'Expand')

    def test_14_gate_capital_constraint_excludes_expansion(self):
        test = copy.deepcopy(self.a)
        test['max_incremental_gate_capex_m'] = 10
        self.assertFalse(gate_feasible(test, 'Expand')[0])
        choice, tab = select_s3_gate(test)
        self.assertEqual(choice, 'Hold')
        self.assertTrue(tab['Hold']['feasible'])

    def test_15_gate_compliance_blocks_partner_related_actions(self):
        test = copy.deepcopy(self.a)
        test['partner_compliance_assumed'] = False
        choice, tab = select_s3_gate(test)
        self.assertEqual(choice, 'Abandon')
        self.assertFalse(tab['Expand']['feasible'])
        self.assertFalse(tab['Hold']['feasible'])

    def test_16_tax_loss_no_negative_tax_credit(self):
        for r in self.out['results'].values():
            for row in r['yearly']:
                self.assertGreaterEqual(row['cash_tax_m'], 0)
                self.assertGreaterEqual(row['nol_close_m'], 0)
                if row['taxable_pre_nol_m'] < 0:
                    self.assertEqual(row['cash_tax_m'], 0)
                    self.assertGreater(row['nol_close_m'], row['nol_open_m'])

    def test_17_depreciation_no_earlier_than_service(self):
        strategy = compile_strategy(self.a, 'S1')
        self.assertEqual(annual_depreciation(strategy, self.a, 2028), 0)
        self.assertAlmostEqual(annual_depreciation(strategy, self.a, 2029), 92 / 7)

    def test_18_terminal_value_and_nwc_release_once(self):
        for code in ('S1','S2','S3'):
            res = self.out['results'][code]
            rows = res['yearly']
            self.assertTrue(all(r['residual_value_m'] == 0 for r in rows[:-1]))
            self.assertEqual(rows[-1]['working_capital_close_m'], 0)
            self.assertAlmostEqual(rows[-1]['change_in_working_capital_m'],
                                   -rows[-2]['working_capital_close_m'])
            self.assertAlmostEqual(res['pv_terminal_m'],
                                   rows[-1]['residual_value_m'] / (1.11)**10)

    def test_19_100percent_quality_zero_qualification_restricts_sales(self):
        test = copy.deepcopy(self.a)
        test['strategies']['S2']['routes'][0]['qualified_acceptance_fraction'] = 0
        r = evaluate(test, 'S2')
        self.assertAlmostEqual(r['total_sales_t'], 0)
        self.assertLess(r['npv_m'], 0)

    def test_20_healthy_price_and_premium_monotonic_with_fixed_dispatch(self):
        trial = copy.deepcopy(self.a)
        for m in trial['market'].values():
            m['non_china_premium_per_kg'] += 5
        r1 = evaluate(self.a, 'S2')
        r2 = evaluate(trial, 'S2')
        self.assertAlmostEqual(r1['total_sales_t'], r2['total_sales_t'])
        self.assertGreater(r2['npv_m'], r1['npv_m'])

    def test_21_variable_cost_increase_weakens_value(self):
        trial = copy.deepcopy(self.a)
        trial['strategies']['S1']['routes'][0]['variable_cost_per_input_t'] += 10000
        self.assertLess(evaluate(trial, 'S1')['npv_m'], evaluate(self.a, 'S1')['npv_m'])

    def test_22_partner_and_owned_use_same_source_pools_not_simultaneous(self):
        branch = evaluate(self.a, 'S3', 'Expand')
        r = [row for row in branch['yearly'] if row['year'] == 2030][0]
        route_details = __import__('json').loads(r['routes_detail_json'])
        self.assertEqual({z['route'] for z in route_details}, {'bridge_partner','owned_expansion'})
        self.assertAlmostEqual(sum(z['processed_t'] for z in route_details), r['feed_processed_t'])
        self.assertLessEqual(r['feed_processed_t'], r['eligible_feed_t'] + 1e-8)

    def test_23_offtake_floor_algebra_isolated(self):
        self.assertAlmostEqual(contract_diagnostic_floor_share(800, 575), 732.5)
        self.assertAlmostEqual(contract_diagnostic_floor_share(400, 575), 575)
        self.assertAlmostEqual(contract_diagnostic_floor_share(575, 575), 575)

    def test_24_zero_variance_reproduction(self):
        again = run_all(copy.deepcopy(self.a))
        self.assertEqual(self.out, again)

    def test_25_validation_rejects_invalid_rights(self):
        a = copy.deepcopy(self.a)
        a['market']['2028']['third_party_rights_fraction'] = 1.1
        with self.assertRaises(ValueError):
            validate_inputs(a)

    def test_26_all_sensitivities_resolve(self):
        rows = sensitivity(self.a)
        self.assertEqual(len(rows), 7*4)
        self.assertTrue(all(math.isfinite(r['incremental_npv_m']) for r in rows))

    def test_27_no_foregone_feed_cost_if_none_consumed(self):
        m = self.a['market']['2028']
        supply = permitted_supply(m)
        no = allocate_feed_cost(m, supply, 0)
        self.assertEqual(no['affiliate_opportunity_cost_m'], 0)
        self.assertEqual(no['third_party_cost_m'], 0)

    def test_28_both_quality_and_rights_multiply(self):
        m = self.a['market']['2028']
        supply = permitted_supply(m)
        expected = m['third_party_gross_t'] * m['third_party_rights_fraction'] * m['third_party_spec_fraction']
        self.assertAlmostEqual(supply['third_party'], expected)


if __name__ == '__main__':
    unittest.main(verbosity=2)
