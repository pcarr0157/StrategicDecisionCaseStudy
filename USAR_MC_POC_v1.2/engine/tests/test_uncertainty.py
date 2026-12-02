"""Uncertainty v1.1 structural, marginal, state propagation and gate tests."""
import copy
import math
import random
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from model import load_inputs, evaluate, permitted_supply, select_s3_gate
from uncertainty import (STRESS_SCENARIOS, apply_shock, evaluate_stress, latent_correlations,
                         marginal_inverse, read_spec, sample_joint_driver_state,
                         state_to_shock, triangular_inverse, validate_spec)

class UncertaintyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base=load_inputs()
        cls.spec=read_spec()

    def test_01_driver_count_and_unique_ids(self):
        validate_spec(self.spec)
        self.assertEqual(len(self.spec['drivers']),20)
        self.assertEqual(len(set(d['id'] for d in self.spec['drivers'])),20)

    def test_02_latent_matrix_symmetric_unit_diagonal(self):
        ids,C=latent_correlations(self.spec)
        for i in range(len(ids)):
            self.assertAlmostEqual(C[i][i],1.)
            for j in range(len(ids)):
                self.assertAlmostEqual(C[i][j],C[j][i])
                self.assertTrue(-1<=C[i][j]<=1)

    def test_03_latent_matrix_psd_by_gram_quadratic_form(self):
        ids,C=latent_correlations(self.spec)
        for seed in range(60):
            r=random.Random(seed)
            v=[r.uniform(-2,2) for _ in ids]
            q=sum(v[i]*C[i][j]*v[j] for i in range(len(ids)) for j in range(len(ids)))
            self.assertGreaterEqual(q,-1e-9)

    def test_04_causally_intended_signs(self):
        ids,C=latent_correlations(self.spec)
        def c(a,b): return C[ids.index(a)][ids.index(b)]
        self.assertLess(c('OWN_DELAY','RECOVERY_OWN'),0)
        self.assertGreater(c('RECOVERY_OWN','ACCEPT_OWN'),0)
        self.assertGreater(c('OWN_DELAY','CAPEX_MULT'),0)
        self.assertLess(c('PARTNER_GATE','PARTNER_DISRUPTION'),0)
        self.assertGreater(c('PREMIUM_USDKG','DEMAND_MULT'),0)
        self.assertLess(c('PREMIUM_USDKG','COMPETITOR_ENTRY'),0)

    def test_05_marginal_quantile_bounds(self):
        for d in self.spec['drivers']:
            vals=[marginal_inverse(d,u) for u in [0,.001,.1,.5,.9,.999,1.]]
            self.assertEqual(vals,sorted(vals))
            if d['distribution']=='triangular':
                self.assertAlmostEqual(vals[0],d['parameters']['min'])
                self.assertAlmostEqual(vals[-1],d['parameters']['max'])

    def test_06_marginal_inverse_triangle_mode(self):
        self.assertAlmostEqual(triangular_inverse(.5,0,5,10),5)

    def test_07_sample_reproducible(self):
        state1, z1=sample_joint_driver_state(self.spec,random.Random(113))
        state2, z2=sample_joint_driver_state(self.spec,random.Random(113))
        self.assertEqual(state1,state2)
        self.assertEqual(z1,z2)

    def test_08_sampled_latent_correlations_match_analytical(self):
        a,b='OWN_DELAY','RECOVERY_OWN'
        _,C=latent_correlations(self.spec)
        ids=[d['id'] for d in self.spec['drivers']]
        expected=C[ids.index(a)][ids.index(b)]
        r=random.Random(7357)
        xy=[]
        for _ in range(2200):
            _,draw=sample_joint_driver_state(self.spec,r)
            xy.append((draw['driver_z'][a],draw['driver_z'][b]))
        xa=sum(x for x,_ in xy)/len(xy)
        xb=sum(y for _,y in xy)/len(xy)
        ab=sum((x-xa)*(y-xb) for x,y in xy)
        aa=sum((x-xa)**2 for x,y in xy)
        bb=sum((y-xb)**2 for x,y in xy)
        self.assertAlmostEqual(ab/math.sqrt(aa*bb),expected,delta=.065)

    def test_09_base_stress_reproduces_exact_engine_results(self):
        a=apply_shock(self.base,{},self.spec)
        for code,branch in [('S0',''),('S1',''),('S2',''),('S3','Expand')]:
            self.assertAlmostEqual(evaluate(a,code,branch)['npv_m'],
                                   evaluate(self.base,code,branch)['npv_m'],places=10)

    def test_10_phase1_never_becomes_eligible_in_stress(self):
        scenario=STRESS_SCENARIOS['Supply-quality squeeze']
        a=apply_shock(self.base,scenario,self.spec)
        for y,m in a['market'].items():
            self.assertEqual(m['restricted_phase1_t'],self.base['market'][y]['restricted_phase1_t'])
            eligible=permitted_supply(m)
            self.assertNotIn('restricted',('third_party','affiliate'))
            self.assertAlmostEqual(eligible['total'],eligible['third_party']+eligible['affiliate'])

    def test_11_competition_no_pregame_effect_and_after_year_dual_effect(self):
        a=apply_shock(self.base,{'competitor_entry_year':2029},self.spec)
        for yr in (2027,2028): self.assertEqual(a['market'][str(yr)],self.base['market'][str(yr)])
        self.assertAlmostEqual(a['market']['2029']['non_china_premium_per_kg'],
                               self.base['market']['2029']['non_china_premium_per_kg']-7)
        self.assertAlmostEqual(a['market']['2029']['qualified_demand_t'],
                               self.base['market']['2029']['qualified_demand_t']*.88)

    def test_12_joint_delay_shifts_commissioning_and_service(self):
        a=apply_shock(self.base,{'owned_delay_years':2,'partner_delay_years':1},self.spec)
        self.assertEqual(a['strategies']['S1']['routes'][0]['start_year'],2031)
        self.assertEqual(a['strategies']['S1']['capex_service_year']['2027'],2031)
        self.assertEqual(a['strategies']['S2']['routes'][0]['start_year'],2029)
        self.assertEqual(a['strategies']['S3']['branches']['Expand']['routes'][1]['start_year'],2032)
        self.assertEqual(a['strategies']['S3']['common_capex_service_year']['2027'],2027)

    def test_13_partner_failure_prevents_output_but_fees_still_accrue(self):
        a=apply_shock(self.base,{'partner_access_at_gate':False},self.spec)
        s2=evaluate(a,'S2')
        self.assertEqual(s2['total_sales_t'],0)
        self.assertEqual(s2['yearly'][1]['reservation_fee_m'],3.2)

    def test_14_late_partner_disruption_reduces_volume_not_backdates(self):
        a=apply_shock(self.base,{'partner_disruption_year':2031},self.spec)
        before=next(row for row in evaluate(a,'S2')['yearly'] if row['year']==2030)
        original=next(row for row in evaluate(self.base,'S2')['yearly'] if row['year']==2030)
        self.assertAlmostEqual(before['qualified_sales_t'],original['qualified_sales_t'])
        self.assertLess(evaluate(a,'S2')['total_sales_t'],evaluate(self.base,'S2')['total_sales_t'])

    def test_15_no_future_information_to_2027_gate(self):
        for name in ('Execution and qualification setback','Supply-quality squeeze'):
            output=evaluate_stress(self.base,STRESS_SCENARIOS[name],self.spec)
            self.assertEqual(output['locked_gate'],'Expand')
            self.assertEqual(output['oracle_gate'],'Hold')
            self.assertGreater(output['optionality_hindsight_gap_m'],0)

    def test_16_gate_observes_partner_access(self):
        output=evaluate_stress(self.base,{'partner_access_at_gate':False},self.spec)
        self.assertEqual(output['locked_gate'],'Abandon')
        self.assertEqual(output['oracle_gate'],'Abandon')

    def test_17_stress_mass_and_cashflow_invariants(self):
        for name,shock in STRESS_SCENARIOS.items():
            s=evaluate_stress(self.base,shock,self.spec)
            for result in s['results'].values():
                for r in result['yearly']:
                    self.assertLessEqual(r['feed_processed_t'],r['eligible_feed_t']+1e-6)
                    self.assertLessEqual(r['qualified_sales_t'],r['qualified_demand_t']+1e-6)
                    self.assertTrue(math.isfinite(r['total_fcf_m']))

    def test_18_no_probability_or_risk_metrics_reported(self):
        output=evaluate_stress(self.base,{},self.spec)
        self.assertNotIn('EVPI',output)
        self.assertNotIn('EVSI',output)
        self.assertNotIn('probability_best',output)

    def test_19_random_states_run_without_invalid_inputs(self):
        r=random.Random(404)
        for _ in range(90):
            drivers,_=sample_joint_driver_state(self.spec,r)
            shock=state_to_shock(drivers,self.spec)
            out=evaluate_stress(self.base,shock,self.spec)
            self.assertTrue(math.isfinite(out['results']['S3']['npv_m']))

if __name__=='__main__': unittest.main(verbosity=2)
