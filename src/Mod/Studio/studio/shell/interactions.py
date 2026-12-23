# SPDX-License-Identifier: LGPL-2.1-or-later
"""Interactions in the app (PLAN 5.10, docs/adr/0028; studio.services.interactions).

- A dragged part (PLAN 5.5) stops where it touches another part it isn't joined to: each step of the drag is
  checked along the way it went (`stop_at_contact`), so it never passes through; by the parts' meshes (`MeshTouch`).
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
_touch = {}  # a design being dragged: its contact check (MeshTouch)


def icon_path(name):
    return os.path.join(FreeCAD.getHomePath(), "Mod", "Studio", "Resources", "icons", "line", f"{name}.svg")


# -- contact while dragging ----------------------------------------------------------------------------------------


class MeshTouch:
    """Whether two parts run into each other, by their meshes (StudioGui.contact_hit: some milliseconds, where cutting
    one with the other took 0.4 s a gear), as `service.overlaps`. Each part's mesh is kept by a key from its shape,
    worked out once a drag (its shape doesn't change while it's dragged)."""

    def __init__(self):
        self.keys = {}
        self.memo = {}  # stop_at_contact's, for the drag

    def key(self, part, shape):
        if part.Name not in self.keys:
            box = shape.BoundBox
            self.keys[part.Name] = (f"{part.Document.Name}/{part.Name}/{len(shape.Faces)}/"
                                    f"{box.XMin:.6g},{box.YMin:.6g},{box.ZMin:.6g},{box.XMax:.6g},{box.YMax:.6g},"
                                    f"{box.ZMax:.6g}")
        return self.keys[part.Name]

    def __call__(self, part, shape, placement, other, other_shape, other_placement):
        import StudioGui  # Studio's C++ helpers

        return StudioGui.contact_hit(self.key(part, shape), shape, placement, self.key(other, other_shape),
                                     other_shape, other_placement)


def heard(kind, doc_name, assembly_name, sub):
    doc = FreeCAD.listDocuments().get(doc_name)
    if doc is None:
        return
    if kind == "start":
        _before[doc_name] = {p.Name: FreeCAD.Placement(p.Placement) for p in assembly.parts(doc)}
        _touch[doc_name] = MeshTouch()
    elif kind == "step" and doc_name in _before:
        made = doc.getObject(assembly_name)
        grabbed = assembly.picked_part(made, sub) if made is not None and sub else None  # a link: the link
        touch = _touch.setdefault(doc_name, MeshTouch())
        service.stop_at_contact(doc, _before[doc_name], grabbed=grabbed, touches=touch, memo=touch.memo)
        _before[doc_name] = {p.Name: FreeCAD.Placement(p.Placement) for p in assembly.parts(doc)}
    elif kind == "end":
        _before.pop(doc_name, None)
        _touch.pop(doc_name, None)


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
