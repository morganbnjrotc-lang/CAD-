# SPDX-License-Identifier: LGPL-2.1-or-later
"""The library in the app (PLAN 5.11, 5.12; docs/adr/0029, 0030; studio.services.library, holes_for).

**Library** (Assemble, and Insert) opens a panel: Studio's own parts (screws, nuts, washers, pins, bearings, gears)
by size and length, and the user's own (My Parts). Insert puts them in the design:
- at each point of the picked sketch (one per point), or at the picked face's spot, pointing in, snapped to a
  building block point they fit there; with **Make its hole** (a screw or pin), each cuts its own hole there,
  threaded or clearance, its head flush unless Flush is off;
- with nothing picked, beside the design.
Everything inserted is one undo step. **Save to Library** keeps the picked part in My Parts.
"""

import os

import FreeCAD
import FreeCADGui
from PySide import QtWidgets  # FreeCAD's PySide shim

from studio.services import assembly
from studio.services import holes_for
from studio.services import library as service

STEP_NAME = "Library"
OWN = "My Parts"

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


def spots():
    """Where the picks say to put parts: [(origin, inward, the part picked on)] — each point of a picked sketch,
    or each picked face's spot (where it was clicked, else its middle)."""
    found = []
    for pick in FreeCADGui.Selection.getSelectionEx("", 0):
        obj = pick.Object
        for sub, point in zip(pick.SubElementNames or [""], list(pick.PickedPoints) + [None] * 8):
            leaf = obj.getSubObject(sub, retType=1) if sub else obj
            if leaf is not None and leaf.TypeId == "Sketcher::SketchObject":
                points, normal = service.sketch_points(leaf)
                found += [(p, normal * -1, assembly.part_of(leaf)) for p in points]
                continue
            element = sub.split(".")[-1] if sub else ""
            if element.startswith("Face"):
                face = obj.getSubObject(sub)
                u0, u1, v0, v1 = face.ParameterRange
                at = point if point is not None else face.CenterOfMass
                u, v = face.Surface.parameter(at) if point is not None else ((u0 + u1) / 2, (v0 + v1) / 2)
                found.append((at, face.normalAt(u, v) * -1, assembly.part_of(leaf)))
    return found


class Panel:
    def __init__(self, doc):
        global _panel
        _panel = self
        self.doc = doc
        self.form = self._build()
        self._item_changed()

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
        insert = QtWidgets.QPushButton("Insert", objectName="libraryInsert")
        insert.clicked.connect(self.insert)
        rows.addRow(insert)
        return form

    def _item_changed(self, *_):
        item = self.item.currentText()
        self.size.clear()
        if item == OWN:
            self.size.addItems(list(service.own_parts()))
        else:
            self.size.addItems(service.items()[item])
        length = service.HAS_LENGTH.get(item)
        self.length.setEnabled(length is not None)
        if length is not None:
            self.length.setProperty("rawValue", length)
        self.teeth.setEnabled(item == "Spur gear")
        holes = {"Socket head screw": ["No", "Threaded", "Clearance"], "Dowel pin": ["No", "Yes"]}.get(item, ["No"])
        self.hole.clear()
        self.hole.addItems(holes)
        self.hole.setEnabled(len(holes) > 1)
        self.flush.setEnabled(item == "Socket head screw")
        found = spots()
        self.where.setText(f"Goes at {len(found)} picked spot{'s' if len(found) != 1 else ''}" if found else
                           "Goes beside the design. Pick a sketch (a part at each of its points) or a face first "
                           "to put it there")

    def insert(self):
        """The chosen part put in the design: at the picked spots, or beside it (one undo step). Returns the parts."""
        item, size = self.item.currentText(), self.size.currentText()
        if not size:
            return []
        self.doc.openTransaction(STEP_NAME)
        try:
            if item == OWN:
                made = assembly.insert(self.doc, service.own_parts()[size], link=False)
            else:
                made = self._insert(item, size)
        except ValueError as e:
            self.doc.abortTransaction()
            self.where.setText(str(e))
            return []
        self.doc.commitTransaction()
        self.doc.recompute()
        self.where.setText(f"Inserted {len(made)}: {', '.join(p.Label for p in made)}")
        return made

    def _insert(self, item, size):
        length = float(self.length.property("rawValue")) if item in service.HAS_LENGTH else None
        teeth = self.teeth.value() if item == "Spur gear" else None
        how = {"Threaded": "threaded", "Clearance": "clearance", "Yes": "pin"}.get(self.hole.currentText())
        found = spots()
        if how is None or not found:
            return service.insert(self.doc, item, size, length, teeth, at=[(at, inward) for at, inward, _ in found])
        made = []
        for at, inward, body in found:
            part = service.make(self.doc, item, size, length, teeth)
            holes_for.make(body, part, at, inward, how=how, flush=self.flush.isChecked())
            made.append(part)
        return made

    def getStandardButtons(self):
        return QtWidgets.QDialogButtonBox.Close

    def accept(self):
        return self.reject()

    def reject(self):
        global _panel
        if _panel is self:
            _panel = None
        FreeCADGui.Control.closeDialog()
        return True


def can_save():
    return any(assembly.part_of(o) is not None for o in FreeCADGui.Selection.getSelection())


def save_picked():
    part = next(assembly.part_of(o) for o in FreeCADGui.Selection.getSelection() if assembly.part_of(o) is not None)
    path = service.save(part)
    FreeCADGui.setActiveDocument(part.Document.Name)
    FreeCADGui.getMainWindow().statusBar().showMessage(f"{part.Label} kept in your library (My Parts)", 8000)
    return path
