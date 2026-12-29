# SPDX-License-Identifier: LGPL-2.1-or-later
"""Part Design's panels the Fusion way (PLAN 3.11).

Fillet and Chamfer open ready to pick: a click on an edge adds it, a second click takes it out; Shell the same with
faces (engine batch 8: a runner open at both ends). FreeCAD opens them picking only when nothing was selected first;
with one selected (Studio's toolbar offers Fillet for a selected edge) its "Select" button had to be pressed, or the
next face Ctrl+clicked, before another click counted.
FreeCAD still stops picking when a size is typed, to show the result: "Select" picks again.

A feature's panel is titled with the tool's name ("Extrude", not FreeCAD's "Pad Parameters": POLISH #44,
studio.services.panel_titles).

Rectangular Pattern, Draft and Multi-Transform are laid out Inventor's way, with a toolbar in the view
(studio.viewmodels.feature_layouts; ADR 0039): Extrude, Cut and the Revolves are studio.shell.extrude_direction's.

A face of another part picked for a panel's reference (Extrude's Up To Face) counts where that part is, through the
same reference Project makes (studio.services.project_from, POLISH #200; `PartDesignGui.setOutsideReference`, a core
patch).
"""

import FreeCADGui
from PySide import QtCore  # FreeCAD's PySide shim

from studio.services import panel_titles, project_from

PICKING = {"PartDesign::Fillet", "PartDesign::Chamfer", "PartDesign::Thickness"}  # open ready to pick edges, faces


class _EditObserver:
    """A FreeCADGui document observer: a feature's panel just opened (the panel exists by then)."""

    def slotInEdit(self, view_provider):
        type_id = getattr(getattr(view_provider, "Object", None), "TypeId", "")
        if type_id in PICKING:
            QtCore.QTimer.singleShot(0, _start_picking)
        if type_id == "PartDesign::Draft":
            draft = view_provider.Object
            QtCore.QTimer.singleShot(0, lambda: _hinge(draft))
        if type_id.startswith("PartDesign::"):
            _take_other_parts()
            QtCore.QTimer.singleShot(0, lambda: _retitle(type_id))
        from studio.viewmodels import feature_layouts

        layout = feature_layouts.for_type(type_id)
        if layout is not None and not layout.outputs:  # with Output: extrude_direction's
            QtCore.QTimer.singleShot(0, lambda: _restyle(layout))


def _take_other_parts():
    """Set as a panel opens: FreeCAD's Part Design is loaded then, and isn't at the start (startup time)."""
    import PartDesignGui

    if hasattr(PartDesignGui, "setOutsideReference"):  # a build without the core patch: FreeCAD's way
        PartDesignGui.setOutsideReference(project_from.stand_in)


def _start_picking():
    import StudioGui  # Studio's C++ helpers: Python wrappers of FreeCAD's panels abort at exit

    StudioGui.start_picking()


def _hinge(draft):
    """A Draft with no neutral plane hinges on the flat face its faces stand on (studio.services.draft_plane): FreeCAD
    hinged it on the global XY plane, far from the part, and the solid came out invalid (engine batch 4)."""
    from studio.services import draft_plane

    try:
        if draft.NeutralPlane is not None or not draft.Base:
            return
        base, faces = draft.Base[0], [f for f in draft.Base[1] if f.startswith("Face")]
        face = draft_plane.neutral_face(base.Shape, faces)
        if face is None:
            return
        draft.NeutralPlane = (base, [face])
        draft.recompute()
    except Exception as exc:  # the panel stays FreeCAD's
        import FreeCAD

        FreeCAD.Console.PrintWarning(f"Studio: the draft's neutral plane wasn't set: {exc}\n")


def _restyle(layout):
    import StudioGui

    from studio.services import icons
    from studio.shell.extrude_direction import ICONS

    files = {name: icons.icon_path(drawing) for name, drawing in ICONS.items()}
    StudioGui.restyle_extrude("", False, files, layout.as_dict())


def _retitle(kind):
    import StudioGui

    for old in StudioGui.task_titles():
        new = panel_titles.title(old, kind)
        if new:
            StudioGui.set_task_title(old, new)


_observer = None


def install_once():
    global _observer
    if _observer is None:
        _observer = _EditObserver()
        FreeCADGui.addDocumentObserver(_observer)
