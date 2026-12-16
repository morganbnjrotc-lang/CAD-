# SPDX-License-Identifier: LGPL-2.1-or-later
"""Extrude or cut by direction in the app, like Fusion (PLAN 3.5; studio.services.extrude decides), and their
panel Inventor's way (engine batch 1).

While Part Design's Extrude (Pad) or Cut (Pocket) panel is open, Studio waits for the mouse to be let go
(the end of a drag of the length arrow, or of a click on it, which turns it around). A new extrude let
go pointing into the part becomes a cut, a new cut let go pointing out of it an extrude, straight away:
Studio presses the panel's OK, takes that step back and starts the other tool on the same sketch with
the same length, so the other tool's panel shows the result and its Cancel leaves nothing.

Whatever else ends a panel pointing the other way (a typed length and Return, Finish, an existing
feature edited) is redone as the other feature, as one undo step.

Swapping the feature while its panel stays open isn't possible: FreeCAD's resetEdit, which closing the
panel needs, commits the panel's transaction. So Studio uses only FreeCAD's own steps: OK, undo, the
other tool's command.

The panel is reorganized as Inventor's and gets a toolbar in the 3D view (StudioGui.restyle_extrude; the user,
2026-12-07: "take some inspiration from Inventor's extrude toolbar"): Direction, Extents, Distance, then Output:
Join, Cut, Intersect. An output the user picks is theirs (`choose`): the other feature takes this one's place with
its distances and the way it points, and from then on it is never switched by the way it points. Except that a Cut or
Intersect picked for an extrude that reaches none of the part goes into it when that way does, as Inventor's: a
pocket sketched on a face and extruded out of it had cut nothing (`extrude.cuts_the_other_way`, POLISH #95). The user's deck
plate, an extrude flipped down into the open crankcase, had become a cut on its own (engine batch 1: "it wasn't
showing what was to be extruded").
"""

from dataclasses import dataclass, replace

import FreeCAD
import FreeCADGui
from PySide import QtCore  # FreeCAD's PySide shim

from studio.services import extrude

REVOLUTION, GROOVE = "PartDesign::Revolution", "PartDesign::Groove"
COMMAND = {extrude.PAD: "PartDesign_Pad", extrude.POCKET: "PartDesign_Pocket", REVOLUTION: "PartDesign_Revolution",
           GROOVE: "PartDesign_Groove"}
KINDS = set(COMMAND)  # the features with Inventor's panel and Output (Join, Cut, Intersect)
FAMILIES = ({"join": extrude.PAD, "cut": extrude.POCKET}, {"join": REVOLUTION, "cut": GROOVE})
STEP_NAME = {extrude.PAD: "Extrude", extrude.POCKET: "Cut"}
OUTPUTS = ("join", "cut", "intersect")
OPERATION = {"join": None, "cut": 0, "intersect": 1}  # a cut's: Subtraction, Common
SIDES = {"One side": 0, "Two sides": 1, "Symmetric": 2}  # FreeCAD's panel's list
ICONS = {"one way": "extrude-one-way", "flipped": "extrude-flipped", "symmetric": "extrude-symmetric",
         "two ways": "extrude-two-ways", "join": "extrude", "cut": "cut", "intersect": "extrude-intersect",
         "finish": "finish", "cancel": "cancel"}


@dataclass(frozen=True)
class _Panel:
    """An open Extrude or Cut panel."""

    doc: str
    name: str  # the feature's
    new: bool  # made by this panel's tool, not an existing feature edited
    # The document's finished undo steps when the panel opened (newest first), and the transaction FreeCAD had
    # booked then: a new feature's step is already open (FreeCAD lists it first among the undo steps), an edit's
    # opens once something changes.
    steps_before: tuple
    booked: int
    chosen: bool = False  # the user picked Join, Cut or Intersect: never switched by the way it points

    def step_is_last(self, doc) -> bool:
        """Whether the document's last undo step is the panel's, just committed: a step was committed since the
        panel opened (another transaction is booked) and the steps before are the ones under it. Not by counting:
        FreeCAD keeps 20 undo steps, and past that the count stays (engine batch 2, the user's journal: Cut
        finished the extrude at 1 in and stopped there)."""
        if doc.HasPendingTransaction or doc.getBookedTransactionID() == self.booked:
            return False
        after = tuple(doc.UndoNames)
        return bool(after) and after[1:] == self.steps_before[: len(after) - 1] and len(after) >= len(self.steps_before)


def _kind(view_provider):
    return getattr(getattr(view_provider, "Object", None), "TypeId", "")


class _Created:
    """FreeCAD document observer: the last Extrude or Cut made, to tell a new one from one edited."""

    def __init__(self):
        self.last = None

    def slotCreatedObject(self, obj):
        if obj.TypeId in KINDS:
            self.last = (obj.Document.Name, obj.Name)


class Watcher:
    """FreeCADGui document observer for Extrude and Cut panels opening and closing."""

    def __init__(self, created):
        self._created = created
        self._panel = None
        self._watch = None  # StudioGui.watch_mouse_release id while a panel is open
        self._busy = False  # switching: the OK and the undo are Studio's own
        self._chosen_for = None  # (document, sketch) the user picked an output for: the next panel on it

    # -- the panel opens and closes ----------------------------------------------------------
    def slotInEdit(self, view_provider):
        if _kind(view_provider) not in KINDS:
            return
        obj = view_provider.Object
        doc = obj.Document
        steps = tuple(doc.UndoNames)
        steps_before = steps[1:] if doc.HasPendingTransaction else steps  # without the panel's own, if open
        new = self._created.last == (doc.Name, obj.Name)
        self._created.last = None  # new only for the panel its tool opened, not when edited later
        profile = obj.Profile[0].Name if obj.Profile else None
        chosen = (new and self._chosen_for == (doc.Name, profile)) or bool(getattr(obj, extrude.PICKED, ""))
        self._chosen_for = None
        self._panel = _Panel(doc.Name, obj.Name, new, steps_before, doc.getBookedTransactionID(), chosen)
        if self._watch is None:
            import StudioGui

            self._watch = StudioGui.watch_mouse_release(self._let_go)
        panel = self._panel
        QtCore.QTimer.singleShot(0, lambda: _restyle(panel))

    def slotResetEdit(self, view_provider):
        if _kind(view_provider) not in KINDS:
            return
        panel, self._panel = self._panel, None
        self._stop_watching()
        if panel is not None and not self._busy:
            QtCore.QTimer.singleShot(0, lambda: self._after_panel(panel))

    def slotDeletedDocument(self, gui_document):
        """A document closed with its panel open: FreeCAD doesn't tell that its edit ended."""
        if self._panel is not None and self._panel.doc == gui_document.Document.Name:
            self._panel = None
            self._stop_watching()

    def _stop_watching(self):
        if self._watch is not None:
            import StudioGui

            StudioGui.unwatch_mouse_release(self._watch)
            self._watch = None

    # -- the user picks Join, Cut or Intersect ---------------------------------------------------
    def choose(self, choice):
        """Inventor's Output, picked in the panel or the view's toolbar: "join", "cut" or "intersect"."""
        panel = self._panel
        feature = _feature(panel)
        if feature is None or choice not in OUTPUTS or self._busy or not panel.new:
            return
        target, operation = _target(feature.TypeId, choice), OPERATION[choice]
        if feature.TypeId == target:  # Cut and Intersect: the same feature, its operation (StudioGui sets it)
            extrude.mark_picked(feature, choice)
            self._panel = replace(panel, chosen=True)
            return
        settings = dict(_carried(feature, target, operation), picked=choice)
        if target == extrude.POCKET and extrude.cuts_the_other_way(feature):
            settings["reversed"] = not settings["reversed"]  # into the part, as Inventor's cut (POLISH #95)
        self._chosen_for = (panel.doc, feature.Profile[0].Name)
        self._busy = True
        profile = feature.Profile
        QtCore.QTimer.singleShot(0, lambda: self._accept(panel, profile, settings, target))

    # -- the mouse let go while the panel is open --------------------------------------------
    def _let_go(self):
        panel = self._panel
        feature = _feature(panel)
        if feature is None or not _in_edit(panel, feature):  # the panel went away without telling
            self._panel = None
            self._stop_watching()
            return
        if not panel.new or self._busy or panel.chosen:
            return
        target = extrude.becomes(feature)
        if target is None:
            return
        profile, length = feature.Profile, abs(feature.Length.Value)
        self._busy = True
        # Not from inside the mouse watch's call: closing the panel stops that watch.
        QtCore.QTimer.singleShot(0, lambda: self._accept(panel, profile, {"length": length}, target))

    def _accept(self, panel, profile, settings, target):
        dialog = FreeCADGui.Control.activeTaskDialog()
        if dialog is None:
            self._busy = False
            return
        dialog.accept()  # FreeCAD's OK: commits the feature as it is (nothing to see yet)
        QtCore.QTimer.singleShot(0, lambda: self._start_other(panel, profile, settings, target))

    def _start_other(self, panel, profile, settings, target):
        try:
            doc = FreeCAD.getDocument(panel.doc)
            if FreeCADGui.Control.activeDialog() or not panel.step_is_last(doc):
                return  # FreeCAD refused the OK, or something else happened meanwhile
            doc.undo()
        finally:
            self._busy = False
        FreeCADGui.Selection.clearSelection()
        sketch, names = profile[0], [name for name in profile[1] if name]
        for name in names or [""]:  # the regions picked (PLAN 3.16), or the whole sketch
            FreeCADGui.Selection.addSelection(sketch, name)
        FreeCADGui.runCommand(COMMAND[target], 0)
        QtCore.QTimer.singleShot(0, lambda: _take(settings))

    # -- a panel ended pointing the other way ------------------------------------------------
    def _after_panel(self, panel):
        if panel.chosen:
            return  # the user's own pick
        feature = _feature(panel)
        if feature is None or _in_edit(panel, feature):
            return  # cancelled, or still being edited
        target = extrude.becomes(feature)
        doc = feature.Document
        if target is None or not panel.step_is_last(doc):
            return  # right as it is, or the last undo step isn't the panel's
        body = feature.getParentGeoFeatureGroup()
        kind, profile, length = feature.TypeId, feature.Profile, feature.Length.Value
        reversed_, refine = feature.Reversed, feature.Refine
        doc.undo()  # the panel's step: the feature is gone again, or back as it was before the edit
        doc.openTransaction(STEP_NAME[target])
        again = doc.getObject(panel.name) or body.newObject(kind, panel.name)
        again.Profile, again.Length, again.Reversed, again.Refine = profile, length, reversed_, refine
        doc.recompute()
        other = extrude.switch(again)
        _show_result(other)
        doc.recompute()
        doc.commitTransaction()


def _feature(panel):
    if panel is None or panel.doc not in FreeCAD.listDocuments():
        return None
    return FreeCAD.getDocument(panel.doc).getObject(panel.name)


def _in_edit(panel, feature):
    view_provider = FreeCADGui.getDocument(panel.doc).getInEdit()
    return getattr(view_provider, "Object", None) == feature


def _show_result(feature):
    """As Part Design's tools leave it: the new feature shows, its sketch and the solid before it don't."""
    feature.Visibility = True
    feature.Profile[0].Visibility = False
    if feature.BaseFeature is not None:
        feature.BaseFeature.Visibility = False


def _target(kind, choice):
    """The feature type an output is in a feature's family: Extrude's (Pad, Pocket) or Revolve's (Revolution,
    Groove); Cut and Intersect are one type."""
    family = next(f for f in FAMILIES if kind in f.values())
    return family["join" if choice == "join" else "cut"]


def _output(feature):
    if feature.TypeId in (extrude.PAD, REVOLUTION):
        return "join"
    return "intersect" if getattr(feature, "Operation", "Subtraction") == "Common" else "cut"


def _points_along_its_sketch(feature) -> bool:
    """Whether the feature goes out of its sketch's front: a Pad does unless turned, a Pocket the other way."""
    turned = (feature.Length.Value < 0) != bool(feature.Reversed)
    return not turned if feature.TypeId == extrude.PAD else turned


def _carried(feature, target, operation) -> dict:
    """What the other feature takes over when the user picks it: its distances (angles), its sides, the way it
    points (a Pad and a Pocket point opposite ways when not reversed; a revolve turns the same way either), its
    axis, a Cut's or Intersect's operation."""
    if feature.TypeId in (REVOLUTION, GROOVE):
        return _carried_revolve(feature, operation)
    along = _points_along_its_sketch(feature)
    settings = {"sides": SIDES.get(feature.SideType, 0),
                "reversed": (not along) if target == extrude.PAD else along}
    if feature.Type == "Length":
        settings["length"] = abs(feature.Length.Value)
    if feature.SideType == "Two sides":
        settings["length2"] = abs(feature.Length2.Value)
    if operation is not None:
        settings["operation"] = operation
    return settings


def _carried_revolve(feature, operation) -> dict:
    import StudioGui

    settings = {"sides": SIDES.get(getattr(feature, "SideType", "One side"), 0), "reversed": bool(feature.Reversed)}
    axis = StudioGui.widget_state("axis")  # the panel's list of the sketch's axes: the same in the other's panel
    if axis is not None and axis.get("index", -1) >= 0:
        settings["axis"] = axis["index"]
    if getattr(feature, "Type", "Angle") == "Angle":
        settings["angle"] = feature.Angle.Value
    if getattr(feature, "SideType", "") == "Two sides":
        settings["angle2"] = feature.Angle2.Value
    if operation is not None:
        settings["operation"] = operation
    return settings


def _restyle(panel):
    feature = _feature(panel)
    if feature is None:
        return
    import StudioGui

    from studio.services import icons
    from studio.viewmodels import feature_layouts

    layout = feature_layouts.for_type(feature.TypeId)
    if layout is None:
        return
    files = {name: icons.icon_path(drawing) for name, drawing in ICONS.items()}
    StudioGui.restyle_extrude(_output(feature), panel.new, files, layout.as_dict())


def _take(settings):
    """Puts what was carried over into the panel just opened (sizes in mm), the length selected for typing over."""
    import StudioGui

    if "axis" in settings:
        StudioGui.set_choice("axis", settings["axis"])
    if "sides" in settings:
        StudioGui.set_choice("sidesMode", settings["sides"])
    if "reversed" in settings:
        StudioGui.set_checked("checkBoxReversed", settings["reversed"])
    if "length2" in settings:
        StudioGui.set_field("lengthEdit2", settings["length2"])
    if "operation" in settings:
        StudioGui.set_choice("comboOperation", settings["operation"])
    if "angle2" in settings:
        StudioGui.set_field("revolveAngle2", settings["angle2"])
    if "length" in settings and StudioGui.set_field("lengthEdit", settings["length"]):
        StudioGui.focus_field("lengthEdit")
    if "angle" in settings and StudioGui.set_field("revolveAngle", settings["angle"]):
        StudioGui.focus_field("revolveAngle")
    if "picked" in settings:  # in the new panel's step: Cancel takes it with the feature
        view_provider = FreeCADGui.ActiveDocument.getInEdit() if FreeCADGui.ActiveDocument else None
        feature = getattr(view_provider, "Object", None)
        if getattr(feature, "TypeId", "") in KINDS:
            extrude.mark_picked(feature, settings["picked"])


def _choose(choice):
    if _watcher is not None:
        _watcher.choose(choice)


_watcher = None


def install_once():
    global _watcher
    if _watcher is None:
        created = _Created()
        FreeCAD.addDocumentObserver(created)
        _watcher = Watcher(created)
        FreeCADGui.addDocumentObserver(_watcher)
        try:
            import StudioGui

            StudioGui.on_extrude_output(_choose)
        except ImportError as exc:
            FreeCAD.Console.PrintWarning(f"Studio: Extrude without its Output buttons ({exc})\n")
    return _watcher
