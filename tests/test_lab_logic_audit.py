"""Regression checks for the Indicator Lab logic audit, using isolated data."""
import tempfile
import threading
import unittest
from unittest.mock import Mock

from test_execution import bars, options
import execution
import research
from lab_signals import Indicator
from lab_replay import Replay


class LabLogicAuditTests(unittest.TestCase):
    def test_replay_accepts_the_same_numeric_parameters_as_batch(self):
        data = bars(120)
        for i, bar in enumerate(data):
            price = 100 + (i % 17) / 10
            bar.update(open=price, close=price, high=price+.2, low=price-.2)
        for settings in (
            dict(indicator='ema', fast='2.0', slow='3e0'),
            dict(indicator='rsi', period='14.0', fast='unused'),
            dict(indicator='macd', fast='2', slow='4', signal='2.0'),
            dict(indicator='ema', period=None, signal='unused'),
        ):
            with self.subTest(settings=settings):
                expected = research.signals(data, settings)[0]
                stream = Indicator(settings)
                self.assertEqual([stream.append(b) for b in data], expected)

    def test_combination_uses_default_indicator_consistently(self):
        settings = dict(indicators=[{}, dict(indicator='rsi')])
        data = bars(120)
        expected, overlays = research.signals(data, settings)
        stream = Indicator(settings)
        self.assertEqual([stream.append(b) for b in data], expected)
        self.assertTrue(overlays[0]['label'].startswith('EMA'))

    def test_search_skips_unavailable_volume_inside_combinations(self):
        data = bars(150)
        settings = dict(options(), automatic=True,
                        indicators=[dict(indicator='ema'), dict(indicator='vwap')])
        with self.assertRaisesRegex(ValueError, 'volume'):
            execution.run(data, settings, research.signals,
                          lambda: [dict(indicator='ema'), dict(indicator='rsi')])

    def test_search_respects_explicit_real_volume(self):
        data = [dict(b, real_volume=100) for b in bars(150)]
        settings = dict(options(), automatic=True)
        result = execution.run(data, settings, research.signals,
                               lambda: [dict(indicator='vwap', volume_source='real_volume')])
        self.assertEqual(result['tested'], 1)

    def test_signal_timeframe_is_validated_even_with_good_execution_data(self):
        data = bars(600)
        settings = dict(options(), _signal_bars=data[:120], signal_timeframe='H1')
        with self.assertRaisesRegex(ValueError, 'signal timeframe'):
            execution.run(data, settings, research.signals, research.candidates)

    def test_replay_rejects_mislabeled_signal_candles_too(self):
        from types import SimpleNamespace
        data = bars(600)
        settings = dict(options(), signal_timeframe='H1')
        execution_data = dict(bars=data, meta=dict(timeframe='M1'))
        signal_data = dict(bars=data[:120], meta=dict(timeframe='H1'))
        lab = SimpleNamespace(prepare_dataset=lambda request:
                              (execution_data, signal_data, settings, {}, 'test'))
        with self.assertRaisesRegex(ValueError, 'signal timeframe'):
            Replay(lab, {})

    def test_decimal_period_support_does_not_round_invalid_periods(self):
        for setting in (dict(indicator='ema', fast='2.5'),
                        dict(indicator='rsi', period='14.5'),
                        dict(indicator='macd', signal='nan')):
            with self.subTest(setting=setting):
                with self.assertRaises(ValueError):research.signals(bars(), setting)
                with self.assertRaises(ValueError):Indicator(setting)

    def test_cached_history_cannot_exceed_the_closed_candle_cutoff(self):
        with tempfile.TemporaryDirectory() as folder:
            mt5 = Mock()
            lab = research.Research(folder, mt5, {}, threading.RLock())
            data = bars(200)
            saved = dict(bars=data, meta=dict(first=data[0]['time'], last=data[-1]['time']))
            result, fetched = lab.incremental_history('TEST', 1, data[0]['time'],
                                                       data[149]['time'], saved, 60)
            self.assertEqual(result, research.normalize(data[:150]))
            self.assertEqual(fetched, [])
            mt5.copy_rates_range.assert_not_called()


if __name__ == '__main__':
    unittest.main()
