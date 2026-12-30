# SPDX-License-Identifier: LGPL-2.1-or-later
"""The Fold tool in the app (PLAN 6.4, docs/adr/0044; studio.services.fold makes the feature).

Sketch a line across a sheet's face, finish the sketch and press Fold (Sheet Metal): it folds along the line straight
away. With nothing picked the last sketch nothing is made from yet is used; or click a line, and further lines of the
same sketch. The panel sets the angle, the bend's inside radius and the way it folds, and which piece stays still.
OK keeps it as one step to undo, Cancel takes it away; double-click it in the model tree to change it, or drag the line
in its sketch and the fold moves.
"""

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets  # FreeCAD's PySide shim

from studio.services import fold as service
from studio.services import icons as icon_service
from studio.services import metals

WAIT = ("Click a line sketched across the sheet. None there yet? Press Cancel, sketch a straight line on the sheet's flat "
        "face where it should fold, and press Fold again.")
SKETCH = "Sketcher::SketchObject"
_panel = None


def current_panel():
    """The open Fold panel, or None; one whose dialog was closed some other way is dropped here."""
    global _panel
    if _panel is not None and not _panel.open():
        _panel.forget()
        _panel = None
    return _panel


def _picked():
    """(sketch, its lines picked: none for all of them), or None."""
    picks = FreeCADGui.Selection.getSelectionEx()
    if len(picks) != 1 or not picks[0].Object.isDerivedFrom(SKETCH):
        return None
    body = picks[0].Object.getParentGeoFeatureGroup()
    if body is None or body.TypeId != "PartDesign::Body" or not _sheet_of(body):
        return None
    return picks[0].Object, [s for s in picks[0].SubElementNames if s.startswith("Edge")]


def _sheet_of(body):
    tip = body.Tip
    return tip if tip is not None and tip.isDerivedFrom("PartDesign::Feature") else None


def _active_body():
    gui = FreeCADGui.ActiveDocument
    body = gui.ActiveView.getActiveObject("pdbody") if gui is not None and hasattr(gui.ActiveView, "getActiveObject") \
        else None
    return body if body is not None and _sheet_of(body) else None


def can_start():
    return (current_panel() is None and FreeCADGui.ActiveDocument is not None and not FreeCADGui.Control.activeDialog()
            and (_picked() is not None or _active_body() is not None))


def start():
    """Opens the panel on the line picked, on the one just sketched, or waiting for one."""
    if not can_start():
        return None
    found = _picked()
    body = found[0].getParentGeoFeatureGroup() if found else _active_body()
    if found is None:
        sketch = service.ready_sketch(body)
        found = (sketch, []) if sketch is not None else None
    FreeCADGui.Selection.clearSelection()
    panel = FoldPanel(body=body)
    FreeCADGui.Control.showDialog(panel)
    if found:
        panel.use_lines(*found)
    return panel


class _Picks:
    def __init__(self, panel):
        self.panel = panel

    def addSelection(self, doc, obj, sub, _point):
        if current_panel() is self.panel and doc == self.panel.doc_name:
            QtCore.QTimer.singleShot(0, lambda: self.panel.clicked_in_view(obj, sub))


class FoldPanel:
    def __init__(self, body=None, fold=None):
        """A new fold in `body`, or `fold` edited."""
        global _panel
        _panel = self
        self.fold = fold
        self.new = fold is None
        self.body = body if self.new else fold.getParentGeoFeatureGroup()
        self.doc = self.body.Document
        self.doc_name = self.doc.Name
        self.radius_typed = not self.new and self.fold.OwnRadius
        self.doc.openTransaction("Fold" if self.new else "Edit Fold")
        self.form = self._build()
        self._picks = _Picks(self)
        FreeCADGui.Selection.addObserver(self._picks)
        self._show_line(True)
        self._show()

    # -- the form ----------------------------------------------------------------------------------------------

    def _build(self):
        form = QtWidgets.QWidget()
        form.setObjectName("StudioFoldPanel")
        form.setWindowTitle("Fold")
        form.setWindowIcon(QtGui.QIcon(icon_service.icon_path("fold")))
        rows = QtWidgets.QFormLayout(form)
        self.lines_label = QtWidgets.QLabel(objectName="foldLines", wordWrap=True)
        rows.addRow(self.lines_label)
        now = self.fold
        self.angle = self._field("foldAngle", "deg", now.Angle.Value if now else 90.0, "How far the sheet folds from flat")
        rows.addRow("Angle", self.angle)
        self.radius = self._field("foldRadius", "mm", now.Radius.Value if now else 1.0,
                                  "The inside of the bend; about the metal's thickness is safe for most metals")
        self.radius.valueChanged.connect(self._radius_changed)
        rows.addRow("Bend radius", self.radius)
        metal = metals.of(self.body)
        if metal is not None:
            rows.addRow("", QtWidgets.QLabel(f"{metal.metal}, {metal.name}", objectName="foldMetal"))
        self.way = QtWidgets.QComboBox(objectName="foldWay")
        self.way.addItems(["Up from the sketch", "Down from the sketch"])
        self.way.setToolTip("Up: toward you, as you look at the sketch. Down: away from you")
        self.way.setCurrentIndex(int(now.Down) if now else 0)
        self.way.currentIndexChanged.connect(self._changed)
        rows.addRow("Folds", self.way)
        self.hold_button = QtWidgets.QPushButton("Fold the Other Side", objectName="foldHold")
        self.hold_button.setToolTip("Another piece of the sheet stays still, and the rest folds from it")
        self.hold_button.clicked.connect(self.hold_next)
        rows.addRow(self.hold_button)
        self.problem = QtWidgets.QLabel(objectName="foldProblem", wordWrap=True)
        self.problem.setStyleSheet("color: #C0392B")
        rows.addRow(self.problem)
        return form

    def _field(self, name, unit, value, tip):
        field = FreeCADGui.UiLoader().createWidget("Gui::QuantitySpinBox")
        field.setObjectName(name)
        field.setProperty("unit", unit)
        field.setProperty("minimum", 0.0)
        field.setProperty("rawValue", value)
        field.setToolTip(tip)
        field.valueChanged.connect(self._changed)
        return field

    def _settings(self):
        return dict(angle=float(self.angle.property("rawValue")), radius=float(self.radius.property("rawValue")),
                    down=self.way.currentIndex() == 1)

    def _show(self, problem=""):
        count = 0
        if self.fold is not None:
            sketch, subs = self.fold.Line
            count = len(service.drawn(sketch, subs))
        self.lines_label.setText(WAIT if not count else
                                 f"Folds along {count} {'line' if count == 1 else 'lines'}. To move a fold later, drag "
                                 "its line in the sketch.")
        if not problem and self.fold is not None and not self.fold.isValid():
            problem = self.fold.getStatusString()
        self.problem.setText(problem)
        self.hold_button.setVisible(bool(count))
        self.hold_button.setText("Fold the Other Side" if count == 1 else "Hold Another Piece Still")

    def _show_line(self, shown):
        """The sketch in view while its lines can be clicked."""
        if self.fold is not None and self.fold.Line is not None:
            self.fold.Line[0].Visibility = shown

    # -- lines -------------------------------------------------------------------------------------------------

    def clicked_in_view(self, obj_name, sub):
        """Something clicked in the view or the model tree: a line of a sketch, or a whole sketch."""
        obj = self.doc.getObject(obj_name)
        if obj is None or not obj.isDerivedFrom(SKETCH) or (sub and not sub.startswith("Edge")):
            return
        FreeCADGui.Selection.clearSelection()
        if obj.getParentGeoFeatureGroup() != self.body:
            self._show("That sketch belongs to another part.")
        elif self.fold is not None and obj != self.fold.Line[0]:
            self._show("One fold uses the lines of one sketch. Press OK, then Fold again for that one.")
        else:
            self.use_lines(obj, [sub] if sub else [])

    def use_lines(self, sketch, subs):
        """Folds along `sketch`'s lines `subs` (none: all of them) too."""
        old = [s for s in self.fold.Line[1] if s] if self.fold is not None else []
        if self.fold is not None and not old:
            return  # all of them already
        lines = old + [s for s in subs if s not in old] if subs else []
        feature = self.fold.BaseFeature if self.fold is not None else self.body.Tip
        if self.new and not self.radius_typed:
            self._start_radius(feature, sketch, lines)
        settings = self._settings()
        try:
            if self.fold is None:
                self.fold = service.make(self.body, feature, sketch, lines, k=metals.k_for(self.body), **settings)
                FoldView(self.fold.ViewObject)
                self.fold.OwnRadius = self.radius_typed
            else:
                service.check(self.fold, subs=lines, **settings)
                self.fold.Line = (sketch, lines)
        except ValueError as e:
            self._show(str(e))
            return
        self._recompute()
        self._show_line(True)

    def _start_radius(self, feature, sketch, lines):
        metal = metals.of(self.body)
        try:
            thick = metal.radius if metal is not None else service.thickness(feature.Shape, sketch, lines)
        except ValueError:
            return
        self.radius.blockSignals(True)
        self.radius.setProperty("rawValue", thick)
        self.radius.blockSignals(False)

    def hold_next(self):
        if self.fold is None:
            return
        try:
            service.hold_next(self.fold)
        except ValueError as e:
            self._show(str(e))
            return
        self._recompute()

    # -- changes -----------------------------------------------------------------------------------------------

    def _radius_changed(self, *_):
        self.radius_typed = True

    def _changed(self, *_):
        if self.fold is None:
            self._show()
            return
        settings = self._settings()
        try:
            service.check(self.fold, **settings)
        except ValueError as e:  # said, and the fold waits for numbers that make one
            self._show(str(e))
            return
        self.fold.Angle, self.fold.Radius, self.fold.Down = (settings[k] for k in ("angle", "radius", "down"))
        self.fold.OwnRadius = self.radius_typed
        self._recompute()

    def _recompute(self):
        self.fold.touch()
        self.doc.recompute()
        self._show()

    # -- the task dialog ---------------------------------------------------------------------------------------

    def getStandardButtons(self):
        return QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel

    def accept(self):
        if self.fold is None:
            return self.reject()
        self._show_line(False)
        self.doc.recompute()
        self.doc.commitTransaction()
        self._close()
        return True

    def reject(self):
        if not self.new:
            self._show_line(False)
        self.doc.abortTransaction()
        self.doc.recompute()
        self._close()
        return True

    def open(self):
        """Whether its dialog is still up, on a design still open."""
        return self.doc_name in FreeCAD.listDocuments() and bool(FreeCADGui.Control.activeDialog())

    def forget(self):
        if self._picks is not None:
            FreeCADGui.Selection.removeObserver(self._picks)
            self._picks = None

    def _close(self):
        global _panel
        if _panel is self:
            _panel = None
        self.forget()
        FreeCADGui.Control.closeDialog()
        gui = FreeCADGui.getDocument(self.doc_name)
        if gui is not None and gui.getInEdit() is not None:
            gui.resetEdit()


# -- the model tree --------------------------------------------------------------------------------------------
class FoldView:
    """The view provider proxy of a Fold: its icon, its sketch under it, and its panel."""

    def __init__(self, vobj):
        vobj.Proxy = self
        self.Object = vobj.Object
        vobj.signalChangeIcon()  # the model tree drew the row before the proxy came

    def attach(self, vobj):
        self.Object = vobj.Object

    def getIcon(self):
        return icon_service.icon_path("fold")

    def claimChildren(self):
        line = getattr(self.Object, "Line", None)
        return [line[0]] if line else []

    def setEdit(self, vobj, mode=0):
        if mode != 0:
            return None
        FreeCADGui.Control.showDialog(FoldPanel(fold=vobj.Object))
        return True

    def unsetEdit(self, vobj, mode=0):
        return True

    def doubleClicked(self, vobj):
        FreeCADGui.ActiveDocument.setEdit(vobj.Object.Name, 0)
        return True

    def dumps(self):
        return None

    def loads(self, state):
        return None


class _Watch:
    def slotCreatedDocument(self, doc):
        from studio.shell import opened

        opened.when_read(doc.Name, self.restored)

    def restored(self, doc):
        for obj in doc.Objects:
            if isinstance(getattr(obj, "Proxy", None), service.FoldFeature):
                if getattr(obj, "ViewObject", None) is not None and not isinstance(obj.ViewObject.Proxy, FoldView):
                    FoldView(obj.ViewObject)


_watch = None


def install_once():
    global _watch
    if _watch is None:
        _watch = _Watch()
        FreeCAD.addDocumentObserver(_watch)
    return _watch
