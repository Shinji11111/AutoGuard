import csv
import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src' / 'tracker'))
import journal
import sheets_sync
import tracker


class StopLoop(BaseException):
    pass


class SourceReviewTests(unittest.TestCase):
    def test_unrelated_terminal_does_not_start_configured_terminal(self):
        with patch.dict(tracker.CFG, terminal_path=r'C:\BrokerA\terminal64.exe'):
            for paths, expected in (([r'C:\BrokerB\terminal64.exe'], False),
                                    (r'c:\brokera\terminal64.exe', True), (None, False)):
                with patch.object(tracker.subprocess, 'run', return_value=NS(returncode=0, stdout=json.dumps(paths))):
                    self.assertEqual(tracker.mt5_running(), expected)

    def test_float_tracking_start_is_saved_before_any_loss(self):
        fl = {}
        with patch.object(tracker, 'jsave') as save, patch.object(tracker.time, 'time', return_value=1000):
            tracker.track_float(123, NS(balance=100, equity=100), fl)
            save.assert_called_once()
            self.assertEqual(fl['since'], 1000)
            save.reset_mock()
            tracker.track_float(123, NS(balance=100, equity=100), fl)
            save.assert_not_called()

    def test_poll_failure_clears_old_live_account(self):
        class FailingBroker:
            def account_info(self): return NS(login=123)
            def positions_get(self): raise OSError('connector disconnected')
            def shutdown(self): pass
        with patch.object(tracker, 'mt5', FailingBroker()), \
             patch.dict(tracker.S, connected=True, live={'login': 999}, algo=True), \
             patch.object(tracker.time, 'sleep', side_effect=StopLoop), \
             patch.object(tracker.logging, 'exception'):
            with self.assertRaises(StopLoop): tracker.poll_loop()
            self.assertFalse(tracker.S['connected'])
            self.assertIsNone(tracker.S['live'])
            self.assertIsNone(tracker.S['algo'])

    def test_bad_excursion_does_not_poison_valid_plan(self):
        with tempfile.TemporaryDirectory() as folder:
            row = [4, 12, 'TEST', 100, 'Pullback', 4, 1, 'entry fill', 100, 98, 104, 207, 2, 1, .1, 7, 1, 123, 'TestBroker']
            with (Path(folder) / 'AG4.123.1840884500.12.plan.csv').open('w', newline='') as f:
                csv.writer(f).writerow(row)
            for invalid in ('nan', 'inf', '-1'):
                with (Path(folder) / 'AG4.123.1840884500.12.excursion.csv').open('w', newline='') as f:
                    csv.writer(f).writerow([invalid, 3, 100, 300, .5, 1.5, 'sampled live ticks', 0])
                plan = journal.read_ea(folder, 123, 12, 'TestBroker')
                self.assertEqual(plan['initial_risk'], 207)
                self.assertEqual(plan['exit_mode'], 'trail')
                self.assertNotIn('mae_price', plan)
                json.dumps(plan, allow_nan=False)
            for login, pid, server in ((None,12,'TestBroker'), (123,None,'TestBroker'),
                                       (0,12,'TestBroker'), (123,12,None), (123,12,'')):
                self.assertEqual(journal.read_ea(folder, login, pid, server), {})

    def run_sync(self, folder, dirty, analysis, post):
        state = {'live': None}
        with patch.object(sheets_sync, 'post', side_effect=post), \
             patch.object(sheets_sync.time, 'sleep', side_effect=StopLoop):
            with self.assertRaises(StopLoop):
                sheets_sync.loop({'sheets_url': 'unused', 'sheets_token': 'test'}, state,
                                 {'123': {'balance': 100}}, dirty, threading.RLock(), analysis, folder)

    def test_sync_preserves_update_arriving_during_upload(self):
        with tempfile.TemporaryDirectory() as folder:
            dirty = {'123'}
            data = dict(stats={}, trades=[], curve=[], meta={'login': 123})
            self.run_sync(folder, dirty, lambda *args: data, lambda *args: dirty.add('123'))
            self.assertEqual(dirty, {'123'})

    def test_sync_retries_failed_upload_and_sees_older_review_edit(self):
        with tempfile.TemporaryDirectory() as folder:
            dirty = {'123'}
            data = dict(stats={}, trades=[{'id': i} for i in range(6)], curve=[], meta={'login': 123})
            def fail(*args): raise OSError('offline')
            self.run_sync(folder, dirty, lambda *args: data, fail)
            self.assertEqual(dirty, {'123'})
            uploads = []
            self.run_sync(folder, dirty, lambda *args: data, lambda *args: uploads.append(args))
            self.assertFalse(dirty)
            data['trades'][5]['setup'] = 'Edited older review'
            self.run_sync(folder, dirty, lambda *args: data, lambda *args: uploads.append(args))
            self.assertEqual(len(uploads), 2)


if __name__ == '__main__':
    unittest.main()
