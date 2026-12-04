import math
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'src'/'tracker'))
import analytics
import execution
import sizing
import tracker
from tradeplan import PlanError, Rules, levels, partial_volume


class AuditRegressions(unittest.TestCase):
    def test_missing_positions_invalidates_live_state_without_overwriting_history(self):
        from test_source_review import StopLoop
        broker=NS(account_info=lambda:NS(login=123),positions_get=lambda:None,shutdown=lambda:None)
        with patch.object(tracker,'mt5',broker), patch.dict(tracker.S,connected=True,live={'login':123},algo=True), \
             patch.object(tracker.time,'sleep',side_effect=StopLoop), patch.object(tracker.logging,'exception'), \
             patch.object(tracker,'refresh_history') as refresh:
            with self.assertRaises(StopLoop): tracker.poll_loop()
            refresh.assert_not_called()
            self.assertFalse(tracker.S['connected'])
            self.assertIsNone(tracker.S['live'])

    def test_failed_history_fetch_preserves_saved_history_and_forces_retry(self):
        broker=NS(history_deals_get=lambda *args:None,last_error=lambda:(1,'unavailable'),account_info=lambda:NS(login=123456,server='Broker'),terminal_info=lambda:NS(path='test',data_path='test'))
        with patch.object(tracker,'mt5',broker), patch.object(tracker,'jsave') as save:
            with self.assertRaisesRegex(RuntimeError,'history unavailable'):
                tracker.refresh_history(NS(login=123456,server='Broker'),set(),{})
            save.assert_not_called()

    def test_tiny_loss_and_micro_volume_are_not_rounded_out_of_lifecycle(self):
        base = dict(position_id=1, symbol='TEST', commission=0, swap=0, volume=.001,
                    price=100, reason=0, comment='')
        trades, _, _, _ = analytics.build([
            dict(base, ticket=1, time=1, type=0, entry=0, profit=0),
            dict(base, ticket=2, time=2, type=1, entry=1, profit=-.004)], set())
        self.assertEqual(trades[0]['vol'], .001)
        self.assertEqual(trades[0]['net'], -.004)
        self.assertEqual(analytics.analyze(trades, [], [], balance_now=100)['stats']['losses'], 1)

    def test_nonfinite_spread_limits_fail_closed(self):
        for key in ('max_spread_points', 'max_spread_percent'):
            for invalid in (math.nan, math.inf, 0, -1):
                with self.subTest(key=key, invalid=invalid), self.assertRaises(PlanError):
                    levels(True, 100, 100, 1, .01, .01, 0, [(97,98)], [], Rules(**{key: invalid}))

    def test_stop_rounding_cannot_divide_by_zero(self):
        with self.assertRaisesRegex(PlanError, 'INVALID_SL'):
            levels(True, 100, 100, 1e-20, .01, 1, 0, [(99.99999999999999,100)], [], Rules(advisory=True))

    def test_partial_cannot_overclose_or_use_nonfinite_inputs(self):
        for args in ((1,.1,.01,.01,.5), (1,math.nan,.01,.01,.5), (1,1,.01,0,.5), (1,1,.01,.01,2)):
            self.assertEqual(partial_volume(*args), 0)

    def test_zero_millisecond_stamp_uses_broker_seconds(self):
        sizing._quotes.clear()
        first=NS(time=1000,time_msc=0,bid=100,ask=100.1)
        second=NS(time=1001,time_msc=0,bid=100,ask=100.1)
        self.assertFalse(sizing.fresh_quote(1,'TEST',first,1000))
        self.assertTrue(sizing.fresh_quote(1,'TEST',second,1001))
        self.assertFalse(sizing.fresh_quote(1,'TEST',NS(time=1002,bid=math.nan,ask=101),1002))

    def test_broker_stop_profit_drives_dashboard_risk(self):
        from test_sizing import Broker
        broker=Broker()
        broker.info.trade_tick_value_loss=2
        with patch('structure.build',return_value=([(1.098,1.099)],[])):
            result=sizing.estimate(broker,broker.account,'EURUSD','buy',1000)
        self.assertEqual(result['final_status'],'READY')
        self.assertAlmostEqual(result['risk_per_lot'], -broker.order_calc_profit(0, 'EURUSD', broker.info.volume_min, result['entry'], result['sl'])/broker.info.volume_min)
        self.assertLessEqual(result['risk'],100)

    def test_aggregated_history_preserves_volume_and_cache_is_bounded(self):
        from test_execution import options
        bars=[dict(time=1700000100+i*60,open=100.,high=101.,low=99.,close=100.,tick_volume=7) for i in range(200)]
        params,spec=execution.config(options())
        context=execution.Context(bars,params,spec)
        higher,_=context.aggregate(300)
        self.assertTrue(higher)
        self.assertTrue(all(b['tick_volume']==35 for b in higher))
        with patch('structure.build',return_value=([],[])):
            for i in range(70,150): context.get(i)
        self.assertLessEqual(len(context.zone_cache),8)


if __name__=='__main__':
    unittest.main()
