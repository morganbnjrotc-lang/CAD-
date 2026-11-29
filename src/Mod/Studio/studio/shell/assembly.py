# SPDX-License-Identifier: LGPL-2.1-or-later
"""One design, many parts in the app (PLAN 5.1, docs/adr/0019; studio.services.assembly does the work).

New Part (the toolbar for nothing picked, Create and Assemble) adds a part to the active design, the second
making it an assembly, as one undo step; the new part becomes the active body, so new sketches go into it.
Ground (Assemble) holds the picked parts still, or frees them when they all are.
"""

import FreeCAD
import FreeCADGui

from studio.services import assembly as assembly_service


def can_add_part():
    return FreeCAD.ActiveDocument is not None and FreeCADGui.ActiveDocument is not None \
        and not FreeCADGui.Control.activeDialog()


def new_part():
    """A new part in the active design; returns it."""
    doc = FreeCAD.ActiveDocument
    doc.openTransaction("New Part")
    try:
        body = assembly_service.new_part(doc)
        doc.recompute()
    except Exception:
        doc.abortTransaction()
        raise
    doc.commitTransaction()
    view = FreeCADGui.ActiveDocument.ActiveView
    if hasattr(view, "setActiveObject"):
        view.setActiveObject("pdbody", body)
    FreeCADGui.Selection.clearSelection()
    return body


def picked_parts():
    """The parts of an assembly picked (in the tree or the view); empty if anything else is picked."""
    found = []
    for pick in FreeCADGui.Selection.getSelectionEx():
        part = assembly_service.part_of(pick.Object)
        holder = part.getParentGeoFeatureGroup() if part is not None else None
        if holder is None or holder.TypeId != assembly_service.ASSEMBLY:
            return []
        if part not in found:
            found.append(part)
    return found


def can_ground():
    return bool(picked_parts()) and not FreeCADGui.Control.activeDialog()


def toggle_ground():
    """Grounds the picked parts, or frees them if they all are already."""
    parts = picked_parts()
    if not parts:
        return
    doc = parts[0].Document
    grounded = not all(assembly_service.is_grounded(part) for part in parts)
    doc.openTransaction("Ground")
    for part in parts:
        assembly_service.set_grounded(part, grounded)
    doc.recompute()
    doc.commitTransaction()
