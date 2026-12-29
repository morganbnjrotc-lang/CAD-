# SPDX-License-Identifier: LGPL-2.1-or-later
"""Joints like Fusion's, in the app (PLAN 5.4, docs/adr/0022; studio.services.joints).

Joint (Assemble) opens FreeCAD's joint panel, which already works as Fusion's does: pick a spot on each part (a
face, an edge, a hole's center; the spot's frame shows as the pointer moves), and the second part comes to the
first, the spots against each other (Studio's: FreeCAD's could put one part inside the other; its Reverse still
turns it round); parts already lined up on a Revolute's, Cylindrical's or Slider's axis stay where they were built,
the panel's Offset saying how far apart the spots are (services.joints.as_built), whichever is chosen first, the kind
or the spots. A joint that can't be met (both parts grounded, the parts already joined, or fighting the
joints already there: services.joints.problem) says why in red, and OK asks Remove it (the default) or Keep it
(the user's try, 2026-12-01: every try was kept). Studio adds a row of Fusion's kinds at its top, each with its drawing, a sentence saying how the part
moves, and Show motion: the joint's motion played (FreeCAD's solver, joints.Drive), there and back, the part
back where it was. It plays once by itself when both spots are picked or the kind changes. FreeCAD's own list
keeps its other kinds (distance, angle, gears…), Fixed named Rigid. A screw's parts are brought together too
(FreeCAD does that for its other kinds), its pitch typed in the panel's Thread pitch. The joint is named by its
kind.

FreeCAD's panel needs its assembly "in edit" (FreeCAD's assembly mode); Studio has no modes to switch to, so the
tool puts it there while the panel is open and takes it out after.
"""

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets  # FreeCAD's PySide shim

from studio.services import assembly as assembly_service
from studio.services import icons
from studio.services import joints as service

HOW = {
    "Rigid": "held in place",
    "Revolute": "turns about the joint's axis",
    "Slider": "slides along the joint's axis",
    "Cylindrical": "turns about the axis and slides along it",
    "Ball": "turns any way about the spot",
    "Screw": "turns and slides together, by its thread's pitch",
}
NAMES = {freecad: kind for kind, freecad in service.KINDS.items()}  # FreeCAD's joint type: Fusion's name

_panel = None
_Panel = None
_views = None


# -- joints read back say nothing wrong ---------------------------------------------------------------------------


def quiet(obj):
    """A joint (FreeCAD's Joint proxy) read back without a view of FreeCAD's has its view's proxy put back to None;
    whether it had to.

    Studio's joints (snap, the library, a nut's clamp, gears and cams) are made in services, with no view of
    FreeCAD's. FreeCAD marks such a view 1 when the design is read back, and its joint then redraws through that at
    every solve: "'int' object has no attribute 'redrawJointPlacements'", in red (the user's clamp try, 2026-12-06).
    With None it draws nothing, as for a joint made in the session. Not FreeCAD's joint view: it draws each joint's
    frames in the 3D view, where they took the presses that drag parts (dragging broke at any screen scale)."""
    import JointObject  # FreeCAD's Assembly

    if not isinstance(getattr(obj, "Proxy", None), JointObject.Joint):
        return False
    vobj = getattr(obj, "ViewObject", None)
    if vobj is None or not isinstance(getattr(vobj, "Proxy", None), int):
        return False
    vobj.Proxy = None
    return True


def quiet_all(doc):
    return sum(quiet(obj) for obj in doc.Objects)


class _Quiet:
    """FreeCAD's document observer: a design's joints are put right once it is read, before any recompute, and after
    Ctrl+Z or redo. FreeCAD tells Python's observers nothing once a design is read; FreeCADGui's observer of view
    changes, which would catch the moment FreeCAD marks a view 1, isn't used: having one makes FreeCAD wrap views
    while they are being made, and the assembly's then lacked its own methods (FreeCAD's joint panel failed to
    open)."""

    def slotCreatedDocument(self, doc):
        from studio.shell import opened

        opened.when_read(doc.Name, _put_right)  # made, or being opened: FreeCAD has yet to read it

    def slotBeforeRecomputeDocument(self, doc):
        quiet_all(doc)
        try:
            service.watch(doc)  # its joints put right as they are recomputed, not in error first
        except Exception as e:  # noqa: BLE001 (the recompute goes on whatever a joint says)
            FreeCAD.Console.PrintWarning(f"Studio: {doc.Label}'s joints aren't watched: {e}\n")

    def slotRecomputedDocument(self, doc):
        """A part changed: its joints whose spots were lost named again where they were (engine batch 10: the
        tappet's Helix deleted, its slider left out of the solve). Once FreeCAD is done recomputing."""
        service.forget(doc)
        name = doc.Name
        QtCore.QTimer.singleShot(0, lambda: _mend(name))

    def slotUndoDocument(self, doc):
        self._after_undo(doc)

    def slotRedoDocument(self, doc):
        self._after_undo(doc)

    @staticmethod
    def _after_undo(doc):
        """Ctrl+Z or redo: FreeCAD's mark put back to none, and the joints named again from their elements (one a
        later feature had renamed inside wasn't put back: "Broken link")."""
        quiet_all(doc)
        try:
            service.relink(doc)
        except Exception as e:  # noqa: BLE001 (Ctrl+Z goes on whatever a joint says)
            FreeCAD.Console.PrintWarning(f"Studio: {doc.Label}'s joints couldn't be named again: {e}\n")


def _mend(name):
    doc = FreeCAD.listDocuments().get(name)
    if doc is None:
        return
    try:
        for joint in service.mend(doc):
            FreeCAD.Console.PrintLog(f"Studio: {joint.Label} named again where it was\n")
    except Exception as e:  # noqa: BLE001 (the design goes on whatever a joint says)
        FreeCAD.Console.PrintWarning(f"Studio: {doc.Label}'s joints couldn't be mended: {e}\n")


def _put_right(doc):
    """A design's joints once it is read: FreeCAD's mark put back to none, and those saved before 2026-12-05 named
    as FreeCAD's own are (polish #29)."""
    quiet_all(doc)
    service.migrate(doc)


def install_once():
    global _views
    if _views is None:
        _views = _Quiet()
        FreeCAD.addDocumentObserver(_views)
        for doc in FreeCAD.listDocuments().values():  # designs open before
            quiet_all(doc)
    return _views


def current_panel():
    return _panel


def can_join():
    doc = FreeCAD.ActiveDocument
    if doc is None or FreeCADGui.ActiveDocument is None or FreeCADGui.Control.activeDialog():
        return False
    return assembly_service.assembly_of(doc) is not None and len(assembly_service.parts(doc)) >= 2


def _in_edit(gui):
    edit = gui.getInEdit()
    return edit is not None and type(edit).__name__ == "ViewProviderAssembly"


def start():
    """Joint: the assembly in edit while the panel is open, the panel with Fusion's kinds."""
    global _panel
    doc = FreeCAD.ActiveDocument
    made = assembly_service.mark(assembly_service.assembly_of(doc))  # a design made before the mark
    gui = FreeCADGui.getDocument(doc.Name)
    entered = not _in_edit(gui)
    if entered:
        gui.setEdit(made)
    _panel = _panel_class()(made, entered)
    dialog = FreeCADGui.Control.showDialog(_panel)
    if dialog is not None:
        dialog.setAutoCloseOnTransactionChange(True)
        dialog.setAutoCloseOnDeletedDocument(True)
        dialog.setDocumentName(doc.Name)


def problem_question(reason):
    """What OK asks of a joint that can't be met: (the box, its Remove it and Keep it buttons). Removing is the
    default, and Esc."""
    box = QtWidgets.QMessageBox(FreeCADGui.getMainWindow())
    box.setIcon(QtWidgets.QMessageBox.Warning)
    box.setWindowTitle("Joint")
    box.setText(reason)
    box.setInformativeText("This joint can't be met. Remove it, or keep it anyway?")
    remove = box.addButton("Remove it", QtWidgets.QMessageBox.AcceptRole)
    keep = box.addButton("Keep it", QtWidgets.QMessageBox.RejectRole)
    box.setDefaultButton(remove)
    box.setEscapeButton(remove)
    return box, remove, keep


def keep_anyway(reason):
    """Whether the user keeps a joint that can't be met (the user's try, 2026-12-01: every try was kept)."""
    box, _remove, keep = problem_question(reason)
    box.exec_()
    kept = box.clickedButton() is keep
    box.deleteLater()
    return kept


def _panel_class():
    """FreeCAD's joint panel with Studio's row (made once: FreeCAD's Assembly loads on first use)."""
    global _Panel
    if _Panel is not None:
        return _Panel
    import JointObject  # FreeCAD's Assembly

    class Panel(JointObject.TaskAssemblyCreateJoint):
        def __init__(self, made, entered_edit):
            self._made, self._entered_edit = made, entered_edit
            self._drive, self._frame = None, 0
            self.kind_buttons, self.kind_label, self.motion_button = [], None, None  # the row: after FreeCAD's
            self.problem = None  # why the joint can't be met, said under the kind (services.joints.problem)
            self._built = None  # where the parts were before the second spot was picked (services.joints.as_built)
            self._timer = QtCore.QTimer()
            self._timer.timeout.connect(self._step)
            super().__init__(JointObject.JointTypes.index("Fixed"), subclass=True)
            combo = self.jForm.jointType
            for freecad, kind in NAMES.items():
                combo.setItemText(JointObject.JointTypes.index(freecad), kind)
            self.form.layout().insertWidget(0, self._row())
            self._sync()

        def _row(self):
            row = QtWidgets.QWidget()
            column = QtWidgets.QVBoxLayout(row)
            column.setContentsMargins(6, 6, 6, 6)
            buttons = QtWidgets.QHBoxLayout()
            buttons.setSpacing(4)
            self.kind_buttons = []
            for kind in service.KINDS:
                button = QtWidgets.QToolButton()
                button.setObjectName(f"joint{kind}")
                button.setCheckable(True)
                button.setAutoExclusive(True)
                button.setIcon(QtGui.QIcon(icons.icon_path(f"joint-{kind.lower()}")))
                button.setIconSize(QtCore.QSize(28, 28))
                button.setToolTip(f"{kind}: {HOW[kind]}")
                button.clicked.connect(lambda _checked=False, k=kind: self.choose(k))
                buttons.addWidget(button)
                self.kind_buttons.append(button)
            buttons.addStretch(1)
            column.addLayout(buttons)
            self.kind_label = QtWidgets.QLabel()
            self.kind_label.setWordWrap(True)
            column.addWidget(self.kind_label)
            self.problem = QtWidgets.QLabel()
            self.problem.setWordWrap(True)
            self.problem.setStyleSheet("color: #C0392B")
            self.problem.hide()
            column.addWidget(self.problem)
            self.motion_button = QtWidgets.QPushButton("Show motion")
            self.motion_button.setToolTip("Plays how the part moves on this joint, then puts it back")
            self.motion_button.clicked.connect(self.play)
            column.addWidget(self.motion_button, 0, QtCore.Qt.AlignLeft)
            return row

        def kind(self):
            return NAMES.get(self.jType, self.jType)

        def choose(self, kind):
            self.jForm.jointType.setCurrentIndex(JointObject.JointTypes.index(service.KINDS[kind]))

        def _sync(self):
            if self.kind_label is None:  # FreeCAD's panel taking the parts already picked, before the row
                return
            kind = self.kind()
            for button, name in zip(self.kind_buttons, service.KINDS):
                button.setChecked(name == kind)
            self.kind_label.setText(f"{kind}: {HOW[kind]}" if kind in HOW else kind)
            self.motion_button.setEnabled(len(self.refs) == 2 and service.preview_motion(kind, 1.0) is not None)

        def _snap_screw(self):
            """A screw's parts brought together, as FreeCAD does for its other kinds."""
            if self.jType == "Screw" and len(self.refs) == 2:
                self.joint.Proxy.preSolve(self.joint)
                JointObject.solveIfAllowed(self.assembly)

        def _check(self):
            """Why the joint can't be met, said in the panel; whether it can (services.joints.problem)."""
            reason = service.problem(self.joint) if len(self.refs) == 2 else None
            if self.problem is not None:
                self.problem.setText(reason or "")
                self.problem.setVisible(bool(reason))
            return reason is None

        # FreeCAD's panel
        def onJointTypeChanged(self, index):
            self.stop()
            super().onJointTypeChanged(index)
            self._keep_as_built()
            self._snap_screw()
            met = self._check()
            self._sync()
            if met:
                self.play()

        def _face_each_other(self):
            """The spots just picked against each other, the parts side by side (services.joints): once, when
            the second spot is picked, so Reverse after it is the user's to keep."""
            if service.face_each_other(self.joint):
                JointObject.solveIfAllowed(self.assembly)

        def _keep_as_built(self):
            """The parts back where they were built if the spots were lined up there (the kind moving along an
            axis); the Offset box then says how far apart the spots are. True if so."""
            if self._built is None or len(self.refs) != 2 or not service.as_built(self.joint, self._built):
                return False
            for n, ref in enumerate(self.refs):  # FreeCAD's list of them, given to the joint again later
                for kept in (self.joint.Reference1, self.joint.Reference2):
                    if kept[0] == ref[0] and kept[1][0] == ref[1][0]:
                        self.refs[n] = [kept[0], list(kept[1])]
            self.updateOffsetWidgets()
            return True

        def addSelection(self, doc_name, obj_name, sub_name, mousePos=None):
            self.stop()
            picked = len(self.refs)
            before = service.placements(self._made.Document) if picked == 1 else None
            super().addSelection(doc_name, obj_name, sub_name, mousePos)
            self._snap_screw()
            if picked == 1 and len(self.refs) == 2:
                self._built = before
                if not self._keep_as_built():
                    self._face_each_other()
            met = self._check()
            self._sync()
            if met:
                self.play()

        def removeSelection(self, doc_name, obj_name, sub_name, mousePos=None):
            self.stop()
            super().removeSelection(doc_name, obj_name, sub_name, mousePos)
            if len(self.refs) < 2:
                self._built = None
            self._check()
            self._sync()

        def accept(self):
            self.stop()
            if len(self.refs) == 2:
                reason = service.problem(self.joint)
                if reason and not keep_anyway(reason):
                    return self.reject()  # FreeCAD's: the joint's undo step dropped, the parts back
                self.joint.Label = self.kind()
            done = super().accept()
            if done:
                self._leave()
            return done

        def reject(self):
            self.stop()
            done = super().reject()
            self._leave()
            return done

        def deactivate(self):
            self.stop()
            super().deactivate()

        def _leave(self):
            """Out of FreeCAD's assembly mode, once FreeCAD has closed its joint's undo step (leaving the mode
            before it would end that step: a cancelled joint kept)."""
            global _panel
            _panel = None
            if self._entered_edit:
                gui = FreeCADGui.getDocument(self._made.Document.Name)
                if gui is not None and _in_edit(gui):
                    gui.resetEdit()

        def autoClosedOnDeletedDocument(self):
            global _panel
            self._timer.stop()
            self._drive = None  # its objects went with the design
            super().autoClosedOnDeletedDocument()
            _panel = None

        # Show motion
        def playing(self):
            return self._drive is not None

        def play(self):
            """The joint's motion, there and back, the part back where it was after."""
            self.stop()
            if self.kind_label is None:
                return
            motion = None
            if len(self.refs) == 2:
                part = self.getMovingPart(self.refs[1])
                reach = max(1.0, part.Shape.BoundBox.DiagonalLength / 4) if part is not None else 10.0
                motion = service.preview_motion(self.kind(), reach)
            if motion is None:
                return
            try:
                self._drive = service.Drive(self.joint, seconds=service.PREVIEW_SECONDS, **motion)
            except Exception as e:  # noqa: BLE001 (a joint the solver can't move: no preview, nothing else)
                FreeCAD.Console.PrintLog(f"Studio: no joint preview ({e})\n")
                self._drive = None
                return
            self._frame = 0
            self._timer.start(int(1000 * service.PREVIEW_SECONDS / max(1, len(self._drive))))

        def _step(self):
            if self._drive is None:
                self._timer.stop()
                return
            self._frame += 1
            if self._frame >= len(self._drive):
                self.stop()
                return
            try:
                self._drive.show(self._frame)
            except ReferenceError:  # the design closed under it
                self._timer.stop()
                self._drive = None

        def stop(self):
            self._timer.stop()
            if self._drive is not None:
                drive, self._drive = self._drive, None
                try:
                    drive.close()
                except ReferenceError:  # the design closed under it
                    pass

    _Panel = Panel
    return _Panel
