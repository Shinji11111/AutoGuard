import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src' / 'tracker'))
import tracker


class TrackerLifecycleTests(unittest.TestCase):
    def test_terminal_close_allows_immediate_dashboard_reopen(self):
        with tempfile.TemporaryDirectory() as folder:
            stamp = str(Path(folder) / 'last_open.stamp')
            Path(stamp).touch()
            post = Mock()
            user32 = SimpleNamespace(PostMessageW=post)
            state = {'ui': tracker.time.time()}
            with patch.object(tracker, 'STAMP', stamp), patch.object(tracker, 'S', state), \
                 patch.object(tracker, 'find_window', return_value=(123, True)), \
                 patch('ctypes.windll', SimpleNamespace(user32=user32)):
                self.assertTrue(tracker.close_window())
                post.assert_called_once_with(123, 0x0010, 0, 0)
                self.assertFalse(os.path.exists(stamp))
                self.assertEqual(state['ui'], 0)
                with patch.object(tracker, 'find_window', return_value=(None, True)), \
                     patch.object(tracker, 'CFG', dict(auto_open=True, open_as_app=False)), \
                     patch.object(tracker.webbrowser, 'open') as browser:
                    tracker.open_dashboard(force=True)
                    browser.assert_called_once_with(tracker.URL)

    def test_no_dashboard_does_not_change_state(self):
        state = {'ui': 42}
        with patch.object(tracker, 'S', state), patch.object(tracker, 'find_window', return_value=(None, True)):
            self.assertFalse(tracker.close_window())
            self.assertEqual(state['ui'], 42)
