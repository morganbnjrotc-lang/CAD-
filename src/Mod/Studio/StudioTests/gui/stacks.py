# SPDX-License-Identifier: LGPL-2.1-or-later
"""Where a hung GUI test is stuck (docs/BASELINE.md: TestStudioModelingGui hung now and then, killed after 1500 s with
nothing to say where). When tools/test/run_gui_suites.py sets STUDIO_STACKS_FILE, Python's faulthandler writes every
thread's stack to that file every STUDIO_STACKS_EVERY seconds (240 by default); the runner shows the last of it
when it has to kill FreeCAD. Imported by each GUI suite module first.

Also why a test failed, said as it fails: unittest says it after the last test, which a run killed at its time limit
never reaches (GitHub, 2027-01-02: a FAIL, and no reason in the log). FreeCAD's output to a file or a program is held
back in blocks of 4 KB, and the last one was lost too: out as each test starts."""

import ctypes
import faulthandler
import os
import sys
import unittest

_file = None


def start():
    global _file
    path = os.environ.get("STUDIO_STACKS_FILE")
    if not path or _file is not None:
        return
    _file = open(path, "w", encoding="utf-8")  # kept open for the run: faulthandler writes to its descriptor
    faulthandler.dump_traceback_later(int(os.environ.get("STUDIO_STACKS_EVERY", "240")), repeat=True, file=_file)


def _out_now():
    sys.stdout.flush()  # in FreeCAD as far as its own output (C's)
    if os.name == "nt":
        ctypes.cdll.ucrtbase.fflush(None)


def _each_test_shows():
    usual = unittest.TextTestResult.startTest

    def start_test(self, test):
        usual(self, test)
        _out_now()

    unittest.TextTestResult.startTest = start_test


def _said_at_once(name, kept):
    """TextTestResult's `name` (addFailure, addError), printing at once what it adds to its list `kept`."""
    usual = getattr(unittest.TextTestResult, name)

    def add(self, test, err):
        usual(self, test, err)
        self.stream.writeln(getattr(self, kept)[-1][1])
        _out_now()

    setattr(unittest.TextTestResult, name, add)


start()
_each_test_shows()
_said_at_once("addFailure", "failures")
_said_at_once("addError", "errors")
