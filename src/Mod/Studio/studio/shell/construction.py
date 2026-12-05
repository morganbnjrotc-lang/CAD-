# SPDX-License-Identifier: LGPL-2.1-or-later
"""Construction solids in the app (PLAN 5.7, docs/adr/0025; studio.services.construction).

Construction Solid (Assemble) marks the picked parts as construction solids, or makes them real again (one undo
step): shown see-through. Combine leaves a construction solid out and says why (a document observer); File >
Export leaves it out of the file (Studio's export wrapper, studio.shell.export_threads); the mass tool measures
the real parts only (the picks narrowed before it runs).
"""

import os

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets  # FreeCAD's PySide shim

from studio.services import assembly
from studio.services import construction as service

SEE_THROUGH = 70  # % transparency
WAS = "StudioTransparencyWas"  # on the part: its transparency before it was marked
STEP_NAME = "Construction Solid"

_messages = []


def icon_path():
    return os.path.join(FreeCAD.getHomePath(), "Mod", "Studio", "Resources", "icons", "line",
                        "construction-solid.svg")


def picked_parts():
    """The parts of what is picked, each once."""
    found = []
    for obj in FreeCADGui.Selection.getSelection():
        part = assembly.part_of(obj)
        if part is not None and part not in found:
            found.append(part)
    return found


def can_mark():
    return FreeCAD.ActiveDocument is not None and not FreeCADGui.Control.activeDialog() and bool(picked_parts())


def toggle():
    """The picked parts marked as construction solids, or real again if all of them were."""
    parts = picked_parts()
    if not parts:
        return
    on = not all(service.is_construction(p) for p in parts)
    doc = parts[0].Document
    doc.openTransaction(STEP_NAME)
    try:
        for part in parts:
            if service.set_construction(part, on):
                look(part, on)
    except ValueError as e:
        doc.abortTransaction()
        tell(str(e))
        return
    doc.commitTransaction()


def look(part, on):
    """See-through while a construction solid; as it was after."""
    vobj = getattr(part, "ViewObject", None)
    if vobj is None or not hasattr(vobj, "Transparency"):
        return
    if on:
        if not hasattr(part, WAS):
            part.addProperty("App::PropertyInteger", WAS, "Studio", "Its transparency before it was a construction "
                             "solid")
            part.setEditorMode(WAS, 2)
        service.quiet(part, WAS)
        setattr(part, WAS, int(vobj.Transparency))
        vobj.Transparency = max(SEE_THROUGH, int(vobj.Transparency))
    else:
        vobj.Transparency = int(getattr(part, WAS, 0))


def tell(text):
    """Says `text` in a box that doesn't stop anything."""
    box = QtWidgets.QMessageBox(QtWidgets.QMessageBox.Information, "Construction Solid", text,
                                QtWidgets.QMessageBox.Ok, FreeCADGui.getMainWindow())
    box.setObjectName("StudioConstructionSolid")
    box.setAttribute(QtCore.Qt.WA_DeleteOnClose)
    _messages.append(box)
    box.finished.connect(lambda _result, box=box: _messages.remove(box) if box in _messages else None)
    box.open()


def messages():
    """The boxes said and still open (for tests)."""
    return list(_messages)


def narrow_for_mass(command):
    """Before the mass tool: the picks narrowed to real parts (the whole design's when the design or nothing is
    picked), so construction solids are left out of the mass."""
    if command != "Std_MassProperties" or FreeCAD.ActiveDocument is None:
        return
    doc = FreeCAD.ActiveDocument
    picked = FreeCADGui.Selection.getSelection()
    made = assembly.assembly_of(doc)
    whole = not picked or (made is not None and made in picked)
    keep = service.real_parts(doc) if whole else [o for o in picked if not service.is_construction(o)]
    if [o.Name for o in keep] == [o.Name for o in picked]:
        return
    FreeCADGui.Selection.clearSelection()
    for obj in keep:
        FreeCADGui.Selection.addSelection(obj)


_installed = False
_watch = None


def install_once():
    """Combine keeps construction solids out; the mass tool measures real parts."""
    global _installed, _watch
    if _installed:
        return
    _watch = service.Watch(lambda text: QtCore.QTimer.singleShot(0, lambda: tell(text)))
    FreeCAD.addDocumentObserver(_watch)
    from studio.shell import app

    app.command_service().before_run.append(narrow_for_mass)
    _installed = True
