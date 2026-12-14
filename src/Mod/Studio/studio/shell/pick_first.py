# SPDX-License-Identifier: LGPL-2.1-or-later
"""Tools started with nothing picked ask for it in the view, Inventor's way (the user's notes on the engine's batch 3,
2026-12-11: "selecting the brim ... should be easier", and "when I was trying to select the same sketch for a different
revolve I couldn't select the sketch in the model space and had to select it in the tree").

- Sketch: "Pick a flat face or a plane to sketch on". Only those can be picked while it asks, and FreeCAD's picking
  looks past what can't (SoFCUnifiedSelection with a selection gate), so a click near a thin face's edge (the brim)
  takes the face. The part's origin planes show meanwhile. FreeCAD opened its Attachment panel ("Not attached",
  "Attachment mode: Deactivated"), nothing a newcomer reads (polish #42).
- Sketch with an edge picked: on the flat face beside it facing the viewer (studio.services.sketch_faces); FreeCAD
  starts no sketch on an edge.
- Sketch with nothing picked a sketch can go on (a sketch, the whole part, several faces) asks too: a sketch just
  cancelled stays picked, and the user's next Sketch opened FreeCAD's Attachment panel, whose Cancel ended in an
  access violation (engine batch 5, POLISH #85).
- Extrude, Cut, Revolve, Revolve Cut: the part's sketches show and only they can be picked, inside the part too: a
  click on one, or on a shape in it, starts the tool with that. FreeCAD hides a sketch once a feature uses it, and
  with nothing picked lists sketches by name. With one sketch not used yet FreeCAD takes it, as before.
- Rectangular and Circular Pattern, Mirror, Multi-Transform: a face or an edge picked stands for the feature that made
  it (studio.services.feature_pick): FreeCAD took the part's last feature, whatever was clicked, so a click on the fin
  patterned the flange. With nothing picked they ask for the feature to pattern; FreeCAD copied the whole part.

Escape, another tool, or another design puts things back. The status bar says what to pick.
"""

import FreeCAD
import FreeCADGui
from PySide import QtCore  # FreeCAD's PySide shim

from studio.services import feature_pick, sketch_faces

SKETCH_TOOLS = frozenset({"PartDesign_NewSketch"})
PROFILE_TOOLS = {"PartDesign_Pad": "Extrude", "PartDesign_Pocket": "Cut", "PartDesign_Revolution": "Revolve",
                 "PartDesign_Groove": "Revolve Cut"}
PATTERN_TOOLS = {"PartDesign_LinearPattern": "pattern", "PartDesign_PolarPattern": "pattern",
                 "PartDesign_Mirrored": "mirror", "PartDesign_MultiTransform": "pattern"}
PLANES = frozenset({"App::Plane", "PartDesign::Plane"})
SKETCH = "Sketcher::SketchObject"
SKETCH_NOTE = "Pick a flat face or a plane to sketch on (Esc: cancel)"
PROFILE_NOTE = "Pick a sketch, or a shape in one, to {tool} (Esc: cancel)"
FEATURE_NOTE = "Pick the feature to {tool}: click it in the view (Esc: cancel)"
_ESCAPE = 0x01000000  # Qt.Key_Escape
_SHORTCUT_OVERRIDE, _KEY_PRESS = 51, 6  # QEvent types


def _target(obj, sub):
    """The object a pick names (`sub` may go through a part or a link), or None."""
    try:
        return obj.getSubObject(sub, 1) if sub else obj
    except Exception:
        return None


class _FlatFacesAndPlanes:
    """Selection gate: flat faces of solids, and planes."""

    def allow(self, doc, obj, sub):
        target = _target(obj, sub)
        if getattr(target, "TypeId", "") in PLANES:
            return True
        if getattr(target, "TypeId", "") == SKETCH or not sub.rsplit(".", 1)[-1].startswith("Face"):
            return False
        try:
            face = obj.getSubObject(sub)
        except Exception:
            return False
        return getattr(face, "ShapeType", "") == "Face" and face.Surface.TypeId == "Part::GeomPlane"


class _Sketches:
    """Selection gate: these sketches (and the shapes in them)."""

    def __init__(self, sketches):
        self._names = {(s.Document.Name, s.Name) for s in sketches}

    def allow(self, doc, obj, sub):
        target = _target(obj, sub)
        return target is not None and (target.Document.Name, target.Name) in self._names


class _FeaturesOf:
    """Selection gate: a part's features (in the view: their faces and edges)."""

    def __init__(self, bodies):
        self._names = {(o.Document.Name, o.Name) for b in bodies for o in b.Group if o.isDerivedFrom("PartDesign::Feature")}

    def allow(self, doc, obj, sub):
        target = _target(obj, sub)
        return target is not None and (target.Document.Name, target.Name) in self._names


class _Picking:
    def __init__(self, command, gate, note, shown):
        self.command = command
        self.gate = gate
        self.note = note
        self.shown = shown  # view objects shown for the picking, to hide again
        self.doc = FreeCAD.ActiveDocument.Name
        self.key_filter = None


_picking = None


def picking():
    """The command waiting for a pick, or None."""
    return _picking.command if _picking is not None else None


def _say(note):
    from studio.shell import window

    studio_window = window.current()
    if studio_window is not None:
        studio_window.say(note)


def _active_body():
    view = getattr(FreeCADGui.ActiveDocument, "ActiveView", None) if FreeCADGui.ActiveDocument else None
    try:
        return view.getActiveObject("pdbody") if view is not None else None
    except Exception:
        return None


def _used(sketch) -> bool:
    for user in sketch.InList:
        profile = getattr(user, "Profile", None)
        if profile and profile[0] == sketch:
            return True
    return False


def _show(view_objects):
    shown = []
    for vo in view_objects:
        if not vo.Visibility:
            vo.Visibility = True
            shown.append(vo)
    return shown


def _start(command, gate, note, shown):
    global _picking
    import StudioGui

    _picking = _Picking(command, gate, note, shown)
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelectionGate(gate)
    _picking.key_filter = StudioGui.add_key_filter(_on_key)
    _say(note)


def cancel():
    """Ends the picking, putting things back as they were."""
    global _picking
    picked, _picking = _picking, None
    if picked is None:
        return
    import StudioGui

    if picked.key_filter is not None:
        StudioGui.remove_key_filter(picked.key_filter)
    try:
        FreeCADGui.Selection.removeSelectionGate()
    except Exception:
        pass
    for vo in picked.shown:
        try:
            vo.Visibility = False
        except Exception:  # its object is gone
            pass
    _say("")


def _on_key(kind, key, modifiers) -> bool:
    if _picking is None or key != _ESCAPE or kind not in (_SHORTCUT_OVERRIDE, _KEY_PRESS):
        return False
    if kind == _KEY_PRESS:
        QtCore.QTimer.singleShot(0, cancel)
    return True


def _picked():
    """A pick passed the gate: the tool starts with it."""
    picked = _picking
    if picked is None:
        return
    selection = FreeCADGui.Selection.getSelectionEx("", 0)
    cancel()  # the gate and the sketches shown go; the pick stays selected
    if not selection:
        return
    for sel in selection:
        for sub in sel.SubElementNames or ("",):
            FreeCADGui.Selection.addSelection(sel.DocumentName, sel.ObjectName, sub)
    if picked.command in PATTERN_TOOLS:
        _features_for_faces()
    from studio.shell import app

    app.command_service().run(picked.command)


class _Watch:
    """Selection observer (a pick) and document observer (another design)."""

    def addSelection(self, doc, obj, sub, point):
        if _picking is not None and doc == _picking.doc:
            QtCore.QTimer.singleShot(0, _picked)

    @staticmethod
    def _name(gui_document):
        return getattr(getattr(gui_document, "Document", None), "Name", None)

    def slotDeletedDocument(self, gui_document):
        if _picking is not None and self._name(gui_document) == _picking.doc:
            cancel()

    def slotActivateDocument(self, gui_document):
        if _picking is not None and self._name(gui_document) != _picking.doc:
            cancel()


def _element(name):
    """The element a pick names ("Edge4"), without the path or FreeCAD's mapped name before it (";#36:1;:H4e9,E.")."""
    return name.rpartition(".")[2]


def _sketch_on_the_face_beside_an_edge():
    """A single edge picked: the flat face next to it, facing the viewer, picked instead."""
    selection = FreeCADGui.Selection.getSelectionEx("", 1)  # resolved: the feature itself and its element
    if len(selection) != 1 or len(selection[0].SubElementNames) != 1:
        return
    sel = selection[0]
    element = _element(sel.SubElementNames[0])
    shape = getattr(sel.Object, "Shape", None)
    view = FreeCADGui.ActiveDocument.ActiveView if FreeCADGui.ActiveDocument else None
    if not element.startswith("Edge") or shape is None or view is None:
        return
    face = sketch_faces.face_beside(shape, element, FreeCAD.Vector(*view.getViewDirection()) * -1)
    if face is None:
        return
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(sel.Object, face)


def _one_face_or_plane_picked():
    """Is what's picked one flat face or one plane, something a sketch can go on?"""
    gate = _FlatFacesAndPlanes()
    picks = [(sel.Object, sub) for sel in FreeCADGui.Selection.getSelectionEx("", 0)
             for sub in sel.SubElementNames or ("",)]
    return len(picks) == 1 and gate.allow(None, *picks[0])


def _features_for_faces():
    """Faces or edges picked of a part's features: the features that made them picked instead."""
    wanted = []
    for sel in FreeCADGui.Selection.getSelectionEx("", 1):  # resolved: the features and their elements
        owner = sel.Object
        if owner is None or not owner.isDerivedFrom("PartDesign::Feature"):
            return  # something else picked (a sketch): left as it is
        for sub in sel.SubElementNames or ("",):
            element = _element(sub)
            made = feature_pick.feature_of(owner, element) if element.startswith(("Face", "Edge")) else owner
            if made not in wanted:
                wanted.append(made)
    if not wanted:
        return
    FreeCADGui.Selection.clearSelection()
    for feature in wanted:
        FreeCADGui.Selection.addSelection(feature)


def take(name) -> bool:
    """The command service's `instead` hook: True when the tool asks for a pick first."""
    if _picking is not None:
        cancel()  # another tool: the picking ends
    if name not in SKETCH_TOOLS and name not in PROFILE_TOOLS and name not in PATTERN_TOOLS:
        return False
    if FreeCAD.ActiveDocument is None:
        return False
    if FreeCADGui.Selection.getSelectionEx("", 0):
        if name in PATTERN_TOOLS:
            _features_for_faces()
        if name not in SKETCH_TOOLS:
            return False
        _sketch_on_the_face_beside_an_edge()
        if _one_face_or_plane_picked():
            return False
        # Nothing a sketch can go on (a sketch just cancelled stays picked): asked for, as with nothing picked.
        # FreeCAD opened its Attachment panel, and its Cancel ended in an access violation (POLISH #85).
        FreeCADGui.Selection.clearSelection()
    body = _active_body()
    # No part active (a design just opened): any part's faces, sketches or features; the pick's part becomes the active
    # one as the tool starts (studio.shell.assembly), where FreeCAD asked which part, or opened its Attachment panel.
    bodies = [body] if body is not None else [o for o in FreeCAD.ActiveDocument.Objects
                                              if o.TypeId == "PartDesign::Body"]
    if not bodies:
        return False  # FreeCAD makes a part first, as before
    if name in SKETCH_TOOLS:
        shown = []
        if body is not None:  # the active part's planes; with none active, faces only
            origin = body.Origin
            planes = [o for o in origin.OriginFeatures if o.TypeId in PLANES]
            shown = _show([origin.ViewObject] + [p.ViewObject for p in planes])
        _start(name, _FlatFacesAndPlanes(), SKETCH_NOTE, shown)
        return True
    if name in PATTERN_TOOLS:
        if not any(o.isDerivedFrom("PartDesign::Feature") for b in bodies for o in b.Group):
            return False
        _start(name, _FeaturesOf(bodies), FEATURE_NOTE.format(tool=PATTERN_TOOLS[name]), [])
        return True
    sketches = [o for b in bodies for o in b.Group if o.TypeId == SKETCH]
    if not sketches or (body is not None and sum(1 for s in sketches if not _used(s)) == 1):
        return False  # FreeCAD says to make one, or takes the one not used yet
    _start(name, _Sketches(sketches), PROFILE_NOTE.format(tool=PROFILE_TOOLS[name]),
           _show([s.ViewObject for s in sketches]))
    return True

_installed = False


def install_once():
    global _installed
    if _installed:
        return
    _installed = True
    from studio.shell import app

    app.command_service().instead.append(take)
    watch = _Watch()
    FreeCADGui.Selection.addObserver(watch)
    FreeCADGui.addDocumentObserver(watch)
