# SPDX-License-Identifier: LGPL-2.1-or-later
"""Snap together in the app (PLAN 5.9, docs/adr/0027; studio.services.snap).

A part dragged in the view (PLAN 5.5) and let go near a fitting building block point of another part snaps there:
the joint is made (a pin turning in its hole, a screw fastened, a tongue sliding in its slot), its own undo step
after the drag's, and the status bar says what snapped. Snap Together (Assemble) snaps the picked part to the
nearest fitting point however far it is.

After each snap a small box pops up by the part (the user, 2026-12-04: "a dialog box should appear asking if I want
an offset or if the orientation should be flipped", for pins, screws and tongues): **Flush** (as it snapped) or
**Offset** by a distance out of the face, **Flip** (in from the other side of a hole that goes through), then
**Keep** (Enter) or **Undo** (Esc). The snap's undo step stays open while the box is up, as a tool's panel keeps
it: Keep closes it, Undo drops it; anything else started meanwhile (a drag, a tool, Ctrl+Z) keeps the snap first.
"""

import os

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets  # FreeCAD's PySide shim

from studio.services import assembly
from studio.services import snap as service

STEP_NAME = "Snap Together"
WHAT = {"Revolute": "it turns in it", "Rigid": "fastened", "Slider": "it slides along it"}

_box = None


def icon_path():
    return os.path.join(FreeCAD.getHomePath(), "Mod", "Studio", "Resources", "icons", "line", "snap.svg")


def picked_part():
    from studio.shell import assembly as assembly_shell

    for part in assembly_shell.picked_in_design():
        if part is not None and part.getParentGeoFeatureGroup() is not None:
            return part
    return None


def can_snap():
    return FreeCAD.ActiveDocument is not None and not FreeCADGui.Control.activeDialog() and picked_part() is not None


def snap_picked():
    """Snap Together: the picked part snapped once the command is over (FreeCAD closes a command's undo step as it
    returns; the snap's stays open while its box is up)."""
    part = picked_part()
    if part is None:
        return
    name = part.Name, part.Document.Name
    QtCore.QTimer.singleShot(0, lambda: _snap_picked(*name))


def _snap_picked(part_name, doc_name):
    doc = FreeCAD.listDocuments().get(doc_name)
    part = doc.getObject(part_name) if doc is not None else None
    if part is None:
        return
    if run(part, near=0) is None:
        say(f"No building block point of another part fits {part.Label}'s (a pin needs a hole of its size, a screw "
            f"a threaded hole, a tongue a slot)")


def run(part, near=None):
    """`part` snapped (studio.services.snap.snap) and the box after a snap shown, its undo step open until the box
    is done; the joint, or None."""
    doc = part.Document
    found = service.nearest(part, near)
    if found is None or assembly.is_grounded(part):
        return None
    keep_box()
    _, kind, mine, other, theirs = found
    doc.openTransaction(STEP_NAME)
    try:
        joint = service.join(kind, other, theirs, part, mine)
    except Exception as e:  # noqa: BLE001 (FreeCAD's joint code: nothing kept, said)
        doc.abortTransaction()
        say(f"{part.Label} couldn't snap to {other.Label}: {e}")
        return None
    say(f"{part.Label} snapped to {other.Label}: its {mine.kind} in the {theirs.kind} ({kind.lower()})")
    global _box
    _box = SnapBox(part, other, joint, kind)
    return joint


def say(text):
    main = FreeCADGui.getMainWindow()
    if main is not None:
        main.statusBar().showMessage(text, 8000)
    FreeCAD.Console.PrintMessage(f"{text}\n")


def current_box():
    return _box


def keep_box(*_):
    """The box after a snap, if up, done as Keep (something else is starting)."""
    if _box is not None:
        _box.keep()


class SnapBox(QtWidgets.QFrame):
    """The box after a snap: Flush, Offset or Centered, Flip, Keep or Undo."""

    def __init__(self, part, other, joint, kind):
        super().__init__(FreeCADGui.getMainWindow())
        self.doc, self.part, self.other, self.joint = part.Document, part, other, joint
        self._done = False
        self.setObjectName("StudioSnapBox")
        self.setFrameShape(QtWidgets.QFrame.StyledPanel)
        self.setAutoFillBackground(True)
        self.setFocusPolicy(QtCore.Qt.StrongFocus)
        rows = QtWidgets.QVBoxLayout(self)
        rows.setContentsMargins(10, 8, 10, 8)
        title = QtWidgets.QLabel(f"<b>{part.Label}</b> snapped into {other.Label}: {WHAT.get(kind, kind.lower())}")
        title.setObjectName("snapTitle")
        rows.addWidget(title)
        where = QtWidgets.QHBoxLayout()
        self.flush = QtWidgets.QRadioButton("Flush", objectName="snapFlush")
        self.flush.setChecked(True)
        self.offset = QtWidgets.QRadioButton("Offset", objectName="snapOffset")
        self.distance = FreeCADGui.UiLoader().createWidget("Gui::QuantitySpinBox", self)
        self.distance.setObjectName("snapDistance")
        self.distance.setProperty("unit", "mm")
        self.distance.setProperty("minimum", -1000.0)
        self.distance.setProperty("maximum", 1000.0)
        self.distance.setProperty("rawValue", 0.0)
        self.distance.setEnabled(False)
        self.distance.setToolTip("How far it stands out of the face (less than 0: deeper in)")
        self.centered = QtWidgets.QRadioButton("Centered", objectName="snapCentered")
        self.centered.setToolTip("In the middle of its hole, sticking out the same each side (a pin through both "
                                 "sides of a piston)")
        self._can_center()
        where.addWidget(self.flush)
        where.addWidget(self.offset)
        where.addWidget(self.distance)
        where.addWidget(self.centered)
        rows.addLayout(where)
        buttons = QtWidgets.QHBoxLayout()
        self.flip_button = QtWidgets.QPushButton("Flip", objectName="snapFlip")
        self.flip_button.setToolTip("In from the other side")
        self.flip_button.setEnabled(service.can_flip(joint))
        if not self.flip_button.isEnabled():
            self.flip_button.setToolTip("Only one way in: the hole doesn't go through")
        self.keep_button = QtWidgets.QPushButton("Keep", objectName="snapKeep")
        self.keep_button.setDefault(True)
        self.undo_button = QtWidgets.QPushButton("Undo", objectName="snapUndo")
        buttons.addWidget(self.flip_button)
        buttons.addStretch(1)
        buttons.addWidget(self.keep_button)
        buttons.addWidget(self.undo_button)
        rows.addLayout(buttons)
        hint = QtWidgets.QLabel("Enter keeps it, Esc undoes the snap", objectName="snapHint")
        hint.setEnabled(False)
        rows.addWidget(hint)
        for button in (self.flush, self.offset, self.centered):
            button.toggled.connect(self._where_toggled)
        self.distance.valueChanged.connect(self._distance_changed)
        self.flip_button.clicked.connect(self.flip)
        self.keep_button.clicked.connect(self.keep)
        self.undo_button.clicked.connect(self.undo)
        self._watch = _Watch(self)
        FreeCAD.addDocumentObserver(self._watch)
        self.adjustSize()
        self._place()
        self.show()
        self.raise_()
        self.setFocus()

    def _place(self):
        """By the part, inside the 3D view."""
        main = self.parentWidget()
        try:
            import StudioGui

            frame = StudioGui.view_frame()
            both = _on_screen([self.part, self.other])
            own = _on_screen([self.part])
        except Exception:  # noqa: BLE001 (no 3D view: the middle of the window)
            self.move(max(0, (main.width() - self.width()) // 2), max(0, (main.height() - self.height()) // 2))
            return
        x, y = _beside(both, frame, self.width(), self.height()) or _beside(own, frame, self.width(), self.height(),
                                                                          force=True)
        self.move(main.mapFromGlobal(QtCore.QPoint(x, y)))

    # -- what the box changes ------------------------------------------------------------------------------------

    def offset_now(self):
        if self.flush.isChecked():
            return 0.0
        if self.centered.isChecked():
            middle = service.centered(self.joint)
            if middle is not None:
                return middle
        return float(self.distance.property("rawValue"))

    def _can_center(self):
        """Centered only for a pin in a hole that has a middle (POLISH #102)."""
        can = service.can_center(self.joint)
        self.centered.setEnabled(can)
        if not can and self.centered.isChecked():
            self.flush.setChecked(True)

    def _where_toggled(self, on):
        if not on:  # the button that went off: the one going on does the work
            return
        self.distance.setEnabled(self.offset.isChecked())
        if self.centered.isChecked():
            self._show_distance(self.offset_now())  # how far out the middle is, for Offset to start from
        self._apply()

    def _show_distance(self, value):
        self.distance.blockSignals(True)
        self.distance.setProperty("rawValue", float(value))
        self.distance.blockSignals(False)

    def _distance_changed(self, *_):
        if self.offset.isChecked():
            self._apply()

    def _apply(self):
        if self._done:
            return
        try:
            service.adjust(self.joint, self.offset_now())
        except Exception as e:  # noqa: BLE001
            say(f"Couldn't move {self.part.Label}: {e}")

    def flip(self):
        if self._done:
            return
        try:
            self.joint = service.flip(self.joint)
            self._can_center()
            if self.centered.isChecked():
                self._apply()  # the middle from the other side
        except Exception as e:  # noqa: BLE001
            say(f"Couldn't flip {self.part.Label}: {e}")

    # -- done ----------------------------------------------------------------------------------------------------

    def keep(self):
        """The snap kept as it is now: one undo step."""
        if self._done:
            return
        self._finish()
        self.doc.commitTransaction()
        self.doc.recompute()

    def undo(self):
        """The snap dropped: the part back where it was let go."""
        if self._done:
            return
        self._finish()
        self.doc.abortTransaction()
        self.doc.recompute()
        say(f"{self.part.Label} not snapped")

    def ended_elsewhere(self):
        """The snap's undo step was closed by something else (Ctrl+Z, another tool): the box goes."""
        if not self._done:
            self._finish()

    def _finish(self):
        global _box
        self._done = True
        FreeCAD.removeDocumentObserver(self._watch)
        if _box is self:
            _box = None
        self.hide()
        self.deleteLater()

    def keyPressEvent(self, event):
        if event.key() in (QtCore.Qt.Key_Return, QtCore.Qt.Key_Enter):
            self.keep()
        elif event.key() == QtCore.Qt.Key_Escape:
            self.undo()
        else:
            super().keyPressEvent(event)


GAP = 16  # px between the box and the parts, and from the view's edge


def _on_screen(parts):
    """Where `parts` show in the 3D view, on the screen: (left, top, right, bottom)."""
    import StudioGui

    xs, ys = [], []
    for part in parts:
        bound = part.Shape.BoundBox
        for x in (bound.XMin, bound.XMax):
            for y in (bound.YMin, bound.YMax):
                for z in (bound.ZMin, bound.ZMax):
                    gx, gy = StudioGui.view_global(x, y, z)
                    xs.append(gx)
                    ys.append(gy)
    return min(xs), min(ys), max(xs), max(ys)


def _beside(rect, frame, width, height, force=False):
    """Where a `width` x `height` box goes beside `rect` inside the view `frame` (x, y, w, h): right, left, below,
    then above it; None if it fits nowhere, unless `force` (then on the right, kept in the view)."""
    left, top, right, bottom = rect
    fx, fy, fw, fh = frame
    middle_y = (top + bottom) // 2 - height // 2
    middle_x = (left + right) // 2 - width // 2

    def kept(x, y):
        return (min(max(x, fx + GAP), fx + fw - width - GAP), min(max(y, fy + GAP), fy + fh - height - GAP))

    for x, y, fits in ((right + GAP, middle_y, right + GAP + width <= fx + fw - GAP),
                       (left - GAP - width, middle_y, left - GAP - width >= fx + GAP),
                       (middle_x, bottom + GAP, bottom + GAP + height <= fy + fh - GAP),
                       (middle_x, top - GAP - height, top - GAP - height >= fy + GAP)):
        if fits:
            return kept(x, y)
    return kept(right + GAP, middle_y) if force else None


class _Watch:
    """The box's document: its undo step closed elsewhere, or the design closed."""

    def __init__(self, box):
        self.box = box

    def _ours(self, doc):
        return not self.box._done and doc.Name == self.box.doc.Name

    def slotCommitTransaction(self, doc):
        if self._ours(doc):
            QtCore.QTimer.singleShot(0, self.box.ended_elsewhere)

    def slotAbortTransaction(self, doc):
        self.slotCommitTransaction(doc)

    def slotUndoDocument(self, doc):
        self.slotCommitTransaction(doc)

    def slotRedoDocument(self, doc):
        self.slotCommitTransaction(doc)

    def slotDeletedDocument(self, doc):
        self.slotCommitTransaction(doc)


def after_drag(kind, doc_name, assembly_name, sub):
    """A drag started: a box still up is kept. A drag ended: the dragged part snapped if it was let go near a
    fitting point."""
    if kind == "start":
        keep_box()
    elif kind == "end":
        QtCore.QTimer.singleShot(0, lambda: _dragged(doc_name, assembly_name, sub))


def _dragged(doc_name, assembly_name, sub):
    doc = FreeCAD.listDocuments().get(doc_name)
    made = doc.getObject(assembly_name) if doc is not None else None
    if made is None or FreeCADGui.Control.activeDialog():
        return
    grabbed = made.getSubObject(sub, retType=1)
    part = assembly.part_of(grabbed) if grabbed is not None else None
    from studio.services import motion

    if part is not None and not motion.is_held(part):  # one its joints hold only moved as they let it (#115)
        run(part)


_installed = False


def install_once():
    global _installed
    if _installed:
        return
    from studio.shell import app, part_drag

    part_drag.listen(after_drag)
    app.command_service().before_run.append(keep_box)  # a tool started: the snap kept first
    _installed = True
