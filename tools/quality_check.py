"""Run the installed local analyzers against AutoGuard source without Git."""

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
SLOP_EXTENSIONS = {'.py', '.js', '.jsx', '.ts', '.tsx', '.go', '.rs'}
MANUAL_EXTENSIONS = {'.mq5', '.mqh', '.ps1', '.bat', '.html', '.css', '.gs'}
EXCLUDED_PARTS = {'third_party', 'build-output', 'graphify-out', '__pycache__', 'node_modules', '.git'}


def resolve_target(value):
    target = (ROOT / value).resolve()
    if not target.is_relative_to(ROOT) or not target.exists():
        raise ValueError(f'Target must exist inside this project: {value}')
    relative = target.relative_to(ROOT)
    if (EXCLUDED_PARTS.intersection(relative.parts)
            or target.is_relative_to(ROOT / 'src/tracker/data')
            or target == ROOT / 'src/tracker/config.json'
            or target.name == 'chart.umd.min.js'):
        raise ValueError(f'Generated, private or vendored target excluded: {value}')
    return target


def commands_for(target, tool_root, node):
    relative = target.relative_to(ROOT).as_posix()
    include = relative if target.is_file() else f'{relative}/**'
    if target == ROOT:
        include = '**'
    aislop = [node, str(tool_root / 'node_modules/aislop/dist/cli.js'),
              'scan', str(ROOT), '--include', include, '--json']
    # Upstream review(file) scans its whole parent directory. scan is exact and
    # read-only; it also avoids fabricated introduced/inherited labels in ZIPs.
    slop = [str(tool_root / 'slop-venv/Scripts/python.exe'), '-m',
            'slop_detector.cli', 'scan', str(target), '--format', 'json',
            '--read-only', '--no-history', '--config', str(ROOT / '.slopconfig.yaml')]
    if 'tests' in target.relative_to(ROOT).parts:
        slop.append('--include-tests')
    return {'aislop': aislop, 'slop-detector': slop}


def scanner_environment():
    return dict(os.environ, AISLOP_NO_TELEMETRY='1', AISLOP_NO_HISTORY='1',
                AISLOP_NO_UPDATE_NOTIFIER='1', AI_SLOP_DETECTOR_TELEMETRY='off',
                PYTHONIOENCODING='utf-8')


def coverage_notes(engine, report):
    notes = []
    if engine == 'aislop':
        for name, detail in report.get('engines', {}).items():
            if detail.get('skipped'):
                notes.append(f'{name}: {detail.get("skipReason", "skipped")}')
        if not report.get('scoreable') or not report.get('coverage', {}).get('supportedFiles'):
            notes.append('No scoreable supported files; this is not a passing check.')
    else:
        ml = report.get('ml_scoring', {})
        if ml and ml.get('status') != 'available':
            notes.append(f'ML scoring: {ml.get("status")}; deterministic checks only.')
        coverage = report.get('scan_coverage', {})
        if coverage:
            notes.append(f'See scan_coverage for exclusions and unsupported files: {coverage}')
        notes.append('No Git attribution is claimed; this is a source scan.')
    return notes


def assess_report(engine, report, exit_code):
    # aislop uses exit 1 for a completed scan whose findings fail its policy.
    # Its fatal errors instead emit an error object (or no usable scan schema).
    scan_payload = engine == 'aislop' and 'schemaVersion' in report and 'engines' in report
    if exit_code != 0 and not (exit_code == 1 and scan_payload):
        return {'status': 'error', 'error': 'Scanner exited unsuccessfully; inspect logs.'}
    if engine == 'aislop':
        count = report.get('coverage', {}).get('supportedFiles', 0)
    elif 'file_path' in report:
        count = 1
    else:
        coverage = report.get('scan_coverage', {})
        count = coverage.get('analyzed', {}).get('total', report.get('total_files', 0))
        if coverage.get('failed', {}).get('total'):
            return {'status': 'error', 'error': 'Some files failed analysis; inspect scan_coverage.'}
    if report.get('pattern_errors') or report.get('status') == 'error':
        return {'status': 'error', 'error': 'Analyzer reported an analysis failure; inspect report.'}
    return dict(status='completed' if count else 'unmeasured',
                analyzed_files=count, policy_failed=exit_code == 1,
                notes=coverage_notes(engine, report))


def run_engine(engine, command, output, env, timeout):
    record = {'engine': engine, 'command': command}
    try:
        process = subprocess.run(command, cwd=ROOT, env=env, capture_output=True,
                                 text=True, encoding='utf-8', errors='replace',
                                 timeout=timeout, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return dict(record, status='error', error=str(exc))
    output.with_suffix('.stdout.log').write_text(process.stdout, encoding='utf-8')
    output.with_suffix('.stderr.log').write_text(process.stderr, encoding='utf-8')
    record.update(exit_code=process.returncode, report=str(output))
    try:
        report = json.loads(process.stdout)
        if not isinstance(report, dict) or report.get('error'):
            raise ValueError('Scanner returned an error payload or non-object JSON.')
    except (ValueError, TypeError) as exc:
        return dict(record, status='error', error=f'No usable JSON report: {exc}')
    output.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding='utf-8')
    record.update(assess_report(engine, report, process.returncode))
    return record


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('targets', nargs='*', default=['src'],
                        help='Project-relative file(s) or folder(s); default: src')
    parser.add_argument('--tool-root', type=Path,
                        default=Path(os.environ.get('USERPROFILE', str(Path.home()))) / '.codex/tools/quality')
    parser.add_argument('--timeout', type=int, default=180, help='Seconds per scanner')
    args = parser.parse_args(argv)
    if args.timeout <= 0:
        parser.error('--timeout must be greater than zero')
    try:
        targets = [resolve_target(value) for value in args.targets]
    except ValueError as exc:
        parser.error(str(exc))
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    output = ROOT / 'build-output/quality' / stamp
    output.mkdir(parents=True)
    records = []
    node = shutil.which('node') or 'node'
    for index, target in enumerate(targets):
        for engine, command in commands_for(target, args.tool_root.resolve(), node).items():
            label = f'{index + 1}-{engine}'
            print(f'Checking {target.relative_to(ROOT)} with {engine}...', flush=True)
            if engine == 'slop-detector' and target.is_file() and target.suffix.lower() not in SLOP_EXTENSIONS:
                record = {'engine': engine, 'status': 'unsupported',
                          'notes': [f'No {target.suffix} analyzer; manual/project checks required.']}
            else:
                record = run_engine(engine, command, output / f'{label}.json',
                                    scanner_environment(), args.timeout)
            record['target'] = str(target.relative_to(ROOT))
            records.append(record)
            print(f'  {record["status"]}', flush=True)
    summary = {'schema_version': 1, 'results': records,
               'notes': ['Completed means the scanner ran, not that source is correct or findings are resolved.',
                         'Review raw reports, skipped engines, coverage and ML availability.',
                         'MQL5/PowerShell/batch/HTML/CSS/Apps Script need manual and project checks.'],
               'manual_review_extensions': sorted(MANUAL_EXTENSIONS)}
    summary_path = output / 'summary.json'
    summary_path.write_text(json.dumps(summary, indent=2), encoding='utf-8')
    print(f'Reports: {summary_path}')
    return 2 if any(r['status'] != 'completed' for r in records) else 0


if __name__ == '__main__':
    sys.exit(main())
