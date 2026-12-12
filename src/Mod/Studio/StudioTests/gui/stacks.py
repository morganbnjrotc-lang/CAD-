# SPDX-License-Identifier: LGPL-2.1-or-later
"""Where a hung GUI test is stuck (docs/BASELINE.md: TestStudioModelingGui hung now and then, killed after 1500 s with
nothing to say where). When tools/test/run_gui_suites.py sets STUDIO_STACKS_FILE, Python's faulthandler writes every
thread's stack to that file every STUDIO_STACKS_EVERY seconds (240 by default); the runner shows the last of it
when it has to kill FreeCAD. Imported by each GUI suite module first."""

import faulthandler
import os

_file = None


def start():
    global _file
    path = os.environ.get("STUDIO_STACKS_FILE")
    if not path or _file is not None:
        return
    _file = open(path, "w", encoding="utf-8")  # kept open for the run: faulthandler writes to its descriptor
    faulthandler.dump_traceback_later(int(os.environ.get("STUDIO_STACKS_EVERY", "240")), repeat=True, file=_file)


start()
