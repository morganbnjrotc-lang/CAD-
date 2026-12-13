# SPDX-License-Identifier: LGPL-2.1-or-later
"""The Tasks panel floats at the right of the 3D view under the navigation cube, a bit wider than FreeCAD's
(PLAN 3.10), as tall as its task needs so all of it is in view (the user, engine batch 1: "the task bar should
automatically size so that everything is in view"), within the room under the cube; also after the window
changes size and while the task grows. It shows only while a task is open (no empty box over the model
between tasks). Measured on FreeCAD's panel through StudioGui (Python wrappers of FreeCAD's floating panels
make FreeCAD abort at exit, docs/BASELINE.md)."""

import FreeCADGui
from PySide import QtGui, QtWidgets  # FreeCAD's PySide shim

import StudioGui
from StudioTests.gui.sketch_input import settle
from StudioTests.gui.test_extrude import Extruding
from studio.services import tasks_panel


class _Growing:
    """A task of Studio's own (Python's widgets, which tests may hold): a box whose height the test sets."""

    def __init__(self, height):
        self.form = QtWidgets.QWidget()
        self.form.setWindowTitle("Growing")
        layout = QtWidgets.QVBoxLayout(self.form)
        self.box = QtWidgets.QWidget()
        self.box.setMinimumHeight(height)
        layout.addWidget(self.box)

    def getStandardButtons(self):
        return QtWidgets.QDialogButtonBox.Close

    def reject(self):
        FreeCADGui.Control.closeDialog()
        return True


class TasksPanelSize(Extruding):
    def pointer_away(self):
        """The real pointer off the panel: FreeCAD keeps a panel up while the pointer is on it (its overlays'
        timer, OverlayManager), so where the user had left the mouse decided whether the panel went."""
        screen = QtWidgets.QApplication.primaryScreen().geometry()
        QtGui.QCursor.setPos(screen.x() + 2, screen.y() + 2)
        settle(100)

    def open_pad(self):
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(self.sketch)
        FreeCADGui.runCommand("PartDesign_Pad", 0)
        settle(800)

    def open_shell(self):
        body = self.sketch.getParentGeoFeatureGroup()
        pad = body.newObject("PartDesign::Pad", "Pad")
        pad.Profile = self.sketch
        pad.Length = 25.4
        self.doc.recompute()
        faces = pad.Shape.Faces
        top = max(range(len(faces)), key=lambda i: faces[i].CenterOfMass.z)
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(self.doc.Name, pad.Name, f"Face{top + 1}")
        FreeCADGui.runCommand("PartDesign_Thickness", 0)
        settle(800)

    def room(self):
        """The panel's top (under the cube) and the room from there to the bottom of the 3D area."""
        area_height, cube = StudioGui.tasks_room()
        top = cube + tasks_panel.CUBE_GAP
        return top, area_height - top

    def settled(self, still_ms=600, timeout_ms=4000):
        """The panel's place and its task's fit once they stay the same for `still_ms`: FreeCAD slides the
        panel in (about 0.4 s, after holding still at the view's edge for a while), and Studio sizes it once
        its task has settled; slower on a busy machine."""
        last, same = None, 0
        for _ in range(timeout_ms // 100):
            settle(100)
            now = (StudioGui.tasks_panel_rect(), StudioGui.tasks_fit())
            same = same + 100 if now == last else 0
            last = now
            if same >= still_ms:
                break
        return last

    def assertAllInView(self, what):
        rect, fit = self.settled()
        self.assertIsNotNone(rect, f"{what}: the Tasks panel isn't showing")
        self.assertIsNotNone(fit, f"{what}: no task in the Tasks panel")
        needed, shown, hidden = fit
        top, room = self.room()
        self.assertEqual(rect[1], top, f"{what}: not right under the navigation cube ({rect}, task {fit})")
        if needed <= room:
            self.assertEqual(hidden, 0, f"{what}: {hidden} px of its task scrolled out of view")
            self.assertLessEqual(rect[3], max(needed, tasks_panel.FIT_MIN) + 2,
                                 f"{what}: the panel is {rect[3]} px tall, its task needs {needed}")
        else:
            self.assertEqual(rect[3], room, f"{what}: needs {needed} px, more than the room, but doesn't use it all")
        return rect

    def test_a_bit_wider_than_freecads(self):
        self.open_pad()
        rect = StudioGui.tasks_panel_rect()
        self.assertIsNotNone(rect, "the Tasks panel isn't showing")
        self.assertEqual(rect[2], tasks_panel.WIDTH)

    def test_typing_as_soon_as_a_task_opens_goes_into_it(self):
        # FreeCAD gives a task's first box the keys (Extrude's length). Sizing the panel to the task makes FreeCAD
        # take its panels out and put them back (OverlayManager's reload on a setting written), which lost them.
        self.open_pad()
        self.settled()
        focus = StudioGui.focus_widget()
        self.assertIsNotNone(focus, "no widget has the keys")
        self.assertIn("QuantitySpinBox", focus[0], f"the keys would go to {focus[0]}, not Extrude's length")
        StudioGui.type_keys("0.5{Return}")
        settle(800)
        self.assertFalse(FreeCADGui.Control.activeDialog(), "Return should finish")
        pad = next(o for o in self.doc.Objects if o.TypeId == "PartDesign::Pad")
        self.assertAlmostEqual(pad.Length.Value, 0.5 * 25.4, places=4)

    def test_extrude_shows_all_of_its_panel(self):
        self.open_pad()
        self.assertAllInView("Extrude")

    def test_shell_shows_all_of_its_panel(self):
        self.open_shell()
        self.assertAllInView("Shell")

    def test_a_sketch_shows_all_of_its_panel_or_uses_the_room(self):
        FreeCADGui.ActiveDocument.setEdit(self.sketch.Name)
        self.addCleanup(FreeCADGui.ActiveDocument.resetEdit)
        self.assertAllInView("A sketch")

    def test_grows_with_its_task(self):
        task = _Growing(80)
        FreeCADGui.Control.showDialog(task)
        before = self.assertAllInView("a short task")[3]
        task.box.setMinimumHeight(240)
        after = self.assertAllInView("the task, grown")[3]
        self.assertGreater(after, before)

    def test_follows_the_window(self):
        main = FreeCADGui.getMainWindow()
        maximized, size = main.isMaximized(), main.size()

        def restore():
            main.resize(size)
            if maximized:
                main.showMaximized()
            settle(600)

        self.addCleanup(restore)
        main.showNormal()
        main.resize(main.width(), main.height() - 150)
        settle(800)
        self.open_pad()
        self.assertAllInView("Extrude in a shorter window")

    def test_no_panel_while_no_task_is_open(self):
        self.pointer_away()
        settle(600)
        self.assertIsNone(StudioGui.tasks_panel_rect(), "an empty Tasks panel shows over the model")

    def test_shown_for_a_task_and_hidden_after_it(self):
        self.pointer_away()
        self.open_pad()
        self.assertIsNotNone(StudioGui.tasks_panel_rect())
        FreeCADGui.Control.activeTaskDialog().reject()
        for _ in range(20):  # FreeCAD slides the panel out: about half a second
            settle(100)
            if StudioGui.tasks_panel_rect() is None:
                break
        self.assertIsNone(StudioGui.tasks_panel_rect(), "the panel stays after its task")
