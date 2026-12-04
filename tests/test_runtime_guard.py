import json
import sys
import tempfile
import unittest
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src' / 'tracker'))
import runtime_guard
import tracker


class RuntimeTests(unittest.TestCase):
    def test_duplicate_backend_cannot_acquire_same_port_until_owner_exits(self):
        with tempfile.TemporaryDirectory() as folder:
            owner = runtime_guard.acquire(folder, 8765)
            self.assertIsNotNone(owner)
            self.assertIsNone(runtime_guard.acquire(folder, 8765))
            owner.close()
            successor = runtime_guard.acquire(folder, 8765)
            self.assertIsNotNone(successor)
            successor.close()

    def test_concurrent_account_saves_leave_complete_json_and_no_temp_files(self):
        with tempfile.TemporaryDirectory() as folder:
            path = str(Path(folder) / 'account.json')
            with ThreadPoolExecutor(max_workers=8) as pool:
                list(pool.map(lambda i: tracker.jsave(path, {'value': i}), range(40)))
            self.assertIn(json.loads(Path(path).read_text())['value'], range(40))
            self.assertEqual([p.name for p in Path(folder).iterdir()], ['account.json'])
