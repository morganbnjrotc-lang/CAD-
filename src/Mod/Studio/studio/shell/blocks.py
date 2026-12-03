# SPDX-License-Identifier: LGPL-2.1-or-later
"""Building block points in the app (PLAN 5.8, docs/adr/0026; studio.services.blocks).

Building Block Point (Assemble) opens a panel for the picked part: its points, found (holes, pins, threads, slots)
and placed, each marked in the view while the panel is open (a dot where it is, a short line the way it opens:
holes and slots blue, pins and screws orange, placed ones purple). Picking a face, edge or corner of the part, or
one of its sketches' points, places a point there: its kind chosen, its size taken from what was picked (a round
edge's diameter) and changeable. OK keeps the points placed (one undo step); a placed point can be taken away.
"""

import os

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets  # FreeCAD's PySide shim

from studio.services import assembly
from studio.services import blocks as service

STEP_NAME = "Building Block Points"
COLORS = {"hole": (0.15, 0.45, 0.9), "threaded hole": (0.15, 0.45, 0.9), "slot": (0.15, 0.45, 0.9),
          "groove": (0.15, 0.45, 0.9), "pin": (0.95, 0.55, 0.1), "screw": (0.95, 0.55, 0.1),
          "tongue": (0.95, 0.55, 0.1)}
PLACED = (0.6, 0.3, 0.85)
OTHER = (0.3, 0.6, 0.3)

_panel = None


def current_panel():
    return _panel


def icon_path():
    return os.path.join(FreeCAD.getHomePath(), "Mod", "Studio", "Resources", "icons", "line", "block-point.svg")


def picked_part():
    for obj in FreeCADGui.Selection.getSelection():
        part = assembly.part_of(obj)
        if part is not None:
            return part
    return None


def can_open():
    return FreeCAD.ActiveDocument is not None and not FreeCADGui.Control.activeDialog() and picked_part() is not None


def start():
    part = picked_part()
    panel = Panel(part)
    dialog = FreeCADGui.Control.showDialog(panel)
    if dialog is not None:
        dialog.setAutoCloseOnDeletedDocument(True)
        dialog.setDocumentName(part.Document.Name)
    return panel


def describe(point):
    """A point in words: "Hole, 6 mm, found"."""
    size = FreeCAD.Units.Quantity(point.size, FreeCAD.Units.Length).UserString
    extra = f" {point.thread}" if point.thread else ""
    how = "placed" if point.placed >= 0 else "found"
    return f"{point.kind.capitalize()}{extra}, {size}, {how}"


class _Picks:
    def __init__(self, panel):
        self.panel = panel

    def addSelection(self, doc, obj, sub, _point):
        QtCore.QTimer.singleShot(0, lambda: self.panel.picked(doc, obj, sub))


class Panel:
    def __init__(self, part):
        global _panel
        _panel = self
        self.part = part
        self.doc = part.Document
        self.doc.openTransaction(STEP_NAME)
        self.pick = None  # (feature, element)
        self._markers = None
        self.form = self._build()
        self._picks = _Picks(self)
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addObserver(self._picks)
        self.refresh()

    # -- the form ----------------------------------------------------------------------------------------------

    def _build(self):
        from PySide import QtGui

        form = QtWidgets.QWidget()
        form.setObjectName("StudioBlockPointPanel")
        form.setWindowTitle("Building Block Points")
        form.setWindowIcon(QtGui.QIcon(icon_path()))
        layout = QtWidgets.QVBoxLayout(form)
        self.title = QtWidgets.QLabel(objectName="blocksPart", wordWrap=True)
        layout.addWidget(self.title)
        self.list = QtWidgets.QListWidget(objectName="blocksList")
        self.list.setMinimumHeight(120)
        layout.addWidget(self.list)
        self.remove_button = QtWidgets.QPushButton("Take Away", objectName="blocksRemove")
        self.remove_button.setToolTip("Takes the placed point picked in the list away (found points stay: they "
                                      "come from the part's shape)")
        self.remove_button.clicked.connect(self.remove_picked)
        layout.addWidget(self.remove_button)
        box = QtWidgets.QGroupBox("Place a point", objectName="blocksPlace")
        rows = QtWidgets.QFormLayout(box)
        self.where = QtWidgets.QLabel("Pick a face, edge or corner of the part, or a sketch's point",
                                      objectName="blocksWhere", wordWrap=True)
        rows.addRow(self.where)
        self.kind = QtWidgets.QComboBox(objectName="blocksKind")
        self.kind.addItems([k.capitalize() for k in service.KINDS])
        rows.addRow("Kind", self.kind)
        self.size = FreeCADGui.UiLoader().createWidget("Gui::QuantitySpinBox", box)
        self.size.setObjectName("blocksSize")
        self.size.setProperty("unit", "mm")
        self.size.setProperty("minimum", 0.0)
        rows.addRow("Size", self.size)
        self.place_button = QtWidgets.QPushButton("Place", objectName="blocksPlaceButton")
        self.place_button.clicked.connect(self.place)
        rows.addRow(self.place_button)
        layout.addWidget(box)
        return form

    def refresh(self):
        self.title.setText(f"{self.part.Label}: how it connects")
        self.list.clear()
        self.shown = service.points(self.part)
        for point in self.shown:
            self.list.addItem(describe(point))
        self.place_button.setEnabled(self.pick is not None)
        self._mark()

    # -- picks and changes -------------------------------------------------------------------------------------

    def picked(self, doc, obj, sub):
        if doc != self.doc.Name or not sub:
            return
        root = self.doc.getObject(obj)
        if root is None:
            return
        resolved = root.getSubObject(sub, retType=1)  # the object the element is on
        feature = resolved if resolved is not None else root
        element = sub.split(".")[-1]
        if assembly.part_of(feature) != self.part or not element:
            self.where.setText(f"That isn't on {self.part.Label}: pick one of its faces, edges or corners")
            return
        self.pick = (feature, element)
        self.where.setText(f"{element} of {feature.Label}")
        try:
            size = service.preview(self.part, "pin", feature, element).size
        except ValueError:
            size = 0.0
        self.size.setProperty("rawValue", size)
        self.place_button.setEnabled(True)

    def place(self):
        if self.pick is None:
            return
        feature, element = self.pick
        kind = service.KINDS[self.kind.currentIndex()]
        size = float(self.size.property("rawValue"))
        service.place(self.part, kind, feature, element, size if size > 0 else None)
        self.pick = None
        self.where.setText("Placed. Pick another spot to place one more")
        self.refresh()

    def remove_picked(self):
        row = self.list.currentRow()
        if row < 0 or row >= len(self.shown) or self.shown[row].placed < 0:
            return
        service.remove(self.part, self.shown[row].placed)
        self.refresh()

    # -- markers in the view -----------------------------------------------------------------------------------

    def _mark(self):
        from pivy import coin

        self._unmark()
        view = FreeCADGui.getDocument(self.doc.Name).ActiveView
        root = coin.SoSeparator()
        root.setName("StudioBlockPoints")
        style = coin.SoDrawStyle()
        style.lineWidth = 3
        root.addChild(style)
        for point in self.shown:
            color = PLACED if point.placed >= 0 else COLORS.get(point.kind, OTHER)
            reach = max(point.size, 2.0)
            mark = coin.SoSeparator()
            material = coin.SoMaterial()
            material.diffuseColor = color
            material.emissiveColor = color
            mark.addChild(material)
            line = coin.SoCoordinate3()
            tip = point.origin + point.direction * reach
            line.point.setValues(0, 2, [tuple(point.origin), tuple(tip)])
            mark.addChild(line)
            mark.addChild(coin.SoLineSet())
            at = coin.SoTranslation()
            at.translation = tuple(point.origin)
            mark.addChild(at)
            ball = coin.SoSphere()
            ball.radius = max(point.size * 0.12, 0.4)
            mark.addChild(ball)
            root.addChild(mark)
        view.getSceneGraph().addChild(root)
        self._markers = (view, root)

    def _unmark(self):
        if self._markers is not None:
            view, root = self._markers
            try:
                view.getSceneGraph().removeChild(root)
            except Exception:  # noqa: BLE001 (the view closed)
                pass
            self._markers = None

    def markers(self):
        """How many points are marked in the view (tests)."""
        return 0 if self._markers is None else self._markers[1].getNumChildren() - 1

    # -- the task dialog ---------------------------------------------------------------------------------------

    def getStandardButtons(self):
        return QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel

    def accept(self):
        self.doc.commitTransaction()
        self._close()
        return True

    def reject(self):
        self.doc.abortTransaction()
        self._close()
        return True

    def autoClosedOnDeletedDocument(self):
        self._close(dialog=False)

    def _close(self, dialog=True):
        global _panel
        if _panel is self:
            _panel = None
        self._unmark()
        if self._picks is not None:
            FreeCADGui.Selection.removeObserver(self._picks)
            self._picks = None
        if dialog:
            FreeCADGui.Control.closeDialog()
