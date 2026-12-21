# SPDX-License-Identifier: LGPL-2.1-or-later
"""Interactions in the app (PLAN 5.10, docs/adr/0028; studio.services.interactions).

- A dragged part (PLAN 5.5) stops where it touches another part it isn't joined to: each step of the drag is
  checked along the way it went (`stop_at_contact`), so it never passes through.
- **Mesh Gears** (Assemble): the two picked gears turn together by their tooth ratio.
- **Follow Cam** (Assemble): a follower (any face of it picked) stays against the picked round face of a cam, its
  flat face toward the cam held to it.
Each is one undo step; a pick that won't do says why.
"""

import os

import FreeCAD
import FreeCADGui

from studio.services import assembly
from studio.services import interactions as service

_before = {}  # a design being dragged: its parts' places after the last step


def icon_path(name):
    return os.path.join(FreeCAD.getHomePath(), "Mod", "Studio", "Resources", "icons", "line", f"{name}.svg")


# -- contact while dragging ----------------------------------------------------------------------------------------


def heard(kind, doc_name, assembly_name, sub):
    doc = FreeCAD.listDocuments().get(doc_name)
    if doc is None:
        return
    if kind == "start":
        _before[doc_name] = {p.Name: FreeCAD.Placement(p.Placement) for p in assembly.parts(doc)}
    elif kind == "step" and doc_name in _before:
        made = doc.getObject(assembly_name)
        grabbed = assembly.picked_part(made, sub) if made is not None and sub else None  # a link: the link
        service.stop_at_contact(doc, _before[doc_name], grabbed=grabbed)
        _before[doc_name] = {p.Name: FreeCAD.Placement(p.Placement) for p in assembly.parts(doc)}
    elif kind == "end":
        _before.pop(doc_name, None)


# -- the commands ----------------------------------------------------------------------------------------------------


def _picked_parts():
    from studio.shell import assembly as assembly_shell

    found = []
    for part in assembly_shell.picked_in_design():
        if part is not None and part not in found:
            found.append(part)
    return found


def _picked_faces():
    """[(part, "Feature.FaceN")] as picked in the view."""
    faces = []
    for pick in FreeCADGui.Selection.getSelectionEx("", 0):
        for sub in pick.SubElementNames:
            if not sub.split(".")[-1].startswith("Face"):
                continue
            leaf = pick.Object.getSubObject(sub, retType=1)
            # the part picked: a link to a part (Clone's copy) is the link, though the leaf is the part's feature
            part = assembly.picked_part(pick.Object, sub) if leaf is not None else None
            if part is not None:
                faces.append((part, f"{leaf.Name}.{sub.split('.')[-1]}"))
    return faces


def can_mesh():
    return not FreeCADGui.Control.activeDialog() and len(_picked_parts()) == 2


def can_follow():
    return not FreeCADGui.Control.activeDialog() and len(_picked_faces()) == 2


def _step(name, work):
    doc = FreeCAD.ActiveDocument
    doc.openTransaction(name)
    try:
        made = work()
    except ValueError as e:  # a refusal: it says why
        doc.abortTransaction()
        _say(str(e), error=True)
        return None
    except Exception as e:  # noqa: BLE001 (anything else part way, as FreeCAD's joint code: nothing kept, said)
        doc.abortTransaction()
        import traceback

        FreeCAD.Console.PrintError(f"{name}: {traceback.format_exc()}")
        _say(f"{name} didn't work: {e}. Nothing was changed.", error=True)
        return None
    doc.commitTransaction()
    return made


def mesh_picked():
    a, b = _picked_parts()
    made = _step("Mesh Gears", lambda: service.mesh(a, b))
    if made is not None:
        _say(f"{a.Label} and {b.Label} turn together")
    return made


def follow_picked():
    (follower, flat), (cam, round_) = service.follower_and_cam(*_picked_faces())
    made = _step("Follow Cam", lambda: service.follow(follower, flat, cam, round_))
    if made is not None:
        _say(f"{follower.Label} follows {cam.Label}")
    return made


def _say(text, error=False):
    main = FreeCADGui.getMainWindow()
    if error:
        from PySide import QtCore, QtWidgets  # FreeCAD's PySide shim

        box = QtWidgets.QMessageBox(QtWidgets.QMessageBox.Information, "Assemble", text, QtWidgets.QMessageBox.Ok,
                                    main)
        box.setObjectName("StudioInteractionMessage")
        box.setAttribute(QtCore.Qt.WA_DeleteOnClose)
        box.open()
    elif main is not None:
        main.statusBar().showMessage(text, 8000)


_installed = False


def install_once():
    global _installed
    if not _installed:
        from studio.shell import part_drag

        part_drag.listen(heard)
        _installed = True
