import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src' / 'tracker'))
import tracker


class TerminalSelectionTests(unittest.TestCase):
    def test_switch_clears_live_data_and_detaches_without_launching_or_trading(self):
        with tempfile.TemporaryDirectory() as folder:
            exe = Path(folder) / 'terminal64.exe'
            exe.touch()
            state = dict(connected=True, live={'login': 123}, login=123, algo=True)
            api = Mock()
            with patch.object(tracker, 'CFG', {'terminal_path': 'old'}), patch.object(tracker, 'S', state), patch.object(tracker, 'mt5', api):
                self.assertTrue(tracker.select_terminal(str(exe))['ok'])
                self.assertEqual(tracker.CFG['terminal_path'], str(exe))
                self.assertFalse(state['connected'])
                self.assertIsNone(state['live'])
                self.assertIsNone(state['login'])
                tracker.select_terminal(str(exe))
                self.assertEqual(api.mock_calls, [unittest.mock.call.shutdown()])

    def test_invalid_terminal_does_not_detach_current_session(self):
        api = Mock()
        with patch.object(tracker, 'mt5', api):
            for path in ('relative/terminal64.exe', None, 'missing.exe'):
                with self.assertRaises(ValueError):
                    tracker.select_terminal(path)
            self.assertEqual(api.mock_calls, [])

    def test_portable_mode_is_only_used_for_managed_sessions(self):
        with tempfile.TemporaryDirectory() as appdata, patch.dict(os.environ, {'APPDATA': appdata}):
            exe = os.path.join(appdata, 'AutoGuard', 'terminals', 'demo', 'terminal64.exe')
            self.assertTrue(tracker.connection_arguments(exe)['portable'])
            other = os.path.join(appdata, 'AutoGuard', 'terminals-other', 'terminal64.exe')
            self.assertNotIn('portable', tracker.connection_arguments(other))
            self.assertEqual(tracker.connection_arguments(''), {})
