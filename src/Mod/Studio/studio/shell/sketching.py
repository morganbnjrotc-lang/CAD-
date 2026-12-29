# SPDX-License-Identifier: LGPL-2.1-or-later
"""Sketching like Fusion (PLAN 3.2–3.4): Studio's adjustments to FreeCAD's sketch tools.

FreeCAD's tools already show size boxes while drawing ("on-view parameters"): a typed size becomes a
dimension, Tab moves to the next box, Return finishes. Studio makes typing into a size box replace the
whole text, unit included (StudioGui.install_size_box_typing), there and in task panels (Pad's length):
FreeCAD keeps the unit after the typed number, so "50 mm" became "50 mm in", read as 50 in while drawing
and ignored in a task panel.

Fully Constrain (Studio_FullyConstrain, PLAN 3.4) runs studio.services.auto_constrain on the sketch being
edited and says what it did in the status bar (through FreeCAD's console, which FreeCAD shows there).

The tools also show boxes for where a shape starts (its first point's x and y, a circle's center), typed
like the sizes (studio.services.sketch_typing, engine batch 1).

Sketches open sliced at their plane (`sketch_typing.open_sliced`). Intersect lifts the slice while it is on
(`_SliceLifted`): what it is for runs out of the plane, toward the viewer as often as not (engine batch 8: the
exhaust's 3D spline, leaving the head's side, was hidden by the slice and couldn't be clicked). Project keeps it.

A Plane sketched on is hidden once its new sketch closes, as Extrude hides its sketch (engine batch 8: the intake's
far plane stood over the runner's end, and the Shell's click on the end went to it). Space shows it again; a sketch
opened again leaves it as the user has it.

A sketch started on a face opens with the face's edges projected, like Fusion (studio.services.face_edges, engine
batch 1): only a sketch made now, when it first opens; one edited again keeps what the user left.

Project and Intersect take another part's edges, corners and faces too (studio.services.project_from, POLISH #196):
FreeCAD's tools hand Studio what the sketch can't take itself (`SketcherGui.setOutsideProjector`, a core patch).

Ways to draw FreeCAD has no command for (a 3-point rectangle, PLAN 3.12) start its tool and pick the way
in the tool's panel, the list FreeCAD's M key steps through (`use_method`).
"""

import FreeCAD
import FreeCADGui

from studio.services import auto_constrain, face_edges, project_from, sketch_typing

last_message = ""  # what Fully Constrain last said, for tests
PROJECT_STEP = "Project the face's edges"
PLANE = "PartDesign::Plane"  # what Plane makes
INTERSECT = "Sketcher_Intersection"
SECTION = "Sketcher_ViewSection"  # FreeCAD's Section View: the slice on or off

_installed = False


class _NewSketches:
    """FreeCAD document observer: the sketch made last, until it opens. (Not a FreeCADGui observer too: those are
    told of view providers made, and an assembly's has no document: each printed an error.)"""

    def __init__(self):
        self.made = None  # (document, name)

    def slotCreatedObject(self, obj):
        doc = obj.Document
        if obj.TypeId == face_edges.SKETCH and not doc.Restoring and not doc.Transacting:
            self.made = (doc.Name, obj.Name)


class _SketchOpens:
    """FreeCADGui document observer: a sketch opening; the one just made gets its face's edges projected, and the
    Plane it is on hidden when it closes."""

    def __init__(self, made):
        self._made = made
        self._first = None  # (document, name): the sketch just made, open for the first time

    def slotInEdit(self, view_provider):
        sketch = getattr(view_provider, "Object", None)
        made, self._made.made = self._made.made, None
        if getattr(sketch, "TypeId", "") == face_edges.SKETCH:
            _take_other_parts()
        if sketch is None or made != (sketch.Document.Name, sketch.Name):
            return
        self._first = made
        try:
            _project(sketch)
        except Exception as exc:  # never in the way of sketching
            FreeCAD.Console.PrintWarning(f"Studio: the face's edges weren't projected: {exc}" + chr(10))


    def slotResetEdit(self, view_provider):
        sketch = getattr(view_provider, "Object", None)
        if sketch is None or self._first != (sketch.Document.Name, sketch.Name):
            return
        self._first = None
        for support, _subs in getattr(sketch, "AttachmentSupport", None) or []:
            if support.TypeId == PLANE:
                support.Visibility = False


def _take_other_parts():
    """Project on another part's geometry goes to Studio. Set as a sketch opens: FreeCAD's sketcher is loaded then,
    and isn't at the start (startup time)."""
    import SketcherGui

    if hasattr(SketcherGui, "setOutsideProjector"):  # a build without the core patch refuses it, as FreeCAD does
        SketcherGui.setOutsideProjector(project_from.project)


def _project(sketch):
    if face_edges.face_of(sketch) is None:
        return
    doc = sketch.Document
    own_step = not doc.HasPendingTransaction  # else it joins the step that made the sketch
    if own_step:
        doc.openTransaction(PROJECT_STEP)
    if face_edges.project_face(sketch):
        sketch.recompute()
    if own_step:
        doc.commitTransaction()


_new_sketches = None


class _SliceLifted:
    """The slice of a sketch lifted for Intersect, put back once no tool is on in it or it closes."""

    def __init__(self, sketch):
        from PySide import QtCore  # FreeCAD's PySide shim

        self.where = (sketch.Document.Name, sketch.Name)
        self.timer = QtCore.QTimer()
        self.timer.setInterval(150)
        self.timer.timeout.connect(self._check)
        self.timer.start()

    def _check(self):
        import SketcherGui

        sketch = sketch_in_edit()
        mine = sketch is not None and (sketch.Document.Name, sketch.Name) == self.where
        if mine and SketcherGui.isSketchToolActive():
            return
        self.timer.stop()
        _lifted.discard(self)
        if mine:
            if not sketch.ViewObject.SectionView:
                FreeCADGui.runCommand(SECTION, 0)
            return
        doc = FreeCAD.listDocuments().get(self.where[0])
        closed = doc.getObject(self.where[1]) if doc is not None else None
        if closed is not None and closed.ViewObject is not None:
            closed.ViewObject.SectionView = True  # opened sliced next time, as before


_lifted = set()


def lift_slice(command):
    """Before Intersect starts: the sketch's slice lifted while the tool is on (`_SliceLifted`)."""
    if command != INTERSECT:
        return
    sketch = sketch_in_edit()
    if sketch is None or not sketch.ViewObject.SectionView:
        return
    FreeCADGui.runCommand(SECTION, 0)
    _lifted.add(_SliceLifted(sketch))


def install_once():
    global _installed
    if _installed:
        return
    _installed = True
    sketch_typing.show_position_boxes()
    sketch_typing.chain_lines()
    sketch_typing.open_sliced()
    global _new_sketches
    _new_sketches = _NewSketches()
    FreeCAD.addDocumentObserver(_new_sketches)
    FreeCADGui.addDocumentObserver(_SketchOpens(_new_sketches))
    from studio.shell import app

    app.command_service().before_run.append(lift_slice)
    try:
        import StudioGui
    except ImportError as exc:
        FreeCAD.Console.PrintWarning(f"Studio: sketch typing unchanged ({exc})\n")
        return
    StudioGui.install_size_box_typing()


def sketch_in_edit():
    """The sketch being edited, or None."""
    document = FreeCADGui.ActiveDocument
    view_provider = document.getInEdit() if document is not None else None
    target = getattr(view_provider, "Object", None)
    return target if getattr(target, "TypeId", None) == "Sketcher::SketchObject" else None


def use_method(method: int) -> bool:
    """Switches the sketch tool just started to its drawing method `method` (its panel's first list)."""
    import StudioGui  # Studio's C++ helpers: Python wrappers of FreeCAD's panels abort at exit

    if StudioGui.set_drawing_method(method):
        return True
    FreeCAD.Console.PrintWarning(f"Studio: no sketch tool to switch to drawing method {method}\n")
    return False


def use_settings(settings) -> bool:
    """Sets numbers in the panel of the sketch tool just started: (parameter number, value) pairs, e.g.
    ((1, 3),) for three elements in a pattern."""
    import StudioGui

    done = True
    for number, value in settings:
        if not StudioGui.set_tool_parameter(number, value):
            FreeCAD.Console.PrintWarning(f"Studio: no sketch tool panel to set its number {number}\n")
            done = False
    return done


def fully_constrain():
    global last_message
    sketch = sketch_in_edit()
    if sketch is None:
        return
    try:
        last_message = auto_constrain.summary(auto_constrain.fully_constrain(sketch))
    except auto_constrain.SketchHasProblems as problem:
        last_message = str(problem)
        FreeCAD.Console.PrintWarning(last_message + "\n")
        return
    FreeCAD.Console.PrintMessage(last_message + "\n")
