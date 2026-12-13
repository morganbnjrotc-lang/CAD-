# SPDX-License-Identifier: LGPL-2.1-or-later
"""Studio module, application (headless) initialization."""

import FreeCAD

FreeCAD.__unit_test__ += ["TestStudioApp"]

# Studio's look (docs/adr/0010): Qt's Fusion style, picked before the GUI starts so FreeCAD builds its
# window in it. A style or FreeCAD stylesheet the user picked stays.
try:
    from studio.services import theme

    theme.default_to_fusion()
except Exception as exc:  # never stop FreeCAD from starting over the look
    FreeCAD.Console.PrintWarning(f"Studio: could not set the Qt style: {exc}\n")

# What FreeCAD leaves loose after Ctrl+Z, redo and deleting (docs/adr/0031): an assembly remembering parts that are
# gone (the next joint crashed on them).
try:
    from studio.services import tidy

    tidy.install_once()
except Exception as exc:
    FreeCAD.Console.PrintWarning(f"Studio: could not start tidying after undo: {exc}\n")

# A name the user types is theirs (POLISH #77): one held by a feature inside a library part goes to them.
try:
    from studio.services import names

    names.install()
except Exception as exc:
    FreeCAD.Console.PrintWarning(f"Studio: could not keep the names typed: {exc}\n")
