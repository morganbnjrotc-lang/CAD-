# SPDX-License-Identifier: LGPL-2.1-or-later
"""A design looked over once FreeCAD has read it (polish #37).

FreeCAD tells Python's document observers nothing once a design is read: its finish-restore signal doesn't reach
them, so fix-ups waiting for it (a Thread's view, an Emboss's, a 3D spline's, a Pipe's) never ran. Opening shows
progress, which runs events while it reads, so `when_read(name, then)` waits until the design named `name` is read,
its views' settings and all, then calls `then(doc)`. What a fix-up changes then doesn't mark the design changed: only
opened, it asks no "Save?" on closing.

Each module watching for its objects calls it from its observer's `slotCreatedDocument` (a design made or opened).
"""

import FreeCAD
import FreeCADGui
from PySide import QtCore  # FreeCAD's PySide shim

WAIT_MS = 50
TRIES = 400  # 20 s


def when_read(doc_name, then, tries=0):
    doc = FreeCAD.listDocuments().get(doc_name)
    if doc is None:  # closed meanwhile
        return
    if tries == 0 or (FreeCAD.isRestoring() or doc.Restoring) and tries < TRIES:
        QtCore.QTimer.singleShot(0 if tries == 0 else WAIT_MS, lambda: when_read(doc_name, then, tries + 1))
        return
    gui = FreeCADGui.getDocument(doc_name)
    was_changed = gui is not None and gui.Modified
    try:
        then(doc)
    except Exception as e:  # noqa: BLE001 (a design opens whatever a fix-up finds)
        FreeCAD.Console.PrintWarning(f"Studio: {doc.Label} couldn't be looked over once opened: {e}\n")
    if gui is not None and not was_changed and gui.Modified:
        gui.Modified = False
