# SPDX-License-Identifier: LGPL-2.1-or-later
"""The metal of a sheet metal part, picked in the app (PLAN 6.5, docs/adr/0044; studio.services.metals).

Sheet Metal › Metal on a part (picked, the active one, or the design's only one): a metal and a thickness from the
list, and the part takes the thickness, its bends the radius and its flat pattern the K factor, at once. The radius and
the K factor can be a shop's own; Remember keeps them for that metal and thickness. Flange and Fold start from it.
OK keeps it as one step to undo, Cancel leaves the part as it was. Pressed again, it changes the metal.
"""

import FreeCAD
import FreeCADGui
from PySide import QtGui, QtWidgets  # FreeCAD's PySide shim

from studio.services import icons as icon_service
from studio.services import metals
from studio.services.settings import Settings

BODY = "PartDesign::Body"
OTHER = "Other thickness…"
_panel = None


def current_panel():
    """The open Metal panel, or None; one whose dialog was closed some other way is dropped here."""
    global _panel
    if _panel is not None and not _panel.open():
        _panel = None
    return _panel


def target():
    """The part to pick a metal for: the one picked, the active one, or the design's only one; else None."""
    if FreeCAD.ActiveDocument is None or FreeCADGui.ActiveDocument is None:
        return None
    for pick in FreeCADGui.Selection.getSelection():
        body = pick if pick.TypeId == BODY else pick.getParentGeoFeatureGroup()
        if body is not None and body.TypeId == BODY:
            return body
    view = FreeCADGui.ActiveDocument.ActiveView
    active = view.getActiveObject("pdbody") if hasattr(view, "getActiveObject") else None
    if active is not None:
        return active
    bodies = [obj for obj in FreeCAD.ActiveDocument.Objects if obj.TypeId == BODY]
    return bodies[0] if len(bodies) == 1 else None


def can_start():
    return current_panel() is None and not FreeCADGui.Control.activeDialog() and target() is not None


def start():
    if not can_start():
        return None
    body = target()
    try:
        thickness = metals.thickness_of(body)
    except ValueError as e:
        QtWidgets.QMessageBox.information(FreeCADGui.getMainWindow(), "Metal", str(e))
        return None
    panel = MetalPanel(body, thickness)
    FreeCADGui.Control.showDialog(panel)
    return panel


def in_inches():
    from studio.shell import units

    current = units.current()
    return current is not None and current.units == "inches"


def said(length):
    """A thickness as exact as metal is sold: 0.0598 in, not 0.06."""
    return f"{length / metals.INCH:.4g} in" if in_inches() else f"{length:.4g} mm"


def label(size):
    """"Mild steel, 16 gauge"."""
    return f"{size.metal}, {size.name}"


def _named(size):
    thick = said(size.thickness)
    return size.name if size.name == thick else f"{size.name} ({thick})"


class MetalPanel:
    def __init__(self, body, thickness, settings=None):
        global _panel
        _panel = self
        self.body, self.doc = body, body.Document
        self.doc_name = self.doc.Name
        self.settings = settings or Settings()
        self.inches = in_inches()
        self.was = thickness
        now = metals.of(body)
        self.doc.openTransaction("Metal")
        self.form = self._build()
        metal = now.metal if now is not None and now.metal in metals.METALS else self.settings.get(metals.LAST)
        self.metal.setCurrentText(metal if metal in metals.METALS else metals.METALS[0])
        self._fill(now.thickness if now is not None else thickness, exactly=now is not None)
        if now is not None:
            self._numbers(now)
        self._wire()
        self._apply()

    # -- the form ----------------------------------------------------------------------------------------------

    def _build(self):
        form = QtWidgets.QWidget()
        form.setObjectName("StudioMetalPanel")
        form.setWindowTitle("Metal")
        form.setWindowIcon(QtGui.QIcon(icon_service.icon_path("metal")))
        rows = QtWidgets.QFormLayout(form)
        self.what = QtWidgets.QLabel(f"What <b>{self.body.Label}</b> is made of. Its bends and its flat pattern go by "
                                     "it.", objectName="metalWhat", wordWrap=True)
        rows.addRow(self.what)
        self.metal = QtWidgets.QComboBox(objectName="metalMetal")
        self.metal.addItems(metals.METALS)
        rows.addRow("Metal", self.metal)
        self.size = QtWidgets.QComboBox(objectName="metalSize")
        self.size.setToolTip("How thick, as it is sold. A gauge is another thickness in each kind of steel")
        rows.addRow("Thickness", self.size)
        self.other = self._length("metalOther", "How thick the metal is")
        self.other_label = QtWidgets.QLabel("How thick")
        rows.addRow(self.other_label, self.other)
        self.radius = self._length("metalRadius", "The inside of its bends. The usual for this metal, so it doesn't "
                                                  "crack; your shop may give its own")
        rows.addRow("Bend radius", self.radius)
        self.k = QtWidgets.QDoubleSpinBox(objectName="metalK")
        self.k.setRange(0.0, 1.0)
        self.k.setSingleStep(0.01)
        self.k.setDecimals(3)
        self.k.setToolTip("How much a bend uses up: how far through the metal the line that doesn't stretch is. Your "
                          "shop may give its own")
        rows.addRow("K factor", self.k)
        self.remember_button = QtWidgets.QPushButton("Remember These Numbers", objectName="metalRemember")
        self.remember_button.setToolTip("Uses this radius and K factor for this metal and thickness from now on")
        self.remember_button.clicked.connect(self.remember)
        rows.addRow(self.remember_button)
        self.usual_button = QtWidgets.QPushButton("Back to the Usual Numbers", objectName="metalUsual")
        self.usual_button.setToolTip("Forgets your own numbers for this metal and thickness")
        self.usual_button.clicked.connect(self.forget_own)
        rows.addRow(self.usual_button)
        self.note = QtWidgets.QLabel(objectName="metalNote", wordWrap=True)
        rows.addRow(self.note)
        self.problem = QtWidgets.QLabel(objectName="metalProblem", wordWrap=True)
        self.problem.setStyleSheet("color: #C0392B")
        rows.addRow(self.problem)
        return form

    @staticmethod
    def _length(name, tip):
        field = FreeCADGui.UiLoader().createWidget("Gui::QuantitySpinBox")
        field.setObjectName(name)
        field.setProperty("unit", "mm")
        field.setProperty("minimum", 0.0)
        if in_inches():
            field.setProperty("decimals", 4)  # 16 gauge is 0.0598 in, not 0.06
        field.setToolTip(tip)
        return field

    def _wire(self):
        self.metal.currentIndexChanged.connect(self._metal_changed)
        self.size.currentIndexChanged.connect(self._size_changed)
        self.other.valueChanged.connect(self._other_changed)
        self.radius.valueChanged.connect(self._apply)
        self.k.valueChanged.connect(self._apply)

    @staticmethod
    def _put(widget, value):
        widget.blockSignals(True)
        if isinstance(widget, QtWidgets.QDoubleSpinBox):
            widget.setValue(value)
        else:
            widget.setProperty("rawValue", value)
        widget.blockSignals(False)

    # -- the list ----------------------------------------------------------------------------------------------

    def _fill(self, thickness, exactly=False):
        """The thicknesses this metal comes in, at the one nearest; at Other for one that isn't in the list, where it
        has to be `exactly` that."""
        self.sizes = metals.sizes(self.metal.currentText(), self.inches, self.settings)
        self.size.blockSignals(True)
        self.size.clear()
        self.size.addItems([_named(s) for s in self.sizes] + [OTHER])
        near = min(range(len(self.sizes)), key=lambda n: abs(self.sizes[n].thickness - thickness))
        if exactly and abs(self.sizes[near].thickness - thickness) > metals.SAME:
            near = len(self.sizes)
            self._put(self.other, thickness)
        self.size.setCurrentIndex(near)
        self.size.blockSignals(False)
        self._numbers(self._listed())

    def _listed(self):
        """The list's size as chosen; for another thickness, the metal's usual numbers at it."""
        n = self.size.currentIndex()
        if n < len(self.sizes):
            return self.sizes[n]
        thick = float(self.other.property("rawValue"))
        near = min(self.sizes, key=lambda s: (s.own, abs(s.thickness - thick)))
        return metals.Size(near.metal, said(thick), thick, near.radius / near.thickness * thick, near.k)

    def _numbers(self, size):
        self._put(self.radius, size.radius)
        self._put(self.k, size.k)

    def chosen(self):
        """The Size the panel says."""
        listed = self._listed()
        return metals.Size(listed.metal, listed.name, listed.thickness, float(self.radius.property("rawValue")),
                           self.k.value(), listed.own)

    def _metal_changed(self, *_):
        self._fill(self._listed_thickness)
        self._apply()

    def _size_changed(self, *_):
        if self.size.currentIndex() == len(self.sizes) and float(self.other.property("rawValue")) <= 0:
            self._put(self.other, self._listed_thickness)
        self._numbers(self._listed())
        self._apply()

    def _other_changed(self, *_):
        if float(self.other.property("rawValue")) > 0:
            self._numbers(self._listed())
        self._apply()

    def remember(self):
        size = self.chosen()
        metals.remember(size, self.settings)
        self._fill(size.thickness)
        self._apply()

    def forget_own(self):
        size = self.chosen()
        metals.forget(size, self.settings)
        self._fill(size.thickness)
        self._apply()

    # -- the part ----------------------------------------------------------------------------------------------

    def _apply(self, *_):
        """The part made of what the panel says, and what that did in words."""
        size = self.chosen()
        self._listed_thickness = size.thickness or self.was
        other = self.size.currentIndex() == len(self.sizes)
        self.other.setVisible(other)
        self.other_label.setVisible(other)
        listed = self._listed()
        changed = abs(listed.radius - size.radius) > metals.SAME or abs(listed.k - size.k) > 1e-6
        self.remember_button.setVisible(size.thickness > 0 and size.radius > 0 and (changed or other))
        self.usual_button.setVisible(listed.own and not changed)
        if size.thickness <= 0 or size.radius <= 0:
            self.problem.setText("The thickness and the bend radius have to be more than 0.")
            return
        try:
            picked = metals.pick(self.body, size)
        except ValueError as e:
            self.problem.setText(str(e))
            return
        self.doc.recompute()
        self.note.setText(self._outcome(size, picked))
        wrong = next((o for o in self.body.Group if not o.isValid()), None)
        self.problem.setText(f"{wrong.Label}: {wrong.getStatusString()}" if wrong is not None else "")

    def _outcome(self, size, picked):
        said_now, was = said(size.thickness), said(self.was)
        if not picked.thickness_set:
            lines = [f"The part stays {was} thick: its thickness comes from somewhere this can't change."]
        elif abs(self.was - size.thickness) > metals.SAME:
            lines = [f"The part is now {said_now} thick; it was {was}."]
        else:
            lines = [f"The part is {said_now} thick."]
        if picked.bends:
            lines.append("Its bend takes this radius." if picked.bends == 1 else
                         f"Its {picked.bends} bends take this radius.")
        if picked.kept:
            lines.append("1 bend keeps the radius typed for it." if picked.kept == 1 else f"{picked.kept} bends keep the radius typed for them.")
        return " ".join(lines)

    # -- the task dialog ---------------------------------------------------------------------------------------

    def getStandardButtons(self):
        return QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel

    def accept(self):
        self.settings.set(metals.LAST, self.metal.currentText())
        self.doc.commitTransaction()
        self._close()
        return True

    def reject(self):
        self.doc.abortTransaction()
        self.doc.recompute()
        self._close()
        return True

    def open(self):
        """Whether its dialog is still up, on a design still open."""
        return self.doc_name in FreeCAD.listDocuments() and bool(FreeCADGui.Control.activeDialog())

    def _close(self):
        global _panel
        if _panel is self:
            _panel = None
        FreeCADGui.Control.closeDialog()
