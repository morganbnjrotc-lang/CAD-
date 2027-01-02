# SPDX-License-Identifier: LGPL-2.1-or-later
"""Checks on the GUI test runner (tools/test/run_gui_suites.py). No FreeCAD build needed.

Run from the repo root:
    pixi run python -m unittest discover -s tools/repo_tests -v

FreeCAD can crash after the last test, while it shuts down (e.g. Python still holding a FreeCAD widget
that FreeCAD destroys late). Its exit code was then sometimes 0, so the runner reads FreeCAD's own
crash messages too.
"""

import subprocess
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools" / "test"))
sys.path.insert(0, str(REPO / "tools" / "bench"))

import run_gui_suites  # noqa: E402

PASSED = "Ran 5 tests in 0.9s\n\nOK\nSystem exit\n"


class CrashAtExit(unittest.TestCase):
    def test_a_clean_run_keeps_its_exit_code(self):
        self.assertEqual(run_gui_suites.verdict(PASSED, 0), 0)
        self.assertEqual(run_gui_suites.verdict("FAILED (failures=1)\n", 1), 1)

    def test_an_abort_fails_the_run_even_with_exit_code_0(self):
        output = PASSED + "Abnormal program termination...\n<Exception> Break signal occurred\n"
        self.assertNotEqual(run_gui_suites.verdict(output, 0), 0)

    def test_an_access_violation_fails_the_run(self):
        self.assertNotEqual(run_gui_suites.verdict(PASSED + "Illegal storage access...\n", 0), 0)

    def test_a_fatal_python_error_fails_the_run(self):
        self.assertNotEqual(run_gui_suites.verdict(PASSED + "Fatal Python error: Aborted\n", 0), 0)


class NoTestsRan(unittest.TestCase):
    """A suite that doesn't load (a syntax error in a test module) prints its traceback and runs nothing, and
    FreeCAD exited 0: the run passed (found 2026-12-13)."""

    def test_a_suite_that_did_not_load_fails_the_run(self):
        output = ("Traceback (most recent call last):\n  ...\n<class 'SyntaxError'>: unterminated f-string literal\n"
                  "Migrating Start Workbench to Start command... done.\n")
        self.assertNotEqual(run_gui_suites.verdict(output, 0), 0)

    def test_no_tests_fails_the_run(self):
        self.assertNotEqual(run_gui_suites.verdict("Ran 0 tests in 0.000s\n\nOK\n", 0), 0)


# Two tests as a GUI suite runs them (TestApp.RunConfiguredTextTest): one fails, then FreeCAD is killed in the next.
KILLED_AFTER_A_FAILURE = """
import importlib.util, os, sys, unittest
spec = importlib.util.spec_from_file_location("stacks", sys.argv[1])
spec.loader.exec_module(importlib.util.module_from_spec(spec))

class Two(unittest.TestCase):
    def test_1_fails(self):
        self.assertEqual(0, 1, "the pattern was not made")
    def test_2_error(self):
        raise ValueError("no such hole")
    def test_3_killed(self):
        sys.stdout.flush()
        os._exit(1)

unittest.TextTestRunner(stream=sys.stdout, verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Two))
"""


class WhyATestFailed(unittest.TestCase):
    """unittest says why a test failed after the last one. Cut off at its time limit on GitHub (2027-01-02), the
    modeling suite's log had a FAIL and no reason for it."""

    def test_said_at_once_in_a_run_killed_later(self):
        stacks = REPO / "src" / "Mod" / "Studio" / "StudioTests" / "gui" / "stacks.py"
        out = subprocess.run([sys.executable, "-c", KILLED_AFTER_A_FAILURE, str(stacks)],
                             capture_output=True, text=True, timeout=60).stdout
        self.assertIn("test_1_fails", out)
        self.assertNotIn("Ran ", out, "it wasn't cut off")
        self.assertIn("AssertionError: 0 != 1 : the pattern was not made", out)
        self.assertIn("ValueError: no such hole", out)


class WhereItWas(unittest.TestCase):
    """A run killed at its time limit ends with where it was, as last written (docs/BASELINE.md said so; it didn't)."""

    def test_the_last_stacks_only(self):
        each = "Timeout (0:04:00)!\nThread 0x1 (most recent call first):\n  File \"{}\", line 1 in test\n"
        told = run_gui_suites.last_stacks(each.format("test_a.py") + each.format("test_b.py"))
        self.assertIn("test_b.py", told)
        self.assertNotIn("test_a.py", told)

    def test_none_written_yet(self):
        self.assertEqual(run_gui_suites.last_stacks(""), "")


class LogName(unittest.TestCase):
    """The log is named after the suites run. 24 modules' names joined made a path past Windows' 260 characters: the
    run's log couldn't be written and the runner ended on a traceback after the tests (found 2026-12-13)."""

    def test_a_few_suites_are_named_in_full(self):
        self.assertEqual(run_gui_suites.log_name(["TestStudioGui"]), "TestStudioGui")
        self.assertEqual(run_gui_suites.log_name(["TestStudioGui", "TestStudioModelingGui"]),
                         "TestStudioGui+TestStudioModelingGui")

    def test_many_modules_are_named_by_the_first_and_how_many_more(self):
        modules = [f"StudioTests.gui.test_module_{n}" for n in range(24)]
        name = run_gui_suites.log_name(modules)
        self.assertEqual(name, "StudioTests.gui.test_module_0+23-more")
        self.assertLess(len(str(REPO / "build" / "test-logs" / (name + ".stacks.txt"))), 200)


if __name__ == "__main__":
    unittest.main()
