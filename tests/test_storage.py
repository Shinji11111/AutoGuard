import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src' / 'tracker'))
import tracker


class StorageTests(unittest.TestCase):
    def test_identical_risk_poll_is_clean_but_changed_plan_is_saved(self):
        position = SimpleNamespace(type=0, identifier=12, price_open=100.0, sl=0, tp=0)
        mt5 = SimpleNamespace(terminal_info=lambda: SimpleNamespace(data_path='test'))
        risk = {}
        with patch.object(tracker, 'mt5', mt5), patch.object(tracker.journal, 'read_ea',
                return_value=dict(initial_risk=10, original_entry=100)) as read:
            self.assertTrue(tracker.snap_positions([position], risk, 'TestBroker'))
            self.assertFalse(tracker.snap_positions([position], risk, 'TestBroker'))
            read.return_value = dict(initial_risk=12, original_entry=100)
            self.assertTrue(tracker.snap_positions([position], risk, 'TestBroker'))
            self.assertEqual(risk['12']['risk'], 12)


if __name__ == '__main__':
    unittest.main()
