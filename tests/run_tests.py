#!/usr/bin/env python3
"""
run_tests.py — test runner for the Hexe restoration.

Runs, in order:
  1. validate_project.py   — structure, hashes, wiring, backups
  2. security_scan.py      — content / filesystem / persistence surface
  3. simulate_sensors.py   — offline simulation of the sensor scripts
  4. simulate_connection.py— offline simulation of the connection scripts

Aggregates the per-suite JSON results into ``test-results.json`` and prints a
summary table.

Concurrency-safe: each invocation collects its suites' results in its own
private temporary directory (passed down via HEXE_RESULTS_DIR) and only then
publishes the result files into this folder with atomic replace.  Two runners
started at the same time therefore cannot delete, overwrite or half-read each
other's results; the last run to finish simply publishes its own complete
summary.

Usage:  py run_tests.py
Exit code 0 = all suites passed; non-zero = failures.
"""
import glob
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
SUITES = ['validate_project.py', 'security_scan.py', 'simulate_sensors.py',
          'simulate_connection.py']
DAILY = os.path.join(os.path.dirname(HERE), 'daily-use', 'Hexe - Daily Use.EZB')


def sha256(path):
    return hashlib.sha256(open(path, 'rb').read()).hexdigest().upper()


def publish(text, path):
    """Write *text* to *path* via a unique temp file + atomic rename."""
    tmp = '%s.%d.tmp' % (path, os.getpid())
    with open(tmp, 'w', encoding='utf-8') as fh:
        fh.write(text)
    os.replace(tmp, path)


def main():
    run_dir = tempfile.mkdtemp(prefix='hexe-tests-')
    try:
        env = dict(os.environ)
        env['HEXE_RESULTS_DIR'] = run_dir

        print('Hexe restoration test suite\n' + '=' * 60)
        crashed = []
        for suite in SUITES:
            print('\n>>> %s' % suite)
            r = subprocess.run([sys.executable, os.path.join(HERE, suite)],
                               cwd=HERE, env=env)
            if r.returncode != 0:
                crashed.append(suite)

        suites = []
        for path in sorted(glob.glob(os.path.join(run_dir, 'results-*.json'))):
            with open(path, encoding='utf-8') as fh:
                suites.append(json.load(fh))

        total = sum(s['total'] for s in suites)
        passed = sum(s['passed'] for s in suites)
        failed = sum(s['failed'] for s in suites)
        skipped = sum(s['skipped'] for s in suites)
        runnable = passed + failed
        rate = (100.0 * passed / runnable) if runnable else 0.0

        print('\n' + '=' * 60)
        print('%-22s %6s %6s %6s %8s' % ('suite', 'tests', 'pass', 'fail', 'skipped'))
        for s in suites:
            print('%-22s %6d %6d %6d %8d'
                  % (s['suite'], s['total'], s['passed'], s['failed'], s['skipped']))
        print('-' * 60)
        print('%-22s %6d %6d %6d %8d' % ('TOTAL', total, passed, failed, skipped))
        print('Pass rate (passed / runnable): %.1f%%  (%d/%d)'
              % (rate, passed, runnable))

        payload = {
            'generated_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
            'python': platform.python_version(),
            'platform': platform.platform(),
            'inputs': {
                'daily_use_sha256': sha256(DAILY),
                'tests_sha256': {os.path.basename(p): sha256(p)
                                 for p in sorted(glob.glob(os.path.join(HERE, '*.py')))},
            },
            'suites': suites,
            'totals': {
                'suites': len(suites),
                'tests': total,
                'passed': passed,
                'failed': failed,
                'skipped': skipped,
                'pass_rate': round(rate, 1),
            },
        }

        # Publish this run's own results (never anything deleted or written by
        # another runner).  Each file is replaced atomically.
        for path in sorted(glob.glob(os.path.join(run_dir, 'results-*.json'))):
            with open(path, encoding='utf-8') as fh:
                publish(fh.read(), os.path.join(HERE, os.path.basename(path)))
        publish(json.dumps(payload, indent=2, ensure_ascii=False),
                os.path.join(HERE, 'test-results.json'))

        if crashed:
            print('\nSUITE RESULT: %d of %d suite(s) FAILED: %s'
                  % (len(crashed), len(SUITES), ', '.join(crashed)))
            sys.exit(1)
        if failed:
            print('\nSUITE RESULT: %d test(s) failed' % failed)
            sys.exit(1)
        print('\nSUITE RESULT: all %d suites passed' % len(SUITES))
    finally:
        shutil.rmtree(run_dir, ignore_errors=True)


if __name__ == '__main__':
    main()
