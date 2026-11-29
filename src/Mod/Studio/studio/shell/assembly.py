# SPDX-License-Identifier: LGPL-2.1-or-later
"""One design, many parts in the app (PLAN 5.1, docs/adr/0019; studio.services.assembly does the work).

New Part (the toolbar for nothing picked, Create and Assemble) adds a part to the active design, the second
making it an assembly, as one undo step; the new part becomes the active body, so new sketches go into it.
Ground (Assemble) holds the picked parts still, or frees them when they all are.

The part new sketches and features go into is the active one (FreeCAD's active body, its name highlighted in
the model tree). Work on This Part (the toolbar for a part picked, and Assemble) makes the picked part the
active one; and a modeling tool started on another part's geometry (a face of it picked, then New Sketch,
Extrude…) makes that part the active one first, as in Fusion (`follow_picked_part`, run by the command
service just before any tool).
"""

import FreeCAD
import FreeCADGui

from studio.services import assembly as assembly_service


def active_body():
    gui = FreeCADGui.ActiveDocument
    view = gui.ActiveView if gui is not None else None
    return view.getActiveObject("pdbody") if view is not None and hasattr(view, "getActiveObject") else None


def _activate(body):
    FreeCADGui.ActiveDocument.ActiveView.setActiveObject("pdbody", body)


def picked_body():
    """The one part (a body) everything picked belongs to, or None."""
    found = {assembly_service.part_of(pick.Object) for pick in FreeCADGui.Selection.getSelectionEx()}
    if len(found) != 1:
        return None
    (part,) = found
    return part if part is not None and part.TypeId == assembly_service.BODY else None


def can_activate():
    body = picked_body()
    return body is not None and body != active_body() and not FreeCADGui.Control.activeDialog()


def activate_picked():
    """Work on This Part: the picked part becomes the active one."""
    body = picked_body()
    if body is not None:
        _activate(body)


def follow_picked_part(command):
    """Before a modeling tool runs: the part of the picked geometry becomes the active one, if it isn't."""
    if not assembly_service.wants_active_part(command) or FreeCADGui.Control.activeDialog():
        return
    body = picked_body()
    if body is not None and body != active_body():
        _activate(body)


_installed = False


def install_once():
    """The command service makes the picked part the active one before a modeling tool runs."""
    global _installed
    if not _installed:
        from studio.shell import app

        app.command_service().before_run.append(follow_picked_part)
        _installed = True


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
