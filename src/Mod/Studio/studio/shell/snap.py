# SPDX-License-Identifier: LGPL-2.1-or-later
"""Snap together in the app (PLAN 5.9, docs/adr/0027; studio.services.snap).

A part dragged in the view (PLAN 5.5) and let go near a fitting building block point of another part snaps there:
the joint is made (a pin turning in its hole, a screw fastened, a tongue sliding in its slot), its own undo step
after the drag's, and the status bar says what snapped. Snap Together (Assemble) snaps the picked part to the
nearest fitting point however far it is.
"""

import os

import FreeCAD
import FreeCADGui
from PySide import QtCore  # FreeCAD's PySide shim

from studio.services import assembly
from studio.services import snap as service

STEP_NAME = "Snap Together"


def icon_path():
    return os.path.join(FreeCAD.getHomePath(), "Mod", "Studio", "Resources", "icons", "line", "snap.svg")


def picked_part():
    for obj in FreeCADGui.Selection.getSelection():
        part = assembly.part_of(obj)
        if part is not None and part.getParentGeoFeatureGroup() is not None:
            return part
    return None


def can_snap():
    return FreeCAD.ActiveDocument is not None and not FreeCADGui.Control.activeDialog() and picked_part() is not None


def snap_picked():
    part = picked_part()
    if part is None:
        return None
    joint = run(part, near=0)
    if joint is None:
        say(f"No building block point of another part fits {part.Label}'s (a pin needs a hole of its size, a screw "
            f"a threaded hole, a tongue a slot)")
    return joint


def run(part, near=None):
    """`part` snapped (studio.services.snap.snap) as one undo step; the joint, or None."""
    doc = part.Document
    found = service.nearest(part, near)
    if found is None or assembly.is_grounded(part):
        return None
    _, kind, mine, other, theirs = found
    doc.openTransaction(STEP_NAME)
    try:
        joint = service.join(kind, other, theirs, part, mine)
    except Exception as e:  # noqa: BLE001 (FreeCAD's joint code: nothing kept, said)
        doc.abortTransaction()
        say(f"{part.Label} couldn't snap to {other.Label}: {e}")
        return None
    doc.commitTransaction()
    say(f"{part.Label} snapped to {other.Label}: its {mine.kind} in the {theirs.kind} ({kind.lower()})")
    return joint


def say(text):
    main = FreeCADGui.getMainWindow()
    if main is not None:
        main.statusBar().showMessage(text, 8000)
    FreeCAD.Console.PrintMessage(f"{text}\n")


def after_drag(kind, doc_name, assembly_name, sub):
    """A drag ended (studio.shell.part_drag): the dragged part snapped if it was let go near a fitting point."""
    if kind == "end":
        QtCore.QTimer.singleShot(0, lambda: _dragged(doc_name, assembly_name, sub))


def _dragged(doc_name, assembly_name, sub):
    doc = FreeCAD.listDocuments().get(doc_name)
    made = doc.getObject(assembly_name) if doc is not None else None
    if made is None or FreeCADGui.Control.activeDialog():
        return
    grabbed = made.getSubObject(sub, retType=1)
    part = assembly.part_of(grabbed) if grabbed is not None else None
    if part is not None:
        run(part)


_installed = False


def install_once():
    global _installed
    if _installed:
        return
    from studio.shell import part_drag

    part_drag.listen(after_drag)
    _installed = True
