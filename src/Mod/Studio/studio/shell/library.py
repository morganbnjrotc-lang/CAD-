# SPDX-License-Identifier: LGPL-2.1-or-later
"""The library in the app (PLAN 5.11, 5.12; docs/adr/0029, 0030; studio.services.library, holes_for).

**Library** (Assemble, and Insert) opens a panel: Studio's own parts (screws, nuts, washers, pins, bearings, gears)
by size and length, and the user's own (My Parts). Insert puts them in the design:
- at each point of the picked sketch (one per point), or at the picked face's spot, pointing in, snapped to a
  building block point they fit there; with **Make its hole** (a screw or pin; cutting it is the start, the user's
  pick 2026-12-05), each cuts its own hole there, threaded or clearance, its head flush unless Flush is off;
- a hex nut or washer on the picked screws (a screw picked, or one at a picked spot), or on a picked part's own
  thread (the crankshaft's end), in their size to start with, run down tight, clamping what they go through
  (studio.services.fasten);
- with nothing picked, beside the design.
Everything inserted is one undo step; anything going wrong part way leaves nothing behind and says what.
The panel says where the parts will go, following the picks (Ctrl+Z can drop them), and after Insert which fit nothing
at their picked spots: in where they were put, joined to nothing. A screw's or pin's length
starts in its size's units. **Save to Library** keeps the picked part in My Parts.
"""

import os
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets  # FreeCAD's PySide shim

from studio.services import assembly
from studio.services import fasten
from studio.services import holes_for
from studio.services import library as service

STEP_NAME = "Library"
OWN = "My Parts"
# Make its hole: the first is the start, a cut (the user, 2026-12-05: "the default for dowel pins and screws should be
# yes to cut")
HOLES = {"Socket head screw": ["Threaded", "Clearance", "No"], "Countersunk screw": ["Threaded", "Clearance", "No"],
         "Dowel pin": ["Yes", "No"]}

_panel = None


def current_panel():
    return _panel


def icon_path(name="library"):
    return os.path.join(FreeCAD.getHomePath(), "Mod", "Studio", "Resources", "icons", "line", f"{name}.svg")


def can_open():
    return FreeCAD.ActiveDocument is not None and not FreeCADGui.Control.activeDialog()


def start():
    panel = Panel(FreeCAD.ActiveDocument)
    dialog = FreeCADGui.Control.showDialog(panel)
    if dialog is not None:
        dialog.setAutoCloseOnDeletedDocument(True)
        dialog.setDocumentName(panel.doc.Name)
    return panel


def spots(faces=False):
    """Where the picks say to put parts: [(origin, inward, the part picked on)] — each point of a picked sketch,
    or each picked face's spot (where it was clicked, else its middle); with `faces`, whether each is a face's too."""
    import Part

    found = []
    for pick in FreeCADGui.Selection.getSelectionEx("", 0):
        obj = pick.Object
        for sub, point in zip(pick.SubElementNames or [""], list(pick.PickedPoints) + [None] * 8):
            leaf = obj.getSubObject(sub, retType=1) if sub else obj
            if leaf is not None and leaf.TypeId == "Sketcher::SketchObject":
                points, normal = service.sketch_points(leaf)
                found += [(p, normal * -1, assembly.part_of(leaf), False) for p in points]
                continue
            element = sub.split(".")[-1] if sub else ""
            if element.startswith("Face"):
                face = obj.getSubObject(sub)
                if point is not None and face.distToShape(Part.Vertex(point))[0] > 0.1:
                    point = None  # picked with no point: FreeCAD gives (0, 0, 0) (POLISH #163)
                u0, u1, v0, v1 = face.ParameterRange
                at = point if point is not None else face.CenterOfMass
                u, v = face.Surface.parameter(at) if point is not None else ((u0 + u1) / 2, (v0 + v1) / 2)
                # the part picked: a copy's own (Clone's link), not the part it is another of (POLISH #148)
                found.append((at, face.normalAt(u, v) * -1, assembly.picked_part(obj, sub), True))
    return found if faces else [spot[:3] for spot in found]


class Panel:
    def __init__(self, doc):
        global _panel
        _panel = self
        self.doc = doc
        self.picks = []  # what the last insert went by: [(document, object, [its subelements])]
        self._units = None  # the units of the size the length was last started for
        self._followed = None  # (item, the screws) a nut's or washer's size was last started for
        self._auto_size = None  # the size it was started at
        self.form = self._build()
        self._item_changed()
        self._watch = _Watch(self)
        FreeCADGui.Selection.addObserver(self._watch)
        FreeCAD.addDocumentObserver(self._watch)

    def _build(self):
        from PySide import QtGui

        form = QtWidgets.QWidget()
        form.setObjectName("StudioLibraryPanel")
        form.setWindowTitle("Library")
        form.setWindowIcon(QtGui.QIcon(icon_path()))
        rows = QtWidgets.QFormLayout(form)
        self.item = QtWidgets.QComboBox(objectName="libraryItem")
        self.item.addItems(list(service.items()) + [OWN])
        self.item.currentIndexChanged.connect(self._item_changed)
        rows.addRow("Part", self.item)
        self.size = QtWidgets.QComboBox(objectName="librarySize")
        self.size.currentIndexChanged.connect(self._size_changed)
        rows.addRow("Size", self.size)
        self.length = FreeCADGui.UiLoader().createWidget("Gui::QuantitySpinBox", form)
        self.length.setObjectName("libraryLength")
        self.length.setProperty("unit", "mm")
        self.length.setProperty("minimum", 1.0)
        rows.addRow("Length", self.length)
        self.teeth = QtWidgets.QSpinBox(objectName="libraryTeeth")
        self.teeth.setRange(8, 200)
        self.teeth.setValue(service.GEAR["teeth"])
        rows.addRow("Teeth", self.teeth)
        self.hole = QtWidgets.QComboBox(objectName="libraryHole")
        rows.addRow("Make its hole", self.hole)
        self.flush = QtWidgets.QCheckBox("Head flush (counterbored)", objectName="libraryFlush")
        self.flush.setChecked(True)
        rows.addRow(self.flush)
        self.where = QtWidgets.QLabel(objectName="libraryWhere", wordWrap=True)
        rows.addRow(self.where)
        # what was inserted, above the button: under it, the app's short panel cut it off (2026-12-05)
        self.said = QtWidgets.QLabel(objectName="librarySaid", wordWrap=True)
        rows.addRow(self.said)
        insert = QtWidgets.QPushButton("Insert", objectName="libraryInsert")
        insert.clicked.connect(self.insert)
        rows.addRow(insert)
        return form

    def _item_changed(self, *_):
        item = self.item.currentText()
        self._units = None  # a new item starts at its own length
        self.size.clear()
        if item == OWN:
            self.size.addItems(list(service.own_parts()))
        else:
            self.size.addItems(service.items()[item])
        self.length.setEnabled(item in service.HAS_LENGTH)
        self.teeth.setEnabled(item == "Spur gear")
        holes = HOLES.get(item, ["No"])
        self.hole.clear()
        self.hole.addItems(holes)
        self.hole.setEnabled(len(holes) > 1)
        self.flush.setEnabled(item == "Socket head screw")
        self._followed = None
        self.say_where()

    def _size_changed(self, *_):
        """A size in other units (1/4 in after 6 mm) starts the length again, in its units; the user's length
        stays otherwise."""
        item, size = self.item.currentText(), self.size.currentText()
        start = service.length_to_start(item, size) if size and item != OWN else None
        if start is None:
            return
        units = service.units_of(size)
        if units != self._units:
            self.length.setProperty("rawValue", start)
            self._units = units

    def forget_result(self):
        if self._alive():
            self.said.setText("")

    def _alive(self):
        """Whether the panel is showing. One closed other than by Close (FreeCAD can close a task's panel without
        asking it, setting its form to None) stops listening: its watchers went on at each pick and Ctrl+Z, at widgets
        gone ("Internal C++ object already deleted", in red: the clamp try's log, 2026-12-06)."""
        if _panel is not self:
            return False
        try:
            if self.form is not None:
                self.form.objectName()
                return True
        except RuntimeError:  # its widgets deleted
            pass
        self._stop()
        return False

    def _stop(self):
        global _panel
        if _panel is self:
            _panel = None
        FreeCADGui.Selection.removeObserver(self._watch)
        FreeCAD.removeDocumentObserver(self._watch)

    def say_where(self):
        """Where Insert puts the parts, as the picks are now; a nut or washer starts in the picked screws' size."""
        if not self._alive():
            return
        screws = screws_picked(self.doc) if self.item.currentText() in fasten.ONTO else []
        if screws:
            self._follow(screws)
            if len(screws) == 1 and not fasten.is_library_screw(screws[0]):
                self.where.setText(f"Goes on {screws[0].Label}'s thread, run down tight")
            else:
                self.where.setText(f"Goes on {len(screws)} screw{'s' if len(screws) != 1 else ''}, run down tight")
            return
        found = spots()
        self.where.setText(f"Goes at {len(found)} picked spot{'s' if len(found) != 1 else ''}" if found else
                           "Goes beside the design. Pick a sketch (a part at each of its points) or a face first "
                           "to put it there")

    def _follow(self, screws):
        """The size starts as the first picked screw's, again when the item or the screws picked change; the user's
        size kept otherwise."""
        key = (self.item.currentText(), tuple(s.Name for s in screws))
        if key == self._followed:
            return
        self._followed = key
        size = fasten.size_of(screws[0])
        if self.size.findText(size) >= 0:
            self.size.setCurrentText(size)
            self._auto_size = size

    def insert(self):
        """The chosen part put in the design: at the picked spots, or beside it (one undo step). Returns the parts."""
        item, size = self.item.currentText(), self.size.currentText()
        if not size:
            return []
        self.picks = _picks()
        self._at_spots = False
        self.doc.openTransaction(STEP_NAME)
        try:
            if item == OWN:
                made = assembly.insert(self.doc, service.own_parts()[size], link=False)
            else:
                made = self._insert(item, size)
            # inside the undo step: the parts' joints FreeCAD renames to follow the new holes are put back by its
            # Ctrl+Z too (recomputed after it, they weren't: "Broken link" in red, the play test 2026-12-06)
            self.doc.recompute()
        except ValueError as e:  # a refusal: it says why
            self.doc.abortTransaction()
            self.pick_again()
            self.said.setText(str(e))
            return []
        except Exception as e:  # noqa: BLE001 (anything else part way, as FreeCAD's joint code: nothing kept, said)
            self.doc.abortTransaction()
            self.pick_again()
            FreeCAD.Console.PrintError(f"Library: {traceback.format_exc()}")
            self.said.setText(f"Couldn't insert the {item.lower()} {size}: {e}. Nothing was changed.")
            return []
        self.doc.commitTransaction()
        self.pick_again()
        self.said.setText(f"Inserted {len(made)}: {_in_short(made)}{_loose_note(made) if self._at_spots else ''}")
        return made

    def pick_again(self):
        """The picks the last insert went by, picked again if nothing is picked now (FreeCAD drops every pick
        when a design closes: the thread tables' scratch one, read for a session's first screw), as far as they
        are still there: the next part goes at the same spots (the user's screws by mistake, Ctrl+Z, pins)."""
        if not self._alive() or FreeCADGui.Selection.getSelectionEx("", 0):
            return
        for doc_name, obj_name, subs in self.picks:
            doc = FreeCAD.listDocuments().get(doc_name)
            if doc is None or doc.getObject(obj_name) is None:
                continue
            for sub in subs or [""]:
                try:
                    FreeCADGui.Selection.addSelection(doc_name, obj_name, sub)
                except Exception:  # noqa: BLE001 (a path that's gone: not picked)
                    pass

    def _insert(self, item, size):
        length = float(self.length.property("rawValue")) if item in service.HAS_LENGTH else None
        teeth = self.teeth.value() if item == "Spur gear" else None
        how = {"Threaded": "threaded", "Clearance": "clearance", "Yes": "pin"}.get(self.hole.currentText())
        screws = screws_picked(self.doc) if item in fasten.ONTO else []
        if screws:  # each its own screw's size, unless the user chose one
            return [fasten.onto(screw, item, None if size == self._auto_size else size) for screw in screws]
        found = spots(faces=True)
        self._at_spots = bool(found)
        if how is None or not found:
            # a face clicked: into a fitting point on that part (a bearing on its seat's floor); a sketch's point:
            # right there
            return service.insert(self.doc, item, size, length, teeth,
                                  at=[(at, inward, body) if face else (at, inward) for at, inward, body, face in found])
        made = []
        for at, inward, body, _face in found:
            part = service.make(self.doc, item, size, length, teeth)
            holes_for.make(body, part, at, inward, how=how, flush=self.flush.isChecked())
            made.append(part)
        return made

    def getStandardButtons(self):
        return QtWidgets.QDialogButtonBox.Close

    def accept(self):
        return self.reject()

    def reject(self):
        self._stop()
        FreeCADGui.Control.closeDialog()
        return True


def _loose_note(parts):
    """What of `parts`, put at picked spots, fits nothing there: it went in where it was put, joined to nothing (engine
    batch 9: a 120-tooth gear's bore too big for the stub it was put on; the panel said only "Inserted 1")."""
    loose = service.loose(parts)
    if not loose:
        return ""
    if len(parts) == 1:
        return ". Not joined: it fits nothing at the picked spot, so it stays where it was put"
    return f". {len(loose)} not joined: they fit nothing at their picked spots, so they stay where they were put"


def _in_short(parts):
    """What `parts` are, alike ones counted: "Socket head screw M6 x 16 mm", "Washer M6 ×2, Hex nut M6". One line:
    a line naming each part (four screws, four lines) pushed Insert out of the app's short panel."""
    counts = {}
    for part in parts:
        what = service.describe(part) if service.is_library_part(part) else part.Label
        counts[what] = counts.get(what, 0) + 1
    if len(counts) == 1:
        return next(iter(counts))
    return ", ".join(what if n == 1 else f"{what} ×{n}" for what, n in counts.items())


def screws_picked(doc):
    """The library screws picked (whole, or a face of one), or parts with a thread of their own, then those at the
    picked spots (a sketch's point a screw was put at): each once, in pick order."""
    found = []
    for pick in FreeCADGui.Selection.getSelectionEx("", 0):
        for sub in pick.SubElementNames or [""]:
            leaf = pick.Object.getSubObject(sub, retType=1) if sub else pick.Object
            part = assembly.part_of(leaf) if leaf is not None else None
            if fasten.is_screw(part) and part not in found:
                found.append(part)
    places = spots()
    among = fasten.threads(doc) if places else []
    for at, inward, _ in places:
        screw = fasten.screw_at(doc, at, inward, among)
        if screw is not None and screw not in found:
            found.append(screw)
    return found


def _picks():
    return [(s.DocumentName, s.ObjectName, list(s.SubElementNames)) for s in FreeCADGui.Selection.getSelectionEx("", 0)]


class _Watch:
    """Keeps the panel's "where it goes" to the picks: as they change, and after Ctrl+Z or redo (which can drop
    them; the user's dowel pins went beside the design while the panel still said the sketch's points)."""

    def __init__(self, panel):
        self.panel = panel

    def addSelection(self, *_):
        self._later()

    def removeSelection(self, *_):
        self._later()

    def setSelection(self, *_):
        self._later()

    def clearSelection(self, *_):
        self._later()

    def slotUndoDocument(self, *_):
        self._undone()

    def slotRedoDocument(self, *_):
        self._undone()

    def _undone(self):
        """Ctrl+Z or redo: what the panel last said it inserted may not be there any more; the picks it went by
        come back if they went."""
        QtCore.QTimer.singleShot(0, self.panel.forget_result)
        QtCore.QTimer.singleShot(0, self.panel.pick_again)
        self._later()

    def _later(self):
        QtCore.QTimer.singleShot(0, self.panel.say_where)


def can_save():
    return any(assembly.part_of(o) is not None for o in FreeCADGui.Selection.getSelection())


def save_picked():
    part = next(assembly.part_of(o) for o in FreeCADGui.Selection.getSelection() if assembly.part_of(o) is not None)
    path = service.save(part)
    FreeCADGui.setActiveDocument(part.Document.Name)
    FreeCADGui.getMainWindow().statusBar().showMessage(f"{part.Label} kept in your library (My Parts)", 8000)
    return path
