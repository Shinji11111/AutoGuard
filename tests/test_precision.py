"""Decimal boundaries and broker-valued loss regressions; never submits orders."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'src'/'tracker'))
from tradeplan import round_price, size, PlanError


class PrecisionTests(unittest.TestCase):
    def test_outward_rounding_does_not_swallow_real_subtick_prices(self):
        for tick in (.00001, .001, .01, .05, .25, 1.):
            price = 100*tick
            self.assertAlmostEqual(round_price(price-tick*1e-9, tick, False), 99*tick, places=12)
            self.assertAlmostEqual(round_price(price+tick*1e-9, tick, True), 101*tick, places=12)
            self.assertAlmostEqual(round_price(price, tick, False), price, places=12)
            self.assertAlmostEqual(round_price(price, tick, True), price, places=12)

    def sized(self, **kw):
        args=dict(plan=dict(entry=100., sl=96., distance=4., rr=2.),
                  budget=30., minimum=.1, maximum=100., step=.1,
                  free_margin=10000., tick_size=1., tick_value=25.,
                  margin=lambda v,e: v*1000.)
        args.update(kw)
        return size(**args)

    def test_exact_boundary_recovers_division_lost_step(self):
        self.assertEqual(self.sized()['lots'], .3)
        self.assertEqual(self.sized(budget=29.999999999)['lots'], .2)
        self.assertEqual(self.sized(maximum=.299999999)['lots'], .2)

    def test_broker_loss_controls_lots_instead_of_tick_approximation(self):
        p = self.sized(profit=lambda v,e,s: -200*v)
        self.assertEqual(p['lots'], .1)
        self.assertEqual(p['projected_loss'], 20.)

    def test_broker_loss_unavailable_or_wrong_sign_fails_closed(self):
        for bad in (None, 0., 1., float('nan'), float('inf')):
            with self.subTest(bad=bad), self.assertRaisesRegex(PlanError, 'PROFIT_UNAVAILABLE'):
                self.sized(profit=lambda v,e,s: bad)

    def test_final_broker_loss_rechecked(self):
        def profit(v,e,s):
            return -v*(100 if v == .1 else 110)
        p=self.sized(profit=profit)
        self.assertEqual(p['lots'], .2)
        self.assertLessEqual(p['projected_loss'], 30.)


if __name__ == '__main__':
    unittest.main()
