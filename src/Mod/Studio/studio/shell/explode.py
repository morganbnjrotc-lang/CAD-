# SPDX-License-Identifier: LGPL-2.1-or-later
"""Explode (PLAN 5.6, docs/adr/0024; studio.services.explode): the design's parts spread along their joints, as
Fusion's auto explode spreads them.

Explode (Assemble) spreads the parts at once and opens its panel: How far, a slider from together (0%) to twice as
far (200%); each part's distance; Explode Again works the directions and distances out afresh (after parts or
joints changed). The parts are shown spread only while the panel is open, and are back together for a save made
meanwhile; OK keeps the exploded view in the file (one undo step), Cancel leaves the design as it was.
"""

import os

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets  # FreeCAD's PySide shim

from studio.services import assembly
from studio.services import explode as service

MAX_PERCENT = 200
STEP_NAME = "Exploded view"

_panel = None


def current_panel():
    return _panel


def icon_path():
    return os.path.join(FreeCAD.getHomePath(), "Mod", "Studio", "Resources", "icons", "line", "explode.svg")


def can_explode():
    doc = FreeCAD.ActiveDocument
    if doc is None or FreeCADGui.ActiveDocument is None or FreeCADGui.Control.activeDialog():
        return False
    return assembly.assembly_of(doc) is not None and len(assembly.parts(doc)) >= 2


def start():
    panel = Panel(FreeCAD.ActiveDocument)
    dialog = FreeCADGui.Control.showDialog(panel)
    if dialog is not None:
        dialog.setAutoCloseOnDeletedDocument(True)
        dialog.setDocumentName(panel.doc.Name)
    return panel


class _Saving:
    """The parts back together for a save made with the panel open, spread again after."""

    def __init__(self, panel):
        self.panel = panel

    def slotStartSaveDocument(self, doc, _path):
        if doc.Name == self.panel.doc_name:
            service.together(doc)

    def slotFinishSaveDocument(self, doc, _path):
        if doc.Name == self.panel.doc_name and self.panel.view is not None:
            service.show(self.panel.view)


class Panel:
    def __init__(self, doc):
        global _panel
        _panel = self
        self.doc = doc
        self.doc_name = doc.Name
        doc.openTransaction(STEP_NAME)
        self.view = service.view_of(doc) or service.make(doc)
        self.form = self._build()
        self._saving = _Saving(self)
        FreeCAD.addDocumentObserver(self._saving)
        service.show(self.view)

    # -- the form ----------------------------------------------------------------------------------------------

    def _build(self):
        form = QtWidgets.QWidget()
        form.setObjectName("StudioExplodePanel")
        form.setWindowTitle("Explode")
        from PySide import QtGui

        form.setWindowIcon(QtGui.QIcon(icon_path()))
        layout = QtWidgets.QVBoxLayout(form)
        hint = QtWidgets.QLabel(
            "The parts move apart along their joints, each away from the part holding it; parts with no joint move "
            "out from the middle. They go back together when this closes; OK keeps the exploded view with the "
            "design.", objectName="explodeHint", wordWrap=True)
        layout.addWidget(hint)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(QtWidgets.QLabel("How far"))
        self.slider = QtWidgets.QSlider(QtCore.Qt.Horizontal, objectName="explodeHowFar")
        self.slider.setRange(0, MAX_PERCENT)
        self.slider.setSingleStep(5)
        self.slider.setPageStep(25)
        self.slider.setValue(round(service.spread(self.view) * 100))
        self.slider.valueChanged.connect(self._how_far)
        row.addWidget(self.slider, 1)
        self.percent = QtWidgets.QLabel(objectName="explodePercent")
        self.percent.setMinimumWidth(40)
        row.addWidget(self.percent)
        layout.addLayout(row)
        self.parts_box = QtWidgets.QGroupBox("How far each part moves", objectName="explodeParts")
        self.parts_layout = QtWidgets.QFormLayout(self.parts_box)
        self._loader = FreeCADGui.UiLoader()
        self.fields = {}
        layout.addWidget(self.parts_box)
        again = QtWidgets.QPushButton("Explode Again", objectName="explodeAgain")
        again.setToolTip("Works the directions and distances out afresh, from the parts and joints as they are now")
        again.clicked.connect(self.again)
        layout.addWidget(again)
        self._show_percent()
        self._fill_parts()
        return form

    def _fill_parts(self):
        """A distance field per part, kept (made once: PySide reused a deleted field's wrapper for a new one)."""
        steps = service.steps(self.view)
        for part, _direction, distance in steps:
            field = self.fields.get(part.Name)
            if field is None:
                field = self._loader.createWidget("Gui::QuantitySpinBox", self.parts_box)
                field.setObjectName(f"explodeDistance_{part.Name}")
                field.setProperty("unit", "mm")
                field.setProperty("minimum", 0.0)
                field.valueChanged.connect(lambda quantity, name=part.Name: self._distance(name, quantity))
                self.parts_layout.addRow(part.Label, field)
                self.fields[part.Name] = field
            field.blockSignals(True)
            field.setProperty("rawValue", distance)
            field.blockSignals(False)
        moving = {part.Name for part, _, _ in steps}
        for name, field in self.fields.items():
            field.setEnabled(name in moving)

    def _show_percent(self):
        self.percent.setText(f"{self.slider.value()}%")

    # -- changes -----------------------------------------------------------------------------------------------

    def _how_far(self, percent):
        service.set_spread(self.view, percent / 100)
        service.show(self.view)
        self._show_percent()

    def _distance(self, name, quantity):
        part = self.doc.getObject(name)
        if part is None:
            return
        service.set_distance(self.view, part, quantity.Value)
        service.show(self.view)

    def again(self):
        service.together(self.doc)  # worked out from the parts together
        self.view = service.make(self.doc)
        self._fill_parts()
        service.show(self.view)

    # -- the task dialog ---------------------------------------------------------------------------------------

    def getStandardButtons(self):
        return QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel

    def accept(self):
        service.together(self.doc)
        self.doc.commitTransaction()
        self._close()
        return True

    def reject(self):
        service.together(self.doc)
        self.doc.abortTransaction()  # a new exploded view goes; a changed one is as it was
        self._close()
        return True

    def autoClosedOnDeletedDocument(self):
        service.forget(self.doc_name)
        self._close(dialog=False)

    def _close(self, dialog=True):
        global _panel
        if _panel is self:
            _panel = None
        if self._saving is not None:
            FreeCAD.removeDocumentObserver(self._saving)
            self._saving = None
        if dialog:
            FreeCADGui.Control.closeDialog()
