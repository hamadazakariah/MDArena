#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Run MDArena grading-fix tests and write MDARENA_GRADING_TEST_RESULTS.json.

Stdlib only. Works on Python 3.10 and 3.12.
"""
from __future__ import annotations

import json
import sys
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

RESULTS = ROOT / "MDARENA_GRADING_TEST_RESULTS.json"


class JSONResult(unittest.TextTestResult):
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.records = []
        self._start = {}

    def startTest(self, test):
        self._start[test.id()] = time.monotonic()
        super().startTest(test)

    def _rec(self, test, outcome, message=""):
        self.records.append({
            "id": test.id(),
            "outcome": outcome,
            "duration_s": round(time.monotonic() - self._start.get(test.id(), time.monotonic()), 4),
            "message": (message or "")[-1500:],
        })

    def addSuccess(self, test):
        super().addSuccess(test)
        self._rec(test, "passed")

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self._rec(test, "failed", self._exc_info_to_string(err, test))

    def addError(self, test, err):
        super().addError(test, err)
        self._rec(test, "error", self._exc_info_to_string(err, test))


def main() -> int:
    loader = unittest.TestLoader()
    # Discover both test_grading_fixes.py and test_edge_cases.py.
    suite = loader.discover(str(HERE), pattern="test_*.py", top_level_dir=str(ROOT))
    runner = unittest.TextTestRunner(resultclass=JSONResult, verbosity=2, stream=sys.stdout)
    t0 = time.monotonic()
    result = runner.run(suite)
    duration = round(time.monotonic() - t0, 2)

    payload = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "python": sys.version.split()[0],
        "executable": sys.executable,
        "total": result.testsRun,
        "passed": sum(1 for r in result.records if r["outcome"] == "passed"),
        "failed": len(result.failures),
        "errors": len(result.errors),
        "all_passed": result.wasSuccessful(),
        "duration_s": duration,
        "tests": result.records,
    }
    RESULTS.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\n" + "=" * 60)
    print(f"GRADING TESTS: {payload['total']} | PASSED: {payload['passed']} | "
          f"FAILED: {payload['failed']} | ERRORS: {payload['errors']} | {duration}s")
    print(f"JSON: {RESULTS}")
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
