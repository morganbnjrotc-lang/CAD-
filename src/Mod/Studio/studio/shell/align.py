# SPDX-License-Identifier: LGPL-2.1-or-later
"""Align in the app (POLISH #197, docs/adr/0043; studio.services.align): a part, or a whole imported assembly, brought
to another by a click on each.

Assemble › Align opens a panel that says what to click next: a spot on what should move, then where it goes. A dot and
an arrow show the spot under the pointer before it is clicked (a face's middle, a hole's middle, a corner), and stay
where one was. The second click moves it there; Flip, the gap and the turn change it as they are typed, and one more
spot clicked on each settles which way round it sits. Align Another keeps that and starts on the next, so a row of
references is put together without leaving the tool; each is a step to undo of its own. OK keeps, Cancel puts the last
one back.
"""

import math
import os

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets  # FreeCAD's PySide shim

from studio.services import align as service

STEP_NAME = "Align"
MARKS = "StudioAlignMarks"
HOVER = (1.0, 0.72, 0.0)
MOVES = (1.0, 0.45, 0.0)
STAYS = (0.1, 0.6, 1.0)
ARROW = 45  # pixels

_panel = None


def icon_path():
    return os.path.join(FreeCAD.getHomePath(), "Mod", "Studio", "Resources", "icons", "line", "align.svg")


def current_panel():
    return _panel


def can_align():
    doc = FreeCAD.ActiveDocument
    return doc is not None and FreeCADGui.ActiveDocument is not None and bool(doc.Objects) \
        and not FreeCADGui.Control.activeDialog()


def start():
    picks = [(pick.Object, sub, FreeCAD.Vector(point)) for pick in FreeCADGui.Selection.getSelectionEx("", 0)
             for sub, point in zip(pick.SubElementNames, pick.PickedPoints)]
    panel = Panel(FreeCAD.ActiveDocument)
    dialog = FreeCADGui.Control.showDialog(panel)
    if dialog is not None:
        dialog.setAutoCloseOnDeletedDocument(True)
        dialog.setDocumentName(panel.doc.Name)
    for pick in picks[:2]:  # what was already clicked counts
        panel.take(*pick)
    return panel


class _Picks:
    """Clicks and the pointer over things, told to the panel once FreeCAD is done with them."""

    def __init__(self, panel):
        self.panel = panel

    def addSelection(self, doc, obj, sub, point):
        QtCore.QTimer.singleShot(0, lambda: self.panel.picked(doc, obj, sub, FreeCAD.Vector(*point)))

    def setPreselection(self, *_):
        self.panel.hover_soon()

    def removePreselection(self, *_):
        self.panel.hover_soon()


class _Marks:
    """Dots with arrows drawn over the parts in the design's view; the pointer goes through them."""

    def __init__(self, doc):
        from pivy import coin

        self.view = FreeCADGui.getDocument(doc.Name).ActiveView
        self.root = coin.SoAnnotation()
        self.root.setName(MARKS)
        style = coin.SoPickStyle()
        style.style = coin.SoPickStyle.UNPICKABLE
        self.root.addChild(style)
        light = coin.SoLightModel()
        light.model = coin.SoLightModel.BASE_COLOR
        self.root.addChild(light)
        look = coin.SoDrawStyle()
        look.pointSize = 11
        look.lineWidth = 3
        self.root.addChild(look)
        self.shown = {}
        self.view.getSceneGraph().addChild(self.root)

    def _pixel(self, point):
        """A pixel's size in the design at `point`."""
        from pivy import coin

        camera, tall = self.view.getCameraNode(), max(self.view.getSize()[1], 1)
        if camera.isOfType(coin.SoOrthographicCamera.getClassTypeId()):
            return camera.height.getValue() / tall
        away = (FreeCAD.Vector(*camera.position.getValue().getValue()) - point).Length
        return 2 * away * math.tan(camera.heightAngle.getValue() / 2) / tall

    def show(self, name, spot, color):
        """The mark `name` at `spot`, or gone with None."""
        from pivy import coin

        old = self.shown.pop(name, None)
        if old is not None:
            self.root.removeChild(old)
        if spot is None:
            return
        mark = coin.SoSeparator()
        paint = coin.SoBaseColor()
        paint.rgb = color
        mark.addChild(paint)
        ends = [spot.point]
        if spot.direction is not None:
            tip = spot.point + spot.direction * ARROW * self._pixel(spot.point)
            ends = [spot.point, tip]
        where = coin.SoCoordinate3()
        where.point.setValues(0, len(ends), [tuple(p) for p in ends])
        mark.addChild(where)
        dot = coin.SoPointSet()
        dot.numPoints = 1
        mark.addChild(dot)
        if len(ends) == 2:
            mark.addChild(coin.SoLineSet())
        self.root.addChild(mark)
        self.shown[name] = mark

    def clear(self):
        for name in list(self.shown):
            self.show(name, None, None)

    def close(self):
        try:
            self.view.getSceneGraph().removeChild(self.root)
        except Exception:  # noqa: BLE001 (the view closed)
            pass


class Panel:
    def __init__(self, doc):
        global _panel
        _panel = self
        self.doc = doc
        self.first = None  # the spot clicked on what moves, until the second is
        self.align = None
        self.extra = None  # the first of a second pair
        self._loading = False
        self._hovering = False
        self.form = self._build()
        self.marks = _Marks(doc)
        FreeCADGui.Selection.clearSelection()
        self._picks = _Picks(self)
        FreeCADGui.Selection.addObserver(self._picks, 0)  # picks named from the design in, not resolved
        self._show()

    # -- the form ----------------------------------------------------------------------------------------------

    def _build(self):
        from PySide import QtGui

        form = QtWidgets.QWidget()
        form.setObjectName("StudioAlignPanel")
        form.setWindowTitle("Align")
        form.setWindowIcon(QtGui.QIcon(icon_path()))
        rows = QtWidgets.QVBoxLayout(form)
        self.what = QtWidgets.QLabel(objectName="alignWhat", wordWrap=True)
        rows.addWidget(self.what)
        self.note = QtWidgets.QLabel(objectName="alignNote", wordWrap=True)
        self.note.setStyleSheet("color: #d9534f;")
        rows.addWidget(self.note)
        self.box = QtWidgets.QWidget(objectName="alignFields")
        fields = QtWidgets.QFormLayout(self.box)
        fields.setContentsMargins(0, 0, 0, 0)
        self.flip_button = QtWidgets.QPushButton("Flip", objectName="alignFlip", checkable=True)
        self.flip_button.setToolTip("Turns it round, the other side against the spot")
        self.flip_button.toggled.connect(self._changed)
        fields.addRow("Facing", self.flip_button)
        loader = FreeCADGui.UiLoader()
        self.gap = loader.createWidget("Gui::QuantitySpinBox", self.box)
        self.gap.setObjectName("alignGap")
        self.gap.setProperty("unit", "mm")
        self.gap.setToolTip("How far apart the two spots stand")
        fields.addRow("Gap", self.gap)
        turning = QtWidgets.QHBoxLayout()
        self.turn = loader.createWidget("Gui::QuantitySpinBox", self.box)
        self.turn.setObjectName("alignTurn")
        self.turn.setProperty("unit", "deg")
        self.turn.setToolTip("Turns it about the arrow")
        turning.addWidget(self.turn, 1)
        self.quarter = QtWidgets.QPushButton("+90°", objectName="alignQuarter")
        self.quarter.setToolTip("A quarter turn more")
        self.quarter.clicked.connect(self._quarter)
        turning.addWidget(self.quarter)
        fields.addRow("Turn", turning)
        for field in (self.gap, self.turn):
            field.setProperty("minimum", -1e6)
            field.setProperty("maximum", 1e6)
            field.valueChanged.connect(self._changed)
        rows.addWidget(self.box)
        self.another = QtWidgets.QPushButton("Align Another", objectName="alignAnother")
        self.another.setToolTip("Keeps this one where it is and starts on the next")
        self.another.clicked.connect(self.next)
        rows.addWidget(self.another)
        rows.addStretch(1)
        return form

    def _show(self, wrong=""):
        """The panel says what to do now."""
        done = self.align is not None
        if self.first is None and not done:
            said = "<b>1.</b> Click a spot on what should <b>move</b>: a face, an edge, a hole or a corner."
        elif not done:
            said = f"<b>2.</b> Now click where <b>{self.first.on}</b> goes."
        elif self.extra is not None:
            said = "Now click the spot it lines up with, on the other one."
        else:
            said = (f"<b>{self.align.moving.Label}</b> is moved to <b>{self.align.staying.Label}</b>.<br>"
                    "Sits the wrong way round? Click one more spot on each (a second hole, a side), or turn it here.")
        self.what.setText(said)
        self.note.setText(wrong)
        self.note.setVisible(bool(wrong))
        self.box.setVisible(done)
        self.another.setVisible(done)

    # -- clicks ------------------------------------------------------------------------------------------------

    def picked(self, doc, obj, sub, point):
        if _panel is not self or doc != self.doc.Name:
            return
        root = self.doc.getObject(obj)
        if root is not None:
            self.take(root, sub, point)

    def take(self, root, sub, point=None):
        """A click on `sub` of `root` at `point`."""
        FreeCADGui.Selection.clearSelection()  # so the same spot can be clicked again
        try:
            spot = service.spot(root, sub, point)
            if self.align is not None:
                self._take_extra(spot)
            elif self.first is None:
                self.first = spot
                self.marks.show("first", spot, MOVES)
            else:
                self._place(spot)
        except ValueError as e:
            self._show(str(e))
            return
        self._show()

    def _place(self, spot):
        try:
            made = service.Align(self.first, spot)
        except ValueError:
            if service.both_held(self.first, spot):  # neither moves: start over
                self.first = None
                self.marks.clear()
            raise
        self.align, self.first = made, None
        self.doc.openTransaction(STEP_NAME)
        made.apply()
        self.marks.clear()
        self.marks.show("to", made.target, STAYS)

    def _take_extra(self, spot):
        if self.extra is None:
            self.align.side_of(spot)
            self.extra = spot
            self.marks.show("extra", spot, MOVES)
            return
        first, self.extra = self.extra, None
        self.marks.show("extra", None, None)
        self.align.line_up(first, spot)
        self._loading = True
        self.turn.setProperty("rawValue", self.align.turn)
        self._loading = False
        self.align.apply()

    def hover_soon(self):
        if not self._hovering:
            self._hovering = True
            QtCore.QTimer.singleShot(0, self._hover)

    def _hover(self):
        self._hovering = False
        if _panel is not self:
            return
        spot = None
        over = FreeCADGui.Selection.getPreselection()
        if over is not None and over.DocumentName == self.doc.Name and over.SubElementNames and over.PickedPoints:
            try:
                spot = service.spot(self.doc.getObject(over.ObjectName), over.SubElementNames[0], over.PickedPoints[0])
            except Exception:  # noqa: BLE001 (nothing to click there: no mark)
                spot = None
        self.marks.show("hover", spot, HOVER)

    # -- the fields --------------------------------------------------------------------------------------------

    def _changed(self, *_):
        if self._loading or self.align is None:
            return
        self.align.flip = self.flip_button.isChecked()
        self.align.gap = float(self.gap.property("rawValue"))
        self.align.turn = float(self.turn.property("rawValue"))
        self.align.apply()

    def _quarter(self):
        turn = float(self.turn.property("rawValue")) + 90
        self.turn.setProperty("rawValue", turn - 360 if turn >= 360 else turn)

    def next(self):
        """Keeps this one, and starts on another."""
        self._keep()
        self._show()

    def _keep(self):
        if self.align is not None:
            self.doc.recompute()
            self.doc.commitTransaction()
        self.align = self.extra = self.first = None
        self.marks.clear()
        self._loading = True
        self.flip_button.setChecked(False)
        self.gap.setProperty("rawValue", 0.0)
        self.turn.setProperty("rawValue", 0.0)
        self._loading = False

    # -- the task dialog ---------------------------------------------------------------------------------------

    def getStandardButtons(self):
        return QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel

    def accept(self):
        self._keep()
        self._close()
        return True

    def reject(self):
        if self.align is not None:
            self.align.put_back()
            self.doc.abortTransaction()
        self._close()
        return True

    def autoClosedOnDeletedDocument(self):
        self._close(dialog=False)

    def _close(self, dialog=True):
        global _panel
        if _panel is self:
            _panel = None
        self.align = self.first = self.extra = None
        self.marks.close()
        if self._picks is not None:
            FreeCADGui.Selection.removeObserver(self._picks)
            self._picks = None
        if dialog:
            FreeCADGui.Control.closeDialog()
