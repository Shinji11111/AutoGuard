import os
import sys
import json
import copy
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src' / 'tracker'))
import news_calibration as cal

T0 = 1_790_000_000 // 3600 * 3600


def result(symbol='EURUSD', bias='BUY', lean=None, etype='policy', sign=1):
    h = dict(bias=bias, lean=lean, score=50, count=2, evidence=[dict(kind='driver', etype=etype, sign=sign)])
    return dict(instrument=dict(symbol=symbol), horizons=dict(day=h, week=dict(h, bias='WAIT', evidence=[])))


def write_ea_heartbeat(folder, now, offset=0):
    path = Path(folder) / 'MQL5' / 'Files' / 'AutoGuard-status.ini'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('State=ready\nLogin=123\nServer=Test\nUTC=%d\nBrokerTime=%d\n' % (now, now + offset), encoding='utf-8')
    os.utime(path, (now, now))
    return dict(
        terminal_info=lambda: SimpleNamespace(data_path=folder),
        account_info=lambda: SimpleNamespace(login=123, server='Test'),
    )


def fake_mt5(drift_per_hour, folder=None, now=None, offset=0):
    """Hourly bars from 20 days before T0 for 3 days after, with a fixed daily range and a constant drift."""
    bars, price = [], 1.1000
    for i in range(-20 * 24, 3 * 24 + 1):
        t = T0 + i * 3600
        bars.append(dict(time=t + offset, open=price, high=price + .0030, low=price - .0030, close=price + drift_per_hour))
        price += drift_per_hour
    extra = write_ea_heartbeat(folder, now, offset) if folder is not None and now is not None else {}
    return SimpleNamespace(TIMEFRAME_H1=16385, copy_rates_range=lambda *a: bars, **extra)


class CalibrationTests(unittest.TestCase):
    def test_snapshot_preserves_evidence_gates_and_review_after_restart(self):
        with tempfile.TemporaryDirectory() as d:
            c = cal.Calibration(d)
            r = result()
            r['horizons']['day'].update(baseline_score=80, change=-30,
                decision='NO TRADE', blocker_codes=[dict(code='REACTION_UNCONFIRMED', kind='confirmation')])
            # Every reviewed record is retained, including evidence beyond display limits.
            r['audit_evidence'] = dict(day=[dict(id=str(i), title='Policy', published=T0) for i in range(110)])
            r['senior_review'] = dict(available=False, api_key='PRIVATE', stages=dict(
                critic=dict(status='complete', model='test-model', output=dict(clusters=[]), api_key='PRIVATE')))
            r['ai'] = dict(api_key='PRIVATE', accounts=['PRIVATE'])
            r['final_advice'] = dict(final_verdict='NO_TRADE', blockers=[dict(code='SENIOR_MISSING')])
            c.log(r, T0)
            expected = copy.deepcopy(c.rows[0]['snapshot'])
            r['audit_evidence']['day'].clear()
            loaded = cal.Calibration(d)
            self.assertEqual(loaded.rows[0]['snapshot'], expected)
            self.assertEqual(len(expected['horizons']['day']['evidence']), 110)
            self.assertEqual(expected['horizons']['day']['change'], -30)
            self.assertEqual(expected['senior']['stages']['critic']['model'], 'test-model')
            self.assertNotIn('PRIVATE', Path(c.path).read_text(encoding='utf-8'))

    def test_gate_transitions_are_logged_inside_outcome_sampling_window(self):
        with tempfile.TemporaryDirectory() as d:
            c = cal.Calibration(d)
            r = result()
            c.log(r, T0)
            c.log(r, T0 + 1)
            r['horizons']['day']['score'] = 51  # decay/quote noise waits for periodic sample
            c.log(r, T0 + 2)
            r['horizons']['day']['blocker_codes'] = [dict(code='SPREAD', kind='safety')]
            c.log(r, T0 + 3)
            c.log(r, T0 + 3 + cal.AUDIT_INTERVAL)
            rows = [json.loads(x) for x in Path(c.audit_path).read_text(encoding='utf-8').splitlines()]
            self.assertEqual(len(rows), 3)
            self.assertEqual(len(c.rows), 2)
            self.assertEqual(rows[1]['snapshot']['horizons']['day']['blocker_codes'][0]['code'], 'SPREAD')
            self.assertEqual(rows[1]['snapshot']['horizons']['day']['score'], 51)
            self.assertEqual(rows[2]['t'], T0 + 3 + cal.AUDIT_INTERVAL)

    def test_journal_survives_restart_and_calibration_row_limit(self):
        with tempfile.TemporaryDirectory() as d:
            c = cal.Calibration(d)
            with patch.object(cal, 'MAX_ROWS', 1):
                c.log(result(), T0)
                c.log(result(), T0 + 86400)
                self.assertEqual(len(c.rows), 1)
            cal.Calibration(d).log(result(), T0 + 86401)
            self.assertEqual(len(Path(c.audit_path).read_text(encoding='utf-8').splitlines()), 3)

    def test_journal_write_failure_is_reported_and_retryable(self):
        with tempfile.TemporaryDirectory() as d:
            c = cal.Calibration(d)
            with patch('builtins.open', side_effect=OSError('disk full')):
                with self.assertRaises(OSError): c.log(result(), T0)
            self.assertEqual(c.rows, [])
            self.assertEqual(c.last_audit, {})
            c.log(result(), T0)
            self.assertEqual(len(c.rows), 2)

    def test_legacy_outcome_records_remain_readable(self):
        with tempfile.TemporaryDirectory() as d:
            c = cal.Calibration(d)
            c.log(result(), T0)
            for row in c.rows: row.pop('snapshot')
            c._save()
            loaded = cal.Calibration(d)
            self.assertEqual(len(loaded.rows), 2)
            self.assertNotIn('snapshot', loaded.rows[0])

    def test_log_uses_nonoverlapping_horizons_and_survives_restart(self):
        with tempfile.TemporaryDirectory() as d:
            c = cal.Calibration(d)
            c.log(result(), T0); c.log(result(), T0 + 600)
            self.assertEqual(len(c.rows), 2)
            c.log(result(), T0 + 3700)
            self.assertEqual(len(c.rows), 2)
            c.log(result(), T0 + 86400)
            self.assertEqual(len(c.rows), 3)
            self.assertEqual(len(cal.Calibration(d).rows), 3)

    def test_resolution_and_hit_rate(self):
        with tempfile.TemporaryDirectory() as d:
            c = cal.Calibration(d)
            c.log(result(bias='BUY'), T0)
            self.assertEqual(c.resolve(fake_mt5(.0004, d, T0 + 86400 + 400), T0 + 86400 + 400), 1)   # day resolves, week still pending
            rep = c.report()
            self.assertEqual(rep['pending'], 1)
            self.assertEqual(rep['horizons']['day']['BUY']['hits'], 1)
            self.assertGreater(rep['horizons']['day']['BUY']['mean_edge'], 0)

    def test_wrong_direction_and_flat_are_counted_separately(self):
        with tempfile.TemporaryDirectory() as d:
            c = cal.Calibration(d)
            c.log(result(symbol='A', bias='SELL'), T0)
            c.log(result(symbol='B', bias='WAIT', lean='BUY'), T0)
            c.resolve(fake_mt5(.0004, d, T0 + 86400 + 400), T0 + 86400 + 400)
            rep = c.report()['horizons']['day']
            self.assertEqual(rep['SELL']['misses'], 1)
            self.assertEqual(rep['LEAN']['hits'], 1)
            with tempfile.TemporaryDirectory() as d2:
                flat = cal.Calibration(d2)
                flat.log(result(bias='BUY'), T0); flat.resolve(fake_mt5(0, d2, T0 + 86400 + 400), T0 + 86400 + 400)
                self.assertEqual(flat.report()['horizons']['day']['BUY']['flat'], 1)

    def test_unresolved_until_horizon_and_history_exist(self):
        with tempfile.TemporaryDirectory() as d:
            c = cal.Calibration(d)
            c.log(result(), T0)
            self.assertEqual(c.resolve(fake_mt5(.0004, d, T0 + 3600), T0 + 3600), 0)
            short = SimpleNamespace(TIMEFRAME_H1=1, copy_rates_range=lambda *a: [], **write_ea_heartbeat(d, T0 + 86400 + 400))
            self.assertEqual(c.resolve(short, T0 + 86400 + 400), 0)

    def test_selected_outcomes_never_train_live_weights(self):
        with tempfile.TemporaryDirectory() as d:
            c = cal.Calibration(d)
            self.assertEqual(c.weights(), {})
            for i in range(40):
                c.rows.append(dict(t=T0 + i, symbol='X', horizon='day', bias='BUY', lean=None, score=50,
                                   drivers=[dict(etype='policy', sign=1)], outcome=dict(move=.5, sign=1 if i % 10 else -1)))
            self.assertEqual(c.weights(), {})
            self.assertFalse(c.report()['adaptive_weights'])

    def test_wilson_interval_is_wide_for_small_samples(self):
        lo, hi = cal.wilson(3, 3)
        self.assertLess(lo, .5); self.assertEqual(hi, 1.0)

    def test_research_logs_assessments_and_reports_without_mt5(self):
        import threading
        import research
        info = SimpleNamespace(name='EURUSD', description='Euro / US Dollar', path='Forex', currency_base='EUR', currency_profit='USD', trade_mode=4)
        mt5 = SimpleNamespace(symbol_info=lambda n: info if n == 'EURUSD' else None)
        with tempfile.TemporaryDirectory() as d:
            lab = research.Research(d, mt5, {'connected': True}, threading.RLock())
            lab.news_assessment('EURUSD')
            self.assertEqual(len(lab.calibration.rows), 2)
            rep = lab.news_calibration()                      # mt5 stub has no rates: must degrade, not raise
            self.assertEqual(rep['logged'], 2); self.assertEqual(rep['resolved'], 0)


if __name__ == '__main__':
    unittest.main()
