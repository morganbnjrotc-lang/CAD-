# SPDX-License-Identifier: LGPL-2.1-or-later
"""The 3D Spline tool in the app, like Fusion's 3D sketch spline (PLAN 4.5, docs/adr/0017; studio.services.spline3d
makes the feature, studio.interaction.spline_points decides what clicks and drags do).

Create > 3D Spline opens its panel in the active body (the only one, or a new one). Clicks in the view place
points: on the model under the cursor, or in space on the plane through the last point facing you; a click on
the curve puts a point there, between its neighbours. Each point shows as a dot: drag it to move the point
(onto the model, or across the view at its depth: orbit, then drag, to move it in depth). The picked point's
X, Y and Z are in the panel, in the document's units and the body's coordinates; Remove (or Delete) takes it
out; points can go at the start instead of the end, and the spline can be a closed loop. Finish keeps it as one
undo step; Cancel takes it back. Double-click it in the model tree to change it.

While the panel is open the view's picking is off (StudioGui.view_picking), as in FreeCAD's sketcher, so its
left clicks are the spline's; middle-button navigation works as ever. The dots are Coin markers drawn over the
model, which picks pass through.
"""

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets  # FreeCAD's PySide shim

from studio.interaction import spline_points
from studio.services import icons as icon_service
from studio.services import spline3d as spline_service

V = FreeCAD.Vector
DOT, PICKED = 11, 15  # pixels: FreeCAD's filled circle markers
DOT_COLOR = "#7F8996"  # the line icons' gray, which shows on light and dark backgrounds
_KEY_PRESS, _SHORTCUT_OVERRIDE = 6, 51  # QEvent types the key filter hears
_DELETE_KEYS = (int(QtCore.Qt.Key_Delete), int(QtCore.Qt.Key_Backspace))

_panel = None


def current_panel():
    """The open 3D Spline panel, or None. A panel whose dialog was closed some other way (closing its document,
    another dialog) is dropped here."""
    global _panel
    if _panel is not None and not _panel.open():
        _panel.forget()
        _panel = None
    return _panel


def can_start():
    gui = FreeCADGui.ActiveDocument
    return (current_panel() is None and gui is not None and not FreeCADGui.Control.activeDialog()
            and hasattr(gui.ActiveView, "getObjectsInfo"))


def _body(doc):
    """The active body, the document's only one, or a new one (made active)."""
    view = FreeCADGui.ActiveDocument.ActiveView
    body = view.getActiveObject("pdbody")
    if body is not None:
        return body
    bodies = [o for o in doc.Objects if o.TypeId == "PartDesign::Body"]
    if len(bodies) == 1:
        return bodies[0]
    body = doc.addObject("PartDesign::Body", "Body")
    view.setActiveObject("pdbody", body)
    return body


def start():
    """Opens the 3D Spline panel for a new spline."""
    if not can_start():
        return None
    FreeCADGui.Selection.clearSelection()  # Delete is the panel's while it is open, not the selection's
    panel = SplinePanel(doc=FreeCAD.ActiveDocument)
    FreeCADGui.Control.showDialog(panel)
    return panel


def _icon():
    return QtGui.QIcon(icon_service.icon_path("spline-3d"))


def _color(hex_color):
    color = QtGui.QColor(hex_color)
    return color.redF(), color.greenF(), color.blueF()


def _accent():
    """The selection color (Studio's accent, PLAN 2.x appearance)."""
    rgba = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View").GetUnsigned("SelectionColor", 0x1CAD1CFF)
    return ((rgba >> 24) & 0xFF) / 255, ((rgba >> 16) & 0xFF) / 255, ((rgba >> 8) & 0xFF) / 255


class _View(spline_points.View):
    """The interaction's view over FreeCAD's 3D view (Coin's pixels: from the bottom left)."""

    def __init__(self, view, panel):
        self.view = view
        self.panel = panel

    def screen(self, point):
        x, y = self.view.getPointOnViewport(V(point))
        return float(x), float(y)

    def ray(self, x, y):
        near, far = self.view.projectPointToLine(int(round(x)), int(round(y)))
        return V(near), (V(far) - V(near)).normalize()

    def facing(self):
        return V(self.view.getViewDirection())

    def _hits(self, x, y):
        return self.view.getObjectsInfo((int(round(x)), int(round(y)))) or []

    def model_at(self, x, y):
        own = self.panel.spline_name()
        for hit in self._hits(x, y):
            if hit.get("Object") != own:
                return V(hit["x"], hit["y"], hit["z"])
        return None

    def curve_at(self, x, y):
        own = self.panel.spline_name()
        for hit in self._hits(x, y):
            if own is not None and hit.get("Object") == own:
                return self.panel.on_curve(V(hit["x"], hit["y"], hit["z"]))
        return None


class _Dots:
    """The points' dots, over the model and passed through by picks; the picked one bigger, in the accent."""

    def __init__(self, view):
        from pivy import coin

        self.view = view
        self.root = coin.SoAnnotation()
        pick = coin.SoPickStyle()
        pick.style = coin.SoPickStyle.UNPICKABLE
        self.root.addChild(pick)
        self.coords, self.picked_coords = coin.SoCoordinate3(), coin.SoCoordinate3()
        for coords, color, size in ((self.coords, _color(DOT_COLOR), DOT), (self.picked_coords, _accent(), PICKED)):
            group = coin.SoSeparator()
            base = coin.SoBaseColor()
            base.rgb.setValue(*color)
            markers = coin.SoMarkerSet()
            markers.markerIndex = FreeCADGui.getMarkerIndex("CIRCLE_FILLED", size)
            group.addChild(base)
            group.addChild(coords)
            group.addChild(markers)
            self.root.addChild(group)
        self.view.getSceneGraph().addChild(self.root)

    def show(self, points, picked):
        others = [p for n, p in enumerate(points) if n != picked]
        self.coords.point.setNum(len(others))
        if others:
            self.coords.point.setValues(0, len(others), [(p.x, p.y, p.z) for p in others])
        chosen = [points[picked]] if picked is not None and picked < len(points) else []
        self.picked_coords.point.setNum(len(chosen))
        if chosen:
            self.picked_coords.point.setValues(0, 1, [(p.x, p.y, p.z) for p in chosen])

    def remove(self):
        try:
            self.view.getSceneGraph().removeChild(self.root)
        except Exception:
            pass  # the view has gone with its document


class SplinePanel:
    def __init__(self, doc=None, spline=None):
        """A new spline in `doc`'s active body, or `spline` edited."""
        global _panel
        _panel = self
        self.spline = spline
        self.new = spline is None
        self.doc = doc if self.new else spline.Document
        self.doc_name = self.doc.Name
        self.doc.openTransaction("3D Spline" if self.new else "Edit 3D Spline")
        self.body = _body(self.doc) if self.new else spline.getParentGeoFeatureGroup()
        self.form = self._build()
        gui = FreeCADGui.getDocument(self.doc_name)
        self.view = gui.ActiveView
        points = [spline_service.world(spline, p) for p in spline.Points] if spline is not None else []
        origin = self.body.getGlobalPlacement().Base if self.body is not None else V()
        self.editing = spline_points.SplinePoints(
            _View(self.view, self), points, bool(spline.Closed) if spline is not None else False, origin,
            points_changed=self._points_changed, picked=self._show)
        self.dots = _Dots(self.view)
        # a spline a pipe has hidden shows while it is edited, so its curve can be clicked; hidden again after
        self.was_hidden = spline is not None and not spline.Visibility
        if self.was_hidden:
            spline.Visibility = True
        self._listen()
        self._show()

    # -- the form ----------------------------------------------------------------------------------------

    def _build(self):
        form = QtWidgets.QWidget()
        form.setObjectName("StudioSplinePanel")
        form.setWindowTitle("3D Spline")
        form.setWindowIcon(_icon())
        layout = QtWidgets.QFormLayout(form)
        hint = QtWidgets.QLabel(
            "Click to place points: on the model, or in space, facing you. Drag a dot to move its point; "
            "click the curve to put one between two.", objectName="splineHint", wordWrap=True)
        layout.addRow(hint)
        self.count = QtWidgets.QLabel(objectName="splineCount")
        layout.addRow("Points", self.count)
        self.at_start = QtWidgets.QCheckBox("Add points at the start", objectName="splineAtStart")
        self.at_start.toggled.connect(self._at_start_changed)
        layout.addRow(self.at_start)
        self.closed = QtWidgets.QCheckBox("Closed loop", objectName="splineClosed")
        self.closed.setChecked(not self.new and bool(self.spline.Closed))  # before it is heard
        self.closed.toggled.connect(self._closed_changed)
        layout.addRow(self.closed)
        self.picked_label = QtWidgets.QLabel(objectName="splinePoint")
        layout.addRow("Picked", self.picked_label)
        self.fields = []
        for n, axis in enumerate("XYZ"):
            field = FreeCADGui.UiLoader().createWidget("Gui::QuantitySpinBox")
            field.setObjectName("spline" + axis)
            field.setProperty("unit", "mm")
            field.setProperty("minimum", -1e9)
            field.setProperty("maximum", 1e9)
            field.valueChanged.connect(lambda quantity, n=n: self._typed(n))
            layout.addRow(axis, field)
            self.fields.append(field)
        self.remove = QtWidgets.QPushButton("Remove Point", objectName="splineRemove")
        self.remove.setToolTip("Takes the picked point out (Delete)")
        self.remove.clicked.connect(self._remove)
        layout.addRow(self.remove)
        self.problem = QtWidgets.QLabel(objectName="splineProblem", wordWrap=True)
        self.problem.setStyleSheet("color: #C0392B")
        layout.addRow(self.problem)
        return form

    def _show(self):
        editing = getattr(self, "editing", None)
        if editing is None:
            return
        self.count.setText(str(len(editing.points)))
        picked = editing.selected
        has_pick = picked is not None and picked < len(editing.points)
        self.picked_label.setText(f"Point {picked + 1} of {len(editing.points)}" if has_pick else "None")
        local = self._local(editing.points[picked]) if has_pick else V()
        for field, value in zip(self.fields, (local.x, local.y, local.z)):
            if not field.hasFocus():  # not while a number is being typed in it
                field.blockSignals(True)
                field.setProperty("rawValue", value)
                field.blockSignals(False)
            field.setEnabled(has_pick)
        self.remove.setEnabled(has_pick)
        self.closed.blockSignals(True)
        self.closed.setChecked(editing.closed)
        self.closed.blockSignals(False)
        problem = editing.problem
        if not problem and self.spline is not None and not self.spline.isValid():
            problem = self.spline.getStatusString()
        self.problem.setText(problem)
        self.dots.show(editing.points, picked)

    # -- coordinates --------------------------------------------------------------------------------------

    def _frame(self):
        if self.spline is not None:
            return self.spline.getGlobalPlacement()
        return self.body.getGlobalPlacement() if self.body is not None else FreeCAD.Placement()

    def _local(self, point):
        return self._frame().inverse().multVec(V(point))

    def _world(self, point):
        return self._frame().multVec(V(point))

    def spline_name(self):
        return self.spline.Name if self.spline is not None else None

    def on_curve(self, point):
        """`point` (picked on the curve as drawn, a polyline) moved onto the curve itself."""
        local = [self._local(p) for p in self.editing.points]
        try:
            curve = spline_service.curve(local, self.editing.closed)
        except ValueError:
            return None
        return self._world(curve.value(curve.parameter(self._local(point))))

    # -- changes ---------------------------------------------------------------------------------------------

    def _points_changed(self, done):
        points = [self._local(p) for p in self.editing.points]
        if self.spline is None:
            if len(points) < spline_service.least(self.editing.closed):
                self._show()
                return
            self.spline = spline_service.make(self.body, points, self.editing.closed)
            SplineView(self.spline.ViewObject)
        else:
            self.spline.Closed = self.editing.closed
            self.spline.Points = points
        if done:
            self.doc.recompute()
        else:
            self.spline.recompute()  # just the curve while dragging; what follows it, at the end
        self._show()

    def _typed(self, axis):
        """The picked point's X, Y or Z (`axis` 0, 1, 2) typed, in the body's coordinates."""
        picked = self.editing.selected
        if picked is None:
            return
        local = self._local(self.editing.points[picked])
        setattr(local, "xyz"[axis], float(self.fields[axis].property("rawValue")))
        self.editing.set_point(picked, self._world(local))
        self._show()

    def _remove(self):
        self.editing.delete()
        self._show()

    def _at_start_changed(self, at_start):
        self.editing.at_start = at_start

    def _closed_changed(self, closed):
        self.editing.set_closed(closed)
        self._show()

    # -- the view's events -------------------------------------------------------------------------------

    def _listen(self):
        from pivy import coin
        import StudioGui

        self._callbacks = [
            (coin.SoMouseButtonEvent.getClassTypeId(),
             self.view.addEventCallbackPivy(coin.SoMouseButtonEvent.getClassTypeId(), self._mouse)),
            (coin.SoLocation2Event.getClassTypeId(),
             self.view.addEventCallbackPivy(coin.SoLocation2Event.getClassTypeId(), self._motion)),
        ]
        StudioGui.view_picking(False)
        self._keys = StudioGui.add_key_filter(self._key)

    def _mouse(self, node):
        from pivy import coin

        event = node.getEvent()
        if event.getButton() != coin.SoMouseButtonEvent.BUTTON1:
            return
        x, y = event.getPosition().getValue()
        if event.getState() == coin.SoButtonEvent.DOWN:
            self.editing.press(x, y)
        else:
            self.editing.release(x, y)
        node.setHandled()
        self._show()

    def _motion(self, node):
        if not self.editing.dragging:
            return
        x, y = node.getEvent().getPosition().getValue()
        self.editing.drag(x, y)
        node.setHandled()
        self._show()

    def _key(self, event_type, key, modifiers):
        if key not in _DELETE_KEYS or self.editing.selected is None or current_panel() is not self:
            return False
        if event_type == _KEY_PRESS:
            QtCore.QTimer.singleShot(0, self._remove)
        return event_type in (_KEY_PRESS, _SHORTCUT_OVERRIDE)

    def forget(self):
        """Stops hearing the view and the keys, takes the dots away and turns picking back on."""
        import StudioGui

        for kind, callback in getattr(self, "_callbacks", []):
            try:
                self.view.removeEventCallbackPivy(kind, callback)
            except Exception:
                pass  # the view has gone with its document
        self._callbacks = []
        if getattr(self, "_keys", None) is not None:
            StudioGui.remove_key_filter(self._keys)
            self._keys = None
            StudioGui.view_picking(True)
        if getattr(self, "dots", None) is not None:
            self.dots.remove()
            self.dots = None

    # -- the task dialog -----------------------------------------------------------------------------------

    def getStandardButtons(self):
        return QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel

    def accept(self):
        if self.spline is None:  # fewer than two points: nothing made
            return self.reject()
        self.doc.recompute()
        if self.was_hidden:
            self.spline.Visibility = False
        self.doc.commitTransaction()
        self._close()
        return True

    def reject(self):
        self.doc.abortTransaction()  # a new spline goes; an edited one is as it was
        if self.was_hidden and self.spline is not None:
            self.spline.Visibility = False
        self.doc.recompute()
        self._close()
        return True

    def open(self):
        """Whether its dialog is still up, on a document still open."""
        return self.doc_name in FreeCAD.listDocuments() and bool(FreeCADGui.Control.activeDialog())

    def _close(self):
        global _panel
        if _panel is self:
            _panel = None
        self.forget()
        FreeCADGui.Control.closeDialog()
        gui = FreeCADGui.getDocument(self.doc_name)
        if gui is not None and gui.getInEdit() is not None:
            gui.resetEdit()


# -- the model tree ----------------------------------------------------------------------------------------
class SplineView:
    """The view provider proxy of a 3D Spline: its icon and its panel."""

    def __init__(self, vobj):
        vobj.Proxy = self
        self.Object = vobj.Object
        vobj.signalChangeIcon()  # the model tree drew the row before the proxy came

    def attach(self, vobj):
        self.Object = vobj.Object

    def getIcon(self):
        return icon_service.icon_path("spline-3d")

    def setEdit(self, vobj, mode=0):
        if mode != 0 or not can_start():
            return None
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Control.showDialog(SplinePanel(spline=vobj.Object))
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

        opened.when_read(doc.Name, self.restored)  # made, or being opened: FreeCAD tells nothing once it's read

    def restored(self, doc):
        for obj in doc.Objects:
            if isinstance(getattr(obj, "Proxy", None), spline_service.SplineFeature):
                if getattr(obj, "ViewObject", None) is not None and not isinstance(obj.ViewObject.Proxy, SplineView):
                    SplineView(obj.ViewObject)


_watch = None


def install_once():
    global _watch
    if _watch is None:
        _watch = _Watch()
        FreeCAD.addDocumentObserver(_watch)
    return _watch
