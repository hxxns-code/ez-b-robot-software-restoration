#!/usr/bin/env python3
"""harness.py — shared test recorder for the Hexe offline suite.

Every check is a named, numbered test case with one expected outcome.  Results
are written to ``results-<suite>.json`` so ``run_tests.py`` can aggregate exact
pass/fail/skip counts instead of counting printed lines.

Counting rules (kept deliberately conservative):

* one ``check()`` call = **one test** (one behaviour, one expected result);
* loops over files register one test per file, because each file is a distinct
  subject with its own result;
* ``skip()`` marks a requirement that cannot be executed here (usually physical
  hardware) and is reported separately — it is never counted as a pass.

Pass rate is ``passed / (passed + failed)``; skipped tests are excluded from the
denominator and reported on their own.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
# run_tests.py sets this to a private per-run temp directory so that two
# concurrent runners cannot overwrite or delete each other's result files.
# Direct invocation of a suite keeps writing to the script directory.
RESULTS_DIR = os.environ.get('HEXE_RESULTS_DIR') or HERE


class Recorder:
    def __init__(self, suite):
        self.suite = suite
        self.results = []

    def check(self, test_id, name, condition, detail='', kind='automated'):
        status = 'passed' if condition else 'failed'
        self.results.append({
            'id': test_id,
            'suite': self.suite,
            'name': name,
            'status': status,
            'detail': str(detail),
            'kind': kind,
        })
        mark = 'ok:  ' if condition else 'FAIL:'
        line = '  %s [%s] %s' % (mark, test_id, name)
        if detail:
            line += '  (%s)' % detail
        print(line)
        return bool(condition)

    def skip(self, test_id, name, reason, kind='hardware'):
        self.results.append({
            'id': test_id,
            'suite': self.suite,
            'name': name,
            'status': 'skipped',
            'detail': reason,
            'kind': kind,
        })
        print('  skip: [%s] %s  (%s)' % (test_id, name, reason))

    def finish(self):
        passed = sum(1 for r in self.results if r['status'] == 'passed')
        failed = sum(1 for r in self.results if r['status'] == 'failed')
        skipped = sum(1 for r in self.results if r['status'] == 'skipped')
        total = len(self.results)
        runnable = passed + failed
        rate = (100.0 * passed / runnable) if runnable else 0.0
        payload = {
            'suite': self.suite,
            'total': total,
            'passed': passed,
            'failed': failed,
            'skipped': skipped,
            'pass_rate': round(rate, 1),
            'results': self.results,
        }
        out = os.path.join(RESULTS_DIR, 'results-%s.json' % self.suite)
        # Write-then-rename so a concurrent reader never sees a partial file.
        tmp = '%s.%d.tmp' % (out, os.getpid())
        with open(tmp, 'w', encoding='utf-8') as fh:
            json.dump(payload, fh, indent=2, ensure_ascii=False)
        os.replace(tmp, out)
        print('  -- %s: %d passed, %d failed, %d skipped '
              '(%d tests, %.1f%% pass rate)'
              % (self.suite, passed, failed, skipped, total, rate))
        if failed:
            print('RESULT: %d test(s) FAILED' % failed)
            sys.exit(1)
        print('RESULT: all tests passed')
