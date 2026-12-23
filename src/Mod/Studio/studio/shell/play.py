# SPDX-License-Identifier: LGPL-2.1-or-later
"""Play (PLAN 5R.7, engine batch 10; POLISH #157; studio.services.play): the design's motion worked out first, then
shown smoothly, its springs squashing.

The part to turn picked (the flywheel), Assemble › Play opens its panel: Turns and Seconds a turn; Play works the
motion out (a note says so while it does) and plays it, Pause stops it where it is, the slider goes to any moment,
Loop plays it again and again. A library spring is drawn squashed by the part pressing it (its solid stays as built:
the drawing's scale only). Close puts every part back where it was; nothing is left in the design, no step to undo.
"""

import os
import time

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets  # FreeCAD's PySide shim

from studio.services import assembly
from studio.services import play as service

SQUASH_NODE = "StudioSquash"

_panel = None


def current_panel():
    return _panel


def icon_path():
    return os.path.join(FreeCAD.getHomePath(), "Mod", "Studio", "Resources", "icons", "line", "play.svg")


def can_play():
    doc = FreeCAD.ActiveDocument
    if doc is None or FreeCADGui.ActiveDocument is None or FreeCADGui.Control.activeDialog():
        return False
    return assembly.assembly_of(doc) is not None and len(assembly.parts(doc)) >= 2


def _picked_part():
    for pick in FreeCADGui.Selection.getSelectionEx("", 0):
        names = pick.SubElementNames or [""]
        part = assembly.picked_part(pick.Object, names[0])
        if part is not None:
            return part
    return None


def start():
    panel = Panel(FreeCAD.ActiveDocument, _picked_part())
    dialog = FreeCADGui.Control.showDialog(panel)
    if dialog is not None:
        dialog.setAutoCloseOnDeletedDocument(True)
        dialog.setDocumentName(panel.doc.Name)
    return panel


class _Squash:
    """Springs drawn squashed: a scale along each one's axis, from where it sits, in its drawing (its view
    provider's root, after its placement)."""

    def __init__(self):
        self.nodes = {}  # a spring's name: (its root, the scale node)

    def set(self, spring, factor):
        node = self.nodes.get(spring.Name)
        if node is None:
            from pivy import coin

            view = getattr(spring, "ViewObject", None)
            root = getattr(view, "RootNode", None) if view is not None else None
            if root is None:
                return
            scale = coin.SoTransform()
            scale.setName(SQUASH_NODE)
            at = next((i + 1 for i in range(root.getNumChildren())
                       if root.getChild(i).isOfType(coin.SoTransform.getClassTypeId())), 0)
            root.insertChild(scale, at)
            node = self.nodes[spring.Name] = (root, scale)
        node[1].scaleFactor.setValue(1.0, 1.0, factor)

    def clear(self):
        for root, scale in self.nodes.values():
            try:
                root.removeChild(scale)
            except (RuntimeError, ReferenceError):  # its drawing went with the design
                pass
        self.nodes = {}


class _Picks:
    def __init__(self, panel):
        self.panel = panel

    def addSelection(self, doc, obj, sub, _point):
        QtCore.QTimer.singleShot(0, self.panel.picked)


class Panel:
    def __init__(self, doc, part=None):
        global _panel
        _panel = self
        self.doc = doc
        self.doc_name = doc.Name
        self.part = None
        self.motion = None
        self.frame = 0
        self._squash = _Squash()
        self._timer = QtCore.QTimer()
        # Qt's usual timer ticks in Windows' 15.6 ms steps: a 33 ms frame came each 47 ms (engine batch 10)
        self._timer.setTimerType(QtCore.Qt.PreciseTimer)
        self._timer.timeout.connect(self._next)
        self._started = (0.0, 0)  # (when, the frame then) the playing started from: frames go by the clock
        self.form = self._build()
        self._picks = _Picks(self)
        FreeCADGui.Selection.addObserver(self._picks)
        self._take(part)

    # -- the form ----------------------------------------------------------------------------------------------

    def _build(self):
        from PySide import QtGui

        form = QtWidgets.QWidget()
        form.setObjectName("StudioPlayPanel")
        form.setWindowTitle("Play")
        form.setWindowIcon(QtGui.QIcon(icon_path()))
        layout = QtWidgets.QVBoxLayout(form)
        self.what = QtWidgets.QLabel(objectName="playWhat", wordWrap=True)
        layout.addWidget(self.what)
        fields = QtWidgets.QFormLayout()
        self.turns = QtWidgets.QDoubleSpinBox(objectName="playTurns")
        self.turns.setRange(0.25, 20)
        self.turns.setSingleStep(0.25)
        self.turns.setValue(2)
        self.turns.setToolTip("How many times round the picked part turns")
        fields.addRow("Turns", self.turns)
        self.seconds = QtWidgets.QDoubleSpinBox(objectName="playSeconds")
        self.seconds.setRange(0.25, 30)
        self.seconds.setSingleStep(0.25)
        self.seconds.setValue(service.SECONDS_PER_TURN)
        self.seconds.setSuffix(" s")
        self.seconds.setToolTip("How long each turn takes: more is slower")
        fields.addRow("Seconds a turn", self.seconds)
        layout.addLayout(fields)
        for field in (self.turns, self.seconds):
            field.valueChanged.connect(self._changed)
        row = QtWidgets.QHBoxLayout()
        self.play_button = QtWidgets.QPushButton("Play", objectName="playPlay")
        self.play_button.setToolTip("Works the motion out (once), then plays it")
        self.play_button.clicked.connect(self.toggle)
        row.addWidget(self.play_button)
        self.loop = QtWidgets.QCheckBox("Loop", objectName="playLoop")
        self.loop.setChecked(True)
        self.loop.setToolTip("Plays it again and again")
        row.addWidget(self.loop)
        row.addStretch(1)
        layout.addLayout(row)
        self.slider = QtWidgets.QSlider(QtCore.Qt.Horizontal, objectName="playWhen")
        self.slider.setToolTip("Drag to go to any moment")
        self.slider.setEnabled(False)
        self.slider.valueChanged.connect(self._went_to)
        layout.addWidget(self.slider)
        self.note = QtWidgets.QLabel(objectName="playNote", wordWrap=True)
        layout.addWidget(self.note)
        layout.addStretch(1)
        return form

    def _take(self, part):
        """`part` the one to turn, if it turns on a joint; said in the panel either way."""
        said = None
        if part is not None:
            try:
                service.driver(part)
            except ValueError as e:
                said, part = str(e), None
        if part is not None:
            self._forget()
            self.part = part
        if self.part is not None:
            self.what.setText(f"Turns: {self.part.Label}")
        else:
            self.what.setText(said or "Click the part that turns it all (a crank, a flywheel), then Play.")
        self.play_button.setEnabled(self.part is not None)

    def picked(self):
        if self.motion is None or not self._timer.isActive():
            part = _picked_part()
            if part is not None and part != self.part:
                self._take(part)

    # -- playing -----------------------------------------------------------------------------------------------

    def playing(self):
        return self._timer.isActive()

    def toggle(self):
        if self.playing():
            self.pause()
        else:
            self.play()

    def play(self):
        if self.part is None:
            return
        if self.motion is None and not self._work_out():
            return
        if self.frame >= len(self.motion) - 1:
            self._show(0)
        self.play_button.setText("Pause")
        self._started = (time.perf_counter(), self.frame)
        self._timer.start(round(1000 / service.FPS))

    def pause(self):
        self._timer.stop()
        self.play_button.setText("Play")

    def _work_out(self):
        self.note.setText("Working out the motion…")
        QtWidgets.QApplication.processEvents()
        took = time.perf_counter()
        try:
            self.motion = service.Play(self.part, turns=self.turns.value(),
                                       seconds=self.turns.value() * self.seconds.value())
        except Exception as e:  # noqa: BLE001 (the solver's: said, nothing else)
            self.motion = None
            self.note.setText(f"It can't move that way: {e}")
            return False
        took = time.perf_counter() - took
        self.note.setText(f"Worked out in {took:.1f} s: {len(self.motion)} frames.")
        self.slider.blockSignals(True)
        self.slider.setRange(0, len(self.motion) - 1)
        self.slider.setValue(0)
        self.slider.blockSignals(False)
        self.slider.setEnabled(True)
        self.frame = 0
        return True

    def _next(self):
        if self.motion is None:
            self.pause()
            return
        # the frame the clock says (a drawing too slow for each frame skips some, and keeps time)
        when, first = self._started
        frame = first + round((time.perf_counter() - when) * service.FPS)
        if frame == self.frame:
            return
        if frame >= len(self.motion):
            if not self.loop.isChecked():
                self._show(len(self.motion) - 1)
                self.pause()
                return
            frame %= len(self.motion)
        self._show(frame)

    def _show(self, frame):
        try:
            self.motion.show(frame)
        except ReferenceError:  # the design closed under it
            self._timer.stop()
            self.motion = None
            return
        self.frame = frame
        for name, factor in self.motion.squashes().items():
            spring = self.doc.getObject(name)
            if spring is not None:
                self._squash.set(spring, factor)
        self.slider.blockSignals(True)
        self.slider.setValue(frame)
        self.slider.blockSignals(False)

    def _went_to(self, frame):
        if self.motion is not None:
            self.pause()
            self._show(frame)

    def _changed(self, _value=None):
        """Turns or speed changed: worked out again at the next Play."""
        playing = self.playing()
        self._forget()
        if playing:
            self.play()

    def _forget(self):
        """The motion worked out let go: the parts back where they were, the springs as built."""
        self.pause()
        if self.motion is not None:
            motion, self.motion = self.motion, None
            try:
                motion.close()
            except ReferenceError:
                pass
        self._squash.clear()
        self.frame = 0
        self.slider.setEnabled(False)
        self.note.setText("")

    # -- the task dialog ---------------------------------------------------------------------------------------

    def getStandardButtons(self):
        return QtWidgets.QDialogButtonBox.Close

    def reject(self):
        self._close()
        return True

    def accept(self):
        self._close()
        return True

    def autoClosedOnDeletedDocument(self):
        self._timer.stop()
        self.motion = None  # its objects went with the design
        self._squash.nodes = {}
        self._close(dialog=False)

    def _close(self, dialog=True):
        global _panel
        self._forget()
        if self._picks is not None:
            FreeCADGui.Selection.removeObserver(self._picks)
            self._picks = None
        if _panel is self:
            _panel = None
        if dialog:
            FreeCADGui.Control.closeDialog()
