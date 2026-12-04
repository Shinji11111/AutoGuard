import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'src'/'tracker'))
from tradeplan import Rules, PlanError, levels, size, risk_budget, merged
from sizing import floor_lots


class TradePlanTests(unittest.TestCase):
    def plan(self, buy=True, **kw):
        args=dict(buy=buy, bid=100., ask=100., atr=1., point=.01, tick=.01, gap=0.,
                  supports=[(97.,98.)], resistances=[(111.2,112.)], rules=Rules())
        args.update(kw)
        return levels(**args)

    def sized(self, p=None, budget=100., **kw):
        args=dict(plan=p or self.plan(), budget=budget, minimum=.01, maximum=100., step=.01,
                  free_margin=10000., tick_size=.01, tick_value=1., margin=lambda v,e: v*1000)
        args.update(kw)
        return size(**args)

    def test_support_and_resistance_1999_candles_back(self):
        from tradeplan import zones
        bars = [dict(open=100., high=101., low=99., close=100.) for _ in range(2050)]
        bars[-2000] = dict(open=100., high=110., low=90., close=100.)
        support, resistance = zones(bars, .25)
        self.assertIn((89.75, 90.25), support)
        self.assertIn((109.75, 110.25), resistance)
        # The previous window cannot see this level.
        self.assertEqual(zones(bars, .25, lookback=300), ([], []))
        bars[-1]['close'] = 89.
        support, _ = zones(bars, .25)
        self.assertNotIn((89.75, 90.25), support)

    def test_buy_support_minus_one_atr(self):
        p=self.plan(supports=[(90.,91.),(97.,98.)])
        self.assertEqual(p['sl'],96.)
        self.assertEqual(p['structure_used'],97.)
        self.assertEqual(p['atr_buffer'],1.)

    def test_manual_spread_and_remaining_limits(self):
        self.plan(ask=100.5, rules=Rules(advisory=True))
        for ask, limit in ((100.51, 50), (100.35, 30)):
            with self.assertRaisesRegex(PlanError, 'Spread exceeds'):
                self.plan(ask=ask, rules=Rules(advisory=True, max_spread_points=limit))

    def test_merged_brackets_use_far_stop_and_2r_target(self):
        p=self.plan(supports=[(95.,97.5),(97.,98.)],
                    resistances=[(120.,121.),(113.,114.),(114.,115.)])
        self.assertEqual(p['structure'], (95.,98.))
        self.assertEqual(p['sl'], 94.)
        self.assertIsNone(p['opposing_structure_edge'])
        self.assertEqual(p['tp'], 112.)
        self.assertEqual(p['rr'], 2.)

    def test_opposition_never_caps_or_vetoes_manual_2r(self):
        for buy in (True, False):
            for opposition in ([], [(99.,101.)], [(100.5,101.)], [(107.,108.)], [(120.,121.)]):
                p=self.plan(buy, supports=[(97.,98.)] if buy else opposition,
                            resistances=opposition if buy else [(102.,103.)], rules=Rules(advisory=True))
                self.assertAlmostEqual(p['sl'],96.5 if buy else 103.5)
                self.assertAlmostEqual(p['tp'],107. if buy else 93.)
                self.assertAlmostEqual(p['rr'],2.)
                self.assertTrue(p['acknowledgement_required'])
                self.assertTrue(p['warnings'])

    def test_reported_sell_now_has_structural_stop_and_2r(self):
        p=self.plan(False,bid=.69557,ask=.69558,atr=.00081,point=.00001,tick=.00001,
                    supports=[(.69480,.69520)],resistances=[(.69674,.69714)],rules=Rules(advisory=True))
        self.assertAlmostEqual(p['sl'],.69756)
        self.assertAlmostEqual(p['tp'],.69159)
        self.assertAlmostEqual(p['rr'],2.)

    def test_manual_fixed_2r_ignores_legacy_config(self):
        for buy in (True,False):
            for rr in (.5,2.,3.):
                p=self.plan(buy,supports=[(97.,98.)],resistances=[(102.,103.)],rules=Rules(advisory=True,reward_r=rr))
                self.assertAlmostEqual(p['rr'],2.)

    def test_tick_grid_and_risk_cap_both_sides(self):
        for buy in (True,False):
            for tick in (.01,.05,.25):
                for atr in (.01,1.003,2.17):
                    p=self.plan(buy,atr=atr,tick=tick,rules=Rules(advisory=True))
                    self.assertAlmostEqual(p['sl']/tick,round(p['sl']/tick))
                    self.assertAlmostEqual(p['tp']/tick,round(p['tp']/tick))
                    self.assertGreaterEqual(p['rr']+1e-10,2.)
                    self.assertLess((p['rr']-2.)*p['distance'],tick+1e-8)
                    sized=self.sized(p=p,tick_size=tick)
                    self.assertLessEqual(sized['projected_loss'],100.)

    def test_balance_regimes_and_cap(self):
        self.assertEqual(risk_budget(10000,'REDUCED')['risk_cash'],80)
        self.assertEqual(risk_budget(10000,'NORMAL')['risk_cash'],100)
        for bad in ('AGGRESSIVE', None, 2):
            with self.assertRaises(PlanError): risk_budget(10000,bad)

    def test_tick_lot_formula_and_loss(self):
        p=self.sized()
        self.assertEqual(p['risk_per_lot'],400.)
        self.assertEqual(p['lots'],.25)
        self.assertEqual(p['projected_loss'],100.)
        self.assertEqual(self.sized(budget=80)['lots'],.2)

    def test_downward_rounding(self):
        self.assertEqual(floor_lots(.299999999,.1),.2)
        self.assertEqual(floor_lots(.3,.1),.3)
        self.assertEqual(self.sized(budget=99)['lots'],.24)
        for cash in (4,4.001,7.99,80,99,100,101,1000):
            with self.subTest(cash=cash):
                self.assertLessEqual(self.sized(budget=cash)['projected_loss'],cash)

    def test_minimum_lot_blocks(self):
        with self.assertRaisesRegex(PlanError,'POSITION_TOO_SMALL'):
            self.sized(budget=3.99)

    def test_manual_containing_support_recommendation_uses_half_atr(self):
        p = self.plan(supports=[(97.,101.)], resistances=[(111.2,112.)], rules=Rules(advisory=True))
        self.assertEqual(p['sl'], 96.5)
        self.assertEqual(p['atr_buffer'], .5)
        self.assertGreaterEqual(p['rr'], 2.)

    def test_fractional_rr_default_rounds_outward_both_sides(self):
        for buy in (True, False):
            for rr in (1.2, 1.5, 2.0):
                for n in range(331, 341):
                    distance = n*.01
                    edge = 2000-distance+.01 if buy else 2000+distance-.01
                    p = self.plan(buy, bid=2000., ask=2000., atr=.01,
                                  supports=[(edge, edge+.01)] if buy else [],
                                  resistances=[] if buy else [(edge-.01, edge)], rules=Rules(reward_r=rr))
                    self.assertGreaterEqual(p['rr']+1e-10, rr)
                    self.assertLess((p['rr']-rr)*p['distance'], .01+1e-8)
                    self.assertAlmostEqual(p['tp']/.01, round(p['tp']/.01))

    def test_missing_and_invalid_inputs(self):
        for kw in (dict(atr=None),dict(atr=0),dict(atr=float('nan')),dict(tick=0),dict(tick=None),
                   dict(supports=[]),dict(supports=[(99.,101.)]),dict(supports=[(float('nan'),99.)])):
            with self.subTest(kw=kw), self.assertRaises(ValueError):self.plan(**kw)
        for kw in (dict(tick_size=0),dict(tick_value=0),dict(tick_value=None),dict(tick_value=float('inf')),dict(step=0),
                   dict(first_win=float('nan')),dict(first_win=float('inf')),dict(first_win=-1),dict(first_win=None),dict(first_win=True)):
            with self.subTest(kw=kw), self.assertRaises(PlanError):self.sized(**kw)

    def test_first_win_minimum_lot_ieee754_one_ulp_precision(self):
        p = dict(self.plan(), sl=99., distance=1., tp=102.)
        sized = self.sized(p=p, budget=10., commission=.04, profit=lambda l, e, s: -100.*l,
                           cost_aware=True, first_win=1.0004)
        self.assertEqual(sized['lots'], .01)
        self.assertLessEqual(sized['total_estimated_risk'], 1.0004)

    def test_tick_rounding_and_broker_rules_do_not_move_stop(self):
        p=self.plan(atr=1.003,resistances=[])
        self.assertAlmostEqual(p['sl'],95.99)
        with self.assertRaisesRegex(PlanError,'INVALID_BROKER_LEVELS') as caught:
            self.plan(gap=5)
        self.assertEqual(caught.exception.plan['sl'],96.)

    def test_volume_max_margin_and_commission_separation(self):
        self.assertEqual(self.sized(maximum=.1)['lots'],.1)
        self.assertEqual(self.sized(free_margin=205)['lots'],.2)
        self.assertEqual(self.sized(commission=7)['lots'],self.sized()['lots'])
        self.assertEqual(merged([(1,3),(2,4),(4,5)]),[(1,5)])

if __name__=='__main__':unittest.main()
