import sys
import unittest
from pathlib import Path
from types import SimpleNamespace as NS

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src' / 'tracker'))
import sizing


class Broker:
    TIMEFRAME_M1 = 1
    ORDER_TYPE_BUY, ORDER_TYPE_SELL = 0, 1

    def __init__(self):
        self.info = NS(trade_tick_size=.00001, trade_tick_value=1., point=.00001, digits=5,
                       volume_min=.01, volume_max=100, volume_step=.01,
                       trade_stops_level=10, trade_freeze_level=0)
        self.tick = NS(bid=1.10000, ask=1.10010, time=1000)
        self.account = NS(login=123, currency='USD', balance=10000., margin_free=10000., autoguard_commission=0)
        self.missing = False
        sizing._quotes.clear()
        sizing.fresh_quote(self.account.login, 'EURUSD', NS(time=999,bid=1.10,ask=1.10010), 999)

    def symbol_select(self, *args): return True
    def symbol_info(self, *args): return self.info
    def symbol_info_tick(self, *args): return self.tick
    def account_info(self): return self.account
    def terminal_info(self): return NS(connected=True)
    def copy_rates_from_pos(self, *args):
        return [dict(open=1.10, high=1.1005, low=1.0995, close=1.10) for _ in range(64)]
    def order_calc_profit(self, side, symbol, volume, entry, exit):
        if self.missing: return None
        return (exit-entry) * (1 if side == 0 else -1) * 100000 * volume
    def order_calc_margin(self, side, symbol, volume, entry): return volume * 1000


class SizingTests(unittest.TestCase):
    def setUp(self):
        from unittest.mock import patch
        self.zone_patch=patch('tradeplan.zones',return_value=([(1.098,1.099)],[]))
        self.smc_patch=patch('smart_money.build',return_value=([],[]))
        self.zone_mock=self.zone_patch.start();self.smc_patch.start()
        self.addCleanup(self.zone_patch.stop);self.addCleanup(self.smc_patch.stop)

    def test_expanded_broker_history_request(self):
        from unittest.mock import Mock
        b = Broker()
        b.copy_rates_from_pos = Mock(wraps=b.copy_rates_from_pos)
        row = sizing.estimate(b, b.account, 'EURUSD', 'buy', 1000)
        b.copy_rates_from_pos.assert_called_once_with('EURUSD', b.TIMEFRAME_M1, 1, 2050)
        self.assertEqual(row['structure_candles'], 64)
        self.assertEqual(row['final_status'], 'READY')

    def test_explicit_regimes_use_balance_not_equity(self):
        b=Broker();b.account.equity=1000000
        for regime,cash in (('REDUCED',100),('NORMAL',100)):
            row=sizing.estimate(b,b.account,'EURUSD','buy',1000,regime=regime)
            self.assertEqual(row['risk_regime'],'NORMAL')
            self.assertEqual(row['risk_cash'],cash)
            self.assertLessEqual(row['projected_loss'],cash)

    def test_ai_no_trade_never_returns_lots(self):
        b=Broker()
        row=sizing.estimate(b,b.account,'EURUSD','NO_TRADE',1000)
        self.assertEqual(row['final_status'],'NO_TRADE')
        self.assertIsNone(row['lots'])

    def test_no_structure_blocks_without_inventing_stop(self):
        from unittest.mock import patch
        b=Broker()
        with patch('tradeplan.zones',return_value=([],[])):
            row=sizing.estimate(b,b.account,'EURUSD','buy',1000,regime='NORMAL')
        self.assertEqual(row['final_status'], 'NO_TRADE')
        self.assertEqual(row['status'], 'MISSING_SUPPORT')
        self.assertEqual(row['risk_cash'],100)
        self.assertIsNotNone(row['entry'])
        self.assertIsNone(row['lots'])

    def test_buy_sell_risk_and_reward(self):
        b = Broker()
        for side in ('buy', 'sell'):
            self.zone_mock.return_value=([(1.098,1.099)],[]) if side=='buy' else ([],[(1.101,1.102)])
            row = sizing.estimate(b, b.account, 'EURUSD', side, 1000)
            self.assertIsNotNone(row['lots'])
            self.assertLessEqual(row['risk'], 100 + 1e-7)
            self.assertAlmostEqual(row['reward'], 2 * row['risk'], places=5)
            self.assertGreater(row['lots'],0)

    def test_reduced_regime_risk(self):
        b = Broker()
        b.copy_rates_from_pos = lambda *args: [dict(open=1.10, high=1.102, low=1.098, close=1.10) for _ in range(50)] + [dict(open=1.10, high=1.1005, low=1.0995, close=1.10) for _ in range(14)]
        row = sizing.estimate(b, b.account, 'EURUSD', 'buy', 1000, regime='REDUCED')
        self.assertEqual(row['risk_percent'], 1.)
        self.assertLessEqual(row['risk'], 100)
        self.assertGreater(row['lots'],0)

    def test_rounds_down_not_up(self):
        self.assertEqual(sizing.floor_lots(.299999999, .1), .2)
        self.assertEqual(sizing.floor_lots(.3, .1), .3)
        self.assertEqual(sizing.floor_lots(.029, .01), .02)

    def test_margin_limits_size(self):
        b = Broker(); b.account.margin_free = 205
        row = sizing.estimate(b, b.account, 'EURUSD', 'buy', 1000)
        self.assertLessEqual(row['lots'], .2)
        self.assertLessEqual(row['margin'], 205)

    def test_minimum_lot_over_budget(self):
        b = Broker(); b.account.balance = 10
        row = sizing.estimate(b, b.account, 'EURUSD', 'buy', 1000)
        self.assertIsNone(row['lots'])
        self.assertIn('POSITION_TOO_SMALL', row['status'])

    def test_stale_quote(self):
        b = Broker()
        sizing.fresh_quote(b.account.login, 'EURUSD', b.tick, 1000)
        row = sizing.estimate(b, b.account, 'EURUSD', 'buy', 1040)
        self.assertIsNone(row['lots'])
        self.assertIn('fresh broker tick', row['status'])

    def test_server_time_offset_requires_observed_update(self):
        b = Broker(); sizing._quotes.clear(); b.tick.time = 11800
        self.assertIsNone(sizing.estimate(b,b.account,'EURUSD','buy',1000)['lots'])
        b.tick.time += 1
        self.assertIsNotNone(sizing.estimate(b,b.account,'EURUSD','buy',1001)['lots'])
        self.assertIsNone(sizing.estimate(b,b.account,'EURUSD','buy',1040)['lots'])

    def test_broker_limits_do_not_invent_size(self):
        b = Broker(); b.info.trade_stops_level = 200000
        row = sizing.estimate(b, b.account, 'EURUSD', 'buy', 1000)
        self.assertIsNone(row['lots'])
        self.assertIn('INVALID_BROKER_LEVELS', row['status'])

    def test_profit_failure(self):
        b = Broker(); b.info.trade_tick_value = None
        self.assertIsNone(sizing.estimate(b, b.account, 'EURUSD', 'buy', 1000)['lots'])

    def test_insufficient_margin(self):
        b = Broker(); b.account.margin_free = 1
        self.assertIsNone(sizing.estimate(b, b.account, 'EURUSD', 'buy', 1000)['lots'])

    def test_atr_uses_previous_close_for_gap(self):
        bars = [dict(high=10, low=9, close=9.5) for _ in range(15)]
        bars[-1] = dict(high=12, low=11, close=11.5)
        self.assertAlmostEqual(sizing.closed_atr(bars), (13 + 2.5) / 14)
        with self.assertRaises(ValueError): sizing.closed_atr(bars[:14])


if __name__ == '__main__': unittest.main()
