# SPDX-License-Identifier: LGPL-2.1-or-later
"""What FreeCAD's console said while something ran, for tests: its warnings and errors go to the process's stderr
(Base::ConsoleObserverStd), which Python can't hear otherwise. FreeCAD pops them up for the user (its notification
area), so a warning nobody acts on is a bug the user sees ("a warning of out of scope or something", 2026-12-05)."""

import os
import sys
import tempfile


def said_during(action):
    """What FreeCAD printed to stderr while `action()` ran."""
    sys.stderr.flush()
    with tempfile.TemporaryFile() as caught:
        kept = os.dup(2)
        os.dup2(caught.fileno(), 2)
        try:
            action()
        finally:
            sys.stderr.flush()
            os.dup2(kept, 2)
            os.close(kept)
        caught.seek(0)
        return caught.read().decode("utf-8", errors="replace")
