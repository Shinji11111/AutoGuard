"""Regressions for the downloaded-tool integration, without external installs."""

import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('quality_check', ROOT / 'tools/quality_check.py')
quality = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(quality)


class QualityIntegrationTests(unittest.TestCase):
    def test_file_scope_stays_exact_for_both_tools(self):
        target = ROOT / 'src/tracker/live_replay.py'
        commands = quality.commands_for(target, Path('installed tools'), 'node')
        aislop = commands['aislop']
        self.assertEqual(aislop[aislop.index('scan') + 1], str(ROOT))
        self.assertEqual(aislop[aislop.index('--include') + 1], 'src/tracker/live_replay.py')
        slop = commands['slop-detector']
        self.assertEqual(slop[slop.index('scan') + 1], str(target))
        self.assertIn('--read-only', slop)
        self.assertIn('--no-history', slop)
        self.assertNotIn('review', slop)

    def test_private_vendored_and_external_targets_are_rejected(self):
        for target in ('src/tracker/data', 'third_party', 'build-output', '..'):
            with self.subTest(target=target), self.assertRaises(ValueError):
                quality.resolve_target(target)

    def test_child_environment_overrides_telemetry_without_changing_parent(self):
        with patch.dict(quality.os.environ, AISLOP_NO_TELEMETRY='0',
                        AI_SLOP_DETECTOR_TELEMETRY='on'):
            env = quality.scanner_environment()
            self.assertEqual(env['AISLOP_NO_TELEMETRY'], '1')
            self.assertEqual(env['AI_SLOP_DETECTOR_TELEMETRY'], 'off')
            self.assertEqual(quality.os.environ['AISLOP_NO_TELEMETRY'], '0')

    def run_report(self, payload, returncode=0):
        with tempfile.TemporaryDirectory(dir=ROOT / 'build-output') as directory:
            process = SimpleNamespace(stdout=json.dumps(payload), stderr='', returncode=returncode)
            with patch.object(quality.subprocess, 'run', return_value=process):
                return quality.run_engine('aislop', ['node'], Path(directory) / 'report.json', {}, 5)

    def test_empty_or_failed_scans_cannot_be_reported_completed(self):
        self.assertEqual(self.run_report({'error': 'Not a directory'})['status'], 'error')
        self.assertEqual(self.run_report({'score': 100, 'coverage': {'supportedFiles': 0}})['status'], 'unmeasured')
        self.assertEqual(self.run_report({'coverage': {'supportedFiles': 1}}, 1)['status'], 'error')

    def test_findings_and_missing_engines_remain_visible_after_success(self):
        report = {'score': 60, 'scoreable': True, 'coverage': {'supportedFiles': 1},
                  'engines': {'lint': {'skipped': True, 'skipReason': 'missing tools: ruff'}}}
        result = self.run_report(report)
        self.assertEqual(result['status'], 'completed')
        self.assertTrue(any('ruff' in note for note in result['notes']))

    def test_aislop_policy_exit_is_distinct_from_a_broken_tool(self):
        report = {'schemaVersion': '1', 'scoreable': True,
                  'coverage': {'supportedFiles': 1}, 'engines': {},
                  'summary': {'errors': 3}}
        result = self.run_report(report, returncode=1)
        self.assertEqual(result['status'], 'completed')
        self.assertTrue(result['policy_failed'])

    def test_timeout_and_invalid_output_are_errors(self):
        with tempfile.TemporaryDirectory(dir=ROOT / 'build-output') as directory:
            output = Path(directory) / 'report.json'
            with patch.object(quality.subprocess, 'run', side_effect=subprocess.TimeoutExpired('scan', 1)):
                self.assertEqual(quality.run_engine('aislop', ['scan'], output, {}, 1)['status'], 'error')
            process = SimpleNamespace(stdout='not JSON', stderr='failure', returncode=0)
            with patch.object(quality.subprocess, 'run', return_value=process):
                self.assertEqual(quality.run_engine('aislop', ['scan'], output, {}, 1)['status'], 'error')

    def test_partial_directory_failures_are_not_completed_checks(self):
        report = {'total_files': 2, 'scan_coverage': {
            'analyzed': {'total': 1}, 'failed': {'total': 1}}}
        self.assertEqual(quality.assess_report('slop-detector', report, 0)['status'], 'error')
        report['scan_coverage'] = {'analyzed': {'total': 0}, 'failed': {'total': 0}}
        self.assertEqual(quality.assess_report('slop-detector', report, 0)['status'], 'unmeasured')


if __name__ == '__main__':
    unittest.main()
