# SPDX-License-Identifier: LGPL-2.1-or-later
"""One design, many parts in the app (PLAN 5.1, docs/adr/0019; studio.services.assembly does the work).

New Part (the toolbar for nothing picked, Create and Assemble) adds a part to the active design, the second
making it an assembly, as one undo step; the new part becomes the active body, so new sketches go into it.
Ground (Assemble) holds the picked parts still, or frees them when they all are. Put Back (Assemble) puts the parts
moved on their joints (dragged) back where they were when joined, as one undo step (engine batch 8: a flywheel built
in place on a crankshaft dragged round wouldn't have met its keyway).

The part new sketches and features go into is the active one (FreeCAD's active body, its name highlighted in
the model tree). Work on This Part (the toolbar for a part picked, and Assemble) makes the picked part the
active one; and a modeling tool started on another part's geometry (a face of it picked, then New Sketch,
Extrude…) makes that part the active one first, as in Fusion (`follow_picked_part`, run by the command
service just before any tool).

Insert Part (Assemble, and Insert; PLAN 5.2, docs/adr/0020) picks a design, a STEP or an IGES file; a design
asks Link or Copy, and a link from a design never saved offers to save it first. The parts come in as one undo
step, the wait cursor showing meanwhile (a big file takes a while), the view fitted to show them; a refused
insert says why and changes nothing.
"""

import os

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


def can_insert():
    return FreeCAD.ActiveDocument is not None and FreeCADGui.ActiveDocument is not None \
        and not FreeCADGui.Control.activeDialog()


FILE_TYPES = ("Designs, STEP and IGES files (*.FCStd *.step *.stp *.iges *.igs);;Designs (*.FCStd);;"
              "STEP files (*.step *.stp);;IGES files (*.iges *.igs)")


def insert_file(path, link):
    """Parts from the file at `path` into the active design, as one undo step: (the parts, "") or ([], why
    not)."""
    from PySide import QtCore, QtWidgets  # FreeCAD's PySide shim

    doc = FreeCAD.ActiveDocument
    doc.openTransaction("Insert Part")
    QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)  # a big file takes a while (the rifle: 40 s)
    try:
        parts, problem = assembly_service.insert(doc, path, link), ""
    except ValueError as e:
        parts, problem = [], str(e)
    except Exception as e:  # noqa: BLE001 (a file FreeCAD can't read: say so)
        parts, problem = [], f"{os.path.basename(path)} couldn't be inserted ({e})"
    finally:
        QtWidgets.QApplication.restoreOverrideCursor()
    if problem:
        doc.abortTransaction()
        return [], problem
    doc.commitTransaction()
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.SendMsgToActiveView("ViewFit")
    return parts, ""


def link_or_copy_question(name):
    """(the question box, its Link button, its Copy button) for inserting the design `name`."""
    from PySide import QtWidgets  # FreeCAD's PySide shim

    box = QtWidgets.QMessageBox(FreeCADGui.getMainWindow())
    box.setWindowTitle("Insert Part")
    box.setText(f"Insert {name} as a link or a copy?")
    box.setInformativeText("Link: stays tied to the file, and updates when the file changes.\n"
                           "Copy: yours to change; later changes to the file don't come.")
    link = box.addButton("Link", QtWidgets.QMessageBox.AcceptRole)
    copy = box.addButton("Copy", QtWidgets.QMessageBox.AcceptRole)
    box.addButton(QtWidgets.QMessageBox.Cancel)
    box.setDefaultButton(link)
    return box, link, copy


def start_insert():
    """Insert Part: pick the file, Link or Copy for a design (saving the design first for a link), insert."""
    from PySide import QtWidgets  # FreeCAD's PySide shim

    doc = FreeCAD.ActiveDocument
    main = FreeCADGui.getMainWindow()
    folder = os.path.dirname(doc.FileName) if doc.FileName else os.path.expanduser("~/Documents")
    path, _ = QtWidgets.QFileDialog.getOpenFileName(
        main, "Insert Part", folder,
        FILE_TYPES)
    if not path:
        return
    link = False
    if path.lower().endswith(".fcstd"):
        box, link_button, copy_button = link_or_copy_question(os.path.splitext(os.path.basename(path))[0])
        box.exec_()
        clicked = box.clickedButton()
        box.deleteLater()
        if clicked not in (link_button, copy_button):
            return
        link = clicked == link_button
        if link and not doc.FileName:
            answer = QtWidgets.QMessageBox.question(
                main, "Insert Part", "To link a part from another file, save this design first: the link is "
                "kept relative to its file.\n\nSave it now?",
                QtWidgets.QMessageBox.Save | QtWidgets.QMessageBox.Cancel, QtWidgets.QMessageBox.Save)
            if answer != QtWidgets.QMessageBox.Save:
                return
            FreeCADGui.runCommand("Std_SaveAs", 0)
            if not doc.FileName:
                return
    _, problem = insert_file(path, link)
    if problem:
        QtWidgets.QMessageBox.warning(main, "Insert Part", problem)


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


def picked_in_design():
    """The design's part each pick is on (None for a pick on no part), in the tree or the view: a part inserted
    linked is the link, not the part in its own file a click lands on (POLISH #108)."""
    found = []
    for pick in FreeCADGui.Selection.getSelectionEx("", 0):
        for sub in pick.SubElementNames or ("",):
            found.append(assembly_service.picked_part(pick.Object, sub))
    return found


def picked_parts():
    """The parts of an assembly picked (in the tree or the view); empty if anything else is picked."""
    found = []
    for part in picked_in_design():
        holder = part.getParentGeoFeatureGroup() if part is not None else None
        if holder is None or holder.TypeId != assembly_service.ASSEMBLY:
            return []
        if part not in found:
            found.append(part)
    return found


def can_clone():
    """Clone: one part of an assembly picked (another of it), or what FreeCAD's Clone takes."""
    if FreeCADGui.Control.activeDialog():
        return False
    if len(picked_parts()) == 1:
        return True
    command = FreeCADGui.Command.get("PartDesign_Clone")
    return bool(command and command.isActive())


def clone_picked():
    """Another of the picked part of an assembly (studio.services.assembly.another: FreeCAD's Clone of a part of an
    assembly moved with the part and again on its own joints), picked, in one undo step; FreeCAD's Clone otherwise
    (a new body starting from the shape, in a single part design). Returns the copy made here, or None."""
    picked = picked_parts()
    if len(picked) != 1:
        FreeCADGui.runCommand("PartDesign_Clone", 0)
        return None
    part = picked[0]
    doc = part.Document
    doc.openTransaction("Clone")
    try:
        copy = assembly_service.another(part)
    except Exception:
        doc.abortTransaction()
        raise
    doc.commitTransaction()
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(assembly_service.assembly_of(doc), f"{copy.Name}.")
    return copy


def can_put_back():
    from studio.services import joints

    doc = FreeCAD.ActiveDocument
    return doc is not None and not FreeCADGui.Control.activeDialog() and joints.can_put_back(doc)


def put_back():
    """The parts moved on their joints back where they were when joined, as one undo step."""
    from studio.services import joints

    doc = FreeCAD.ActiveDocument
    if doc is None:
        return
    doc.openTransaction("Put Back")
    try:
        joints.put_back(doc)
        doc.recompute()
    finally:
        doc.commitTransaction()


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
