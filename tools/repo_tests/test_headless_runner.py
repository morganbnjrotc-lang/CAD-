# SPDX-License-Identifier: LGPL-2.1-or-later
"""Checks on the headless test runner (tools/test/run_headless_suites.py). No FreeCAD build needed.

A failure whose message had a ⌀ in it couldn't be printed: the script inside FreeCAD ended there, before it set its exit
code, and the run passed with a failing test (found 2027-01-01).
"""

import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools" / "test"))

import run_headless_suites  # noqa: E402


class Verdict(unittest.TestCase):
    def test_a_run_that_said_it_passed(self):
        self.assertEqual(run_headless_suites.verdict("STUDIO_SUITE_SUMMARY ran=3 failures=0 errors=0 skipped=1\n", 0), 0)

    def test_a_run_that_ended_before_its_summary_fails(self):
        self.assertNotEqual(run_headless_suites.verdict("FAIL: test_a_hole\n", 0), 0)

    def test_failures_or_no_tests_fail_whatever_the_exit_code(self):
        for summary in ("ran=3 failures=1 errors=0", "ran=3 failures=0 errors=2", "ran=0 failures=0 errors=0"):
            self.assertNotEqual(run_headless_suites.verdict(f"STUDIO_SUITE_SUMMARY {summary} skipped=0\n", 0), 0)

    def test_a_crash_keeps_its_exit_code(self):
        self.assertEqual(run_headless_suites.verdict("", 3221225477), 3221225477)


if __name__ == "__main__":
    unittest.main()
