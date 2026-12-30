# SPDX-License-Identifier: LGPL-2.1-or-later
"""The Flange tool in the app (PLAN 6, docs/adr/0044; studio.services.flange makes the feature).

Pick an edge along a thin plate's rim and press Flange (Sheet Metal), or press it first and pick the edge: the wall
folds up straight away, and each further edge clicked gets one too. The panel sets the length, the angle, the bend's
inside radius, how far the wall stays from the edge's ends and the notch cut beside the bend there; every change shows
as it is typed. It starts at 1 in (25 mm) with the radius of the part's
metal (Sheet Metal › Metal), or one as big as the metal is thick, which most metal takes.
OK keeps it as one step to undo, Cancel takes it away; double-click it in the model tree to change it.
"""

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtGui, QtWidgets  # FreeCAD's PySide shim

from studio.services import flange as service
from studio.services import icons as icon_service
from studio.services import metals

SAME = 1e-5  # mm: an edge of the folded part that is one of the sheet's
WAIT = "Click an edge along the sheet's rim: the top's edge folds up, the bottom's folds down."
POSITIONS = ("Inside", "Outside")
_panel = None


def current_panel():
    """The open Flange panel, or None; one whose dialog was closed some other way is dropped here."""
    global _panel
    if _panel is not None and not _panel.open():
        _panel.forget()
        _panel = None
    return _panel


def _picked():
    """(feature, its edges picked), or None."""
    found = None
    for pick in FreeCADGui.Selection.getSelectionEx():
        edges = [s for s in pick.SubElementNames if s.startswith("Edge")]
        body = pick.Object.getParentGeoFeatureGroup()
        if not edges or body is None or body.TypeId != "PartDesign::Body" or found is not None:
            return None
        found = pick.Object, edges
    return found


def _active_body():
    gui = FreeCADGui.ActiveDocument
    return gui.ActiveView.getActiveObject("pdbody") if gui is not None and hasattr(gui.ActiveView, "getActiveObject") \
        else None


def can_start():
    return (current_panel() is None and FreeCADGui.ActiveDocument is not None and not FreeCADGui.Control.activeDialog()
            and (_picked() is not None or _active_body() is not None))


def start():
    """Opens the panel on the edges picked, or waiting for one."""
    if not can_start():
        return None
    found = _picked()
    FreeCADGui.Selection.clearSelection()
    panel = FlangePanel(body=found[0].getParentGeoFeatureGroup() if found else _active_body())
    FreeCADGui.Control.showDialog(panel)
    if found:
        panel.use_edges(*found)
    return panel


def first_length():
    from studio.shell import units

    current = units.current()
    return 25.4 if current is not None and current.units == "inches" else 25.0


class _Picks:
    def __init__(self, panel):
        self.panel = panel

    def addSelection(self, doc, obj, sub, _point):
        if current_panel() is self.panel and doc == self.panel.doc_name and sub.startswith("Edge"):
            QtCore.QTimer.singleShot(0, lambda: self.panel.clicked_in_view(obj, sub))


class FlangePanel:
    def __init__(self, body=None, flange=None):
        """A new flange in `body`, or `flange` edited."""
        global _panel
        _panel = self
        self.flange = flange
        self.new = flange is None
        self.body = body if self.new else flange.getParentGeoFeatureGroup()
        self.doc = self.body.Document
        self.doc_name = self.doc.Name
        self.radius_typed = not self.new and self.flange.OwnRadius
        self.doc.openTransaction("Flange" if self.new else "Edit Flange")
        self.form = self._build()
        self._picks = _Picks(self)
        FreeCADGui.Selection.addObserver(self._picks)
        self._show()

    # -- the form ----------------------------------------------------------------------------------------------

    def _build(self):
        form = QtWidgets.QWidget()
        form.setObjectName("StudioFlangePanel")
        form.setWindowTitle("Flange")
        form.setWindowIcon(QtGui.QIcon(icon_service.icon_path("flange")))
        rows = QtWidgets.QFormLayout(form)
        self.edges_label = QtWidgets.QLabel(objectName="flangeEdges", wordWrap=True)
        rows.addRow(self.edges_label)
        now = self.flange
        self.length = self._field("flangeLength", "mm", now.Length.Value if now else first_length(),
                                  "From the outside of the sheet to the wall's end, as a rule reads it")
        rows.addRow("Length", self.length)
        self.angle = self._field("flangeAngle", "deg", now.Angle.Value if now else 90.0,
                                 "How far the wall folds from flat")
        rows.addRow("Angle", self.angle)
        self.radius = self._field("flangeRadius", "mm", now.Radius.Value if now else 1.0,
                                  "The inside of the bend; about the metal's thickness is safe for most metals")
        self.radius.valueChanged.connect(self._radius_changed)
        rows.addRow("Bend radius", self.radius)
        metal = metals.of(self.body)
        if metal is not None:
            rows.addRow("", QtWidgets.QLabel(f"{metal.metal}, {metal.name}", objectName="flangeMetal"))
        self.position = QtWidgets.QComboBox(objectName="flangePosition")
        self.position.addItems(["Same outside size", "Grows by the bend"])  # as POSITIONS
        self.position.setToolTip("Same outside size: the bend is taken out of the sheet, so the part stays as big as "
                                 "you drew it. Grows by the bend: the sheet stays whole and the bend is added past its edge")
        self.position.setCurrentIndex(POSITIONS.index(now.Position) if now else 0)
        self.position.currentIndexChanged.connect(self._changed)
        rows.addRow("Part's size", self.position)
        self.close_corners = QtWidgets.QCheckBox("Close the corners", objectName="flangeClose")
        self.close_corners.setToolTip("Walls that meet at a corner reach each other there, cut at a slant")
        self.close_corners.setChecked(now.Closed if now else True)
        self.close_corners.toggled.connect(self._changed)
        rows.addRow(self.close_corners)
        self.gap = self._field("flangeGap", "mm", now.Gap.Value if now else first_length() / 50,
                               "How far apart the walls are at a closed corner: room to bend and weld")
        self.gap_label = QtWidgets.QLabel("Corner gap")
        rows.addRow(self.gap_label, self.gap)
        self.start = self._field("flangeStart", "mm", now.Start.Value if now else 0.0,
                                 "How far the wall stays from the edge's one end")
        rows.addRow("From one end", self.start)
        self.end = self._field("flangeEnd", "mm", now.End.Value if now else 0.0,
                               "How far the wall stays from the edge's other end")
        rows.addRow("From the other", self.end)
        self.relief = QtWidgets.QComboBox(objectName="flangeRelief")
        self.relief.addItems(["Square notch", "Round notch", "No notch"])
        self.relief.setToolTip("Where the wall stops short of the edge's end the sheet is cut free beside the bend, "
                               "or the metal tears there")
        if now:
            self.relief.setCurrentIndex(service.RELIEFS.index(now.Relief))
        self.relief.currentIndexChanged.connect(self._changed)
        self.relief_label = QtWidgets.QLabel("Beside the bend")
        rows.addRow(self.relief_label, self.relief)
        self.clear_button = QtWidgets.QPushButton("Pick Edges Again", objectName="flangeClear")
        self.clear_button.setToolTip("Takes the walls away, to click other edges")
        self.clear_button.clicked.connect(self.clear)
        rows.addRow(self.clear_button)
        self.problem = QtWidgets.QLabel(objectName="flangeProblem", wordWrap=True)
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
        def value(field):
            return float(field.property("rawValue"))

        gap = value(self.gap) if self.close_corners.isChecked() else None
        return dict(position=POSITIONS[self.position.currentIndex()], gap=gap, length=value(self.length), angle=value(self.angle), radius=value(self.radius),
                    start=value(self.start), end=value(self.end), relief=service.RELIEFS[self.relief.currentIndex()])

    def _show(self, problem=""):
        count = len(self.flange.Edges[1]) if self.flange is not None else 0
        self.edges_label.setText(WAIT if not count else
                                 f"{count} {'edge' if count == 1 else 'edges'}. Click another to fold a wall there too.")
        if not problem and self.flange is not None and not self.flange.isValid():
            problem = self.flange.getStatusString()
        self.problem.setText(problem)
        short = float(self.start.property("rawValue")) > 0 or float(self.end.property("rawValue")) > 0
        self.relief.setEnabled(short)
        self.relief_label.setEnabled(short)
        self.clear_button.setVisible(bool(count))
        self.close_corners.setVisible(count > 1)
        for widget in (self.gap_label, self.gap):
            widget.setVisible(count > 1 and self.close_corners.isChecked())

    # -- edges -------------------------------------------------------------------------------------------------

    def clicked_in_view(self, obj_name, sub):
        """An edge clicked in the view: the sheet's, or the folded part's where that is still the sheet's."""
        obj = self.doc.getObject(obj_name)
        if obj is None:
            return
        FreeCADGui.Selection.clearSelection()
        if obj != self.flange:
            if obj.getParentGeoFeatureGroup() != self.body or (self.flange is not None and obj != self.flange.Edges[0]):
                self._show("That edge isn't on this sheet.")
                return
            self.use_edges(obj, [sub])
            return
        feature = self.flange.Edges[0]
        name = _same_edge(feature.Shape, self.flange.Shape.getElement(sub))
        if name is None:
            self._show("That edge is on the new wall. Press OK first, then Flange again to fold from it.")
            return
        self.use_edges(feature, [name])

    def use_edges(self, feature, subs):
        """Walls folded from `feature`'s `subs` too."""
        old = list(self.flange.Edges[1]) if self.flange is not None else []
        edges = old + [s for s in subs if s not in old]
        if self.new and not self.radius_typed:
            metal = metals.of(self.body)
            thick = metal.radius if metal is not None else _thickness(feature.Shape, edges[0])
            if thick is not None:
                self.radius.blockSignals(True)
                self.radius.setProperty("rawValue", thick)
                self.radius.blockSignals(False)
        settings = self._settings()
        try:
            if self.flange is None:
                self.flange = service.make(self.body, feature, edges, **settings)
                FlangeView(self.flange.ViewObject)
                self.flange.OwnRadius = self.radius_typed
            else:
                service.tool(feature.Shape, edges, **settings)
                self.flange.Edges = (feature, edges)
        except ValueError as e:
            self._show(str(e))
            return
        self._recompute()

    def clear(self):
        """No edges: the feature goes until another is clicked."""
        if self.flange is None:
            return
        body, name = self.body, self.flange.Name
        body.removeObject(self.flange)
        self.doc.removeObject(name)
        self.flange, self.new = None, True
        self.doc.recompute()
        self._show()

    # -- changes -----------------------------------------------------------------------------------------------

    def _radius_changed(self, *_):
        self.radius_typed = True

    def _changed(self, *_):
        if self.flange is None:
            self._show()
            return
        settings = self._settings()
        feature, edges = self.flange.Edges
        try:
            service.tool(feature.Shape, list(edges), **settings)
        except ValueError as e:  # said, and the wall waits for numbers that make one
            self._show(str(e))
            return
        self.flange.Length, self.flange.Angle, self.flange.Radius = (settings[k] for k in ("length", "angle", "radius"))
        self.flange.OwnRadius = self.radius_typed
        self.flange.Start, self.flange.End, self.flange.Relief = (settings[k] for k in ("start", "end", "relief"))
        self.flange.Position, self.flange.Closed = settings["position"], settings["gap"] is not None
        if settings["gap"] is not None:
            self.flange.Gap = settings["gap"]
        self._recompute()

    def _recompute(self):
        self.flange.touch()
        self.doc.recompute()
        self._show()

    # -- the task dialog ---------------------------------------------------------------------------------------

    def getStandardButtons(self):
        return QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel

    def accept(self):
        if self.flange is None:
            return self.reject()
        self.doc.recompute()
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


def _same_edge(shape, edge):
    """The edge of `shape` that `edge` is, or is what a wall beside it left of; None on a new wall."""
    ends = [v.Point for v in edge.Vertexes]
    for n, other in enumerate(shape.Edges, 1):
        there = [v.Point for v in other.Vertexes]
        if len(there) == len(ends) == 2 and other.Curve.TypeId == edge.Curve.TypeId == service.LINE \
                and all(other.distToShape(Part.Vertex(p))[0] < SAME for p in ends):
            return f"Edge{n}"
    return None


def _thickness(shape, sub):
    try:
        return service.thickness(shape, sub)
    except ValueError:
        return None


# -- the model tree --------------------------------------------------------------------------------------------
class FlangeView:
    """The view provider proxy of a Flange: its icon and its panel."""

    def __init__(self, vobj):
        vobj.Proxy = self
        self.Object = vobj.Object
        vobj.signalChangeIcon()  # the model tree drew the row before the proxy came

    def attach(self, vobj):
        self.Object = vobj.Object

    def getIcon(self):
        return icon_service.icon_path("flange")

    def setEdit(self, vobj, mode=0):
        if mode != 0:
            return None
        FreeCADGui.Control.showDialog(FlangePanel(flange=vobj.Object))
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
            if isinstance(getattr(obj, "Proxy", None), service.FlangeFeature):
                if getattr(obj, "ViewObject", None) is not None and not isinstance(obj.ViewObject.Proxy, FlangeView):
                    FlangeView(obj.ViewObject)


_watch = None


def install_once():
    global _watch
    if _watch is None:
        _watch = _Watch()
        FreeCAD.addDocumentObserver(_watch)
    return _watch
