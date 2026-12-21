# SPDX-License-Identifier: LGPL-2.1-or-later
"""Snap together in the app (PLAN 5.9, docs/adr/0027; studio.shell.snap).

A loose pin dragged in the view (real mouse events, seen from the top) and let go near the plate's hole snaps
into it: a revolute joint, its own undo step after the drag's. Let go far from any, it is only moved. Snap
Together (Assemble) snaps the picked part to the nearest fitting point, however far.

After a snap a box pops up by the part (the user, 2026-12-04): Flush or Offset, Flip, Keep (Enter) or Undo (Esc);
the snap's undo step stays open until it is done, so it is counted once kept.
"""

import unittest

import FreeCAD
import FreeCADGui
from PySide import QtWidgets  # FreeCAD's PySide shim

import StudioGui
from StudioTests.gui.sketch_input import camera_still, settle
from StudioTests.test_snap import _Snap
from studio.services import assembly, blocks
from studio.shell import snap as shell

V = FreeCAD.Vector
COMMAND = "Studio_SnapTogether"


class SnapInTheApp(_Snap, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.made = assembly.assembly_of(self.doc)
        FreeCADGui.setActiveDocument(self.doc.Name)
        FreeCADGui.Selection.clearSelection()
        view = FreeCADGui.ActiveDocument.ActiveView
        view.setCameraType("Orthographic")
        view.viewTop()
        camera_still(view)
        camera = view.getCameraNode()
        camera.height.setValue(260)
        camera.position.setValue(60, 20, 300)
        camera_still(view)
        self.pin.Placement.Base = V(60, -30, 0)  # standing, off the plate's front
        self.doc.recompute()
        settle(100)

    def close(self):
        if shell.current_box() is not None:
            shell.current_box().undo()
        if FreeCADGui.Control.activeDialog():
            FreeCADGui.Control.closeDialog()
        FreeCADGui.Selection.clearSelection()
        super().close()
        settle(50)

    def drag(self, start, end, steps=8):
        x0, y0 = StudioGui.view_point(start.x, start.y, start.z)
        x1, y1 = StudioGui.view_point(end.x, end.y, end.z)
        StudioGui.view_mouse("press", x0, y0)
        settle()
        for n in range(1, steps + 1):
            StudioGui.view_mouse("move", x0 + (x1 - x0) * n / steps, y0 + (y1 - y0) * n / steps)
            settle(30)
        StudioGui.view_mouse("release", x1, y1)
        settle(400)

    def test_in_assemble_for_a_picked_part(self):
        from studio.viewmodels.tool_groups import MODEL

        self.assertIn(COMMAND, [tool.command for tool in dict(MODEL)["Assemble"]])
        self.assertFalse(FreeCADGui.Command.get(COMMAND).isActive(), "nothing picked")
        FreeCADGui.Selection.addSelection(self.pin)
        settle()
        self.assertTrue(FreeCADGui.Command.get(COMMAND).isActive())

    def test_a_pin_let_go_near_a_hole_snaps_in(self):
        steps = self.doc.UndoCount
        top = V(60, -30, 20)  # the pin's top, seen from above
        self.drag(top, V(12, 21, 20))  # let go 2 mm off the through hole (10, 20)
        joint = self.joint_between(self.pin, self.plate)
        self.assertIsNotNone(joint, "it snapped")
        self.assertEqual(joint.JointType, "Revolute")
        box = self.pin.Shape.BoundBox
        self.assertAlmostEqual(box.Center.x, 10, places=4)
        self.assertAlmostEqual(box.Center.y, 20, places=4)
        self.assertAlmostEqual(box.ZMax, 10, places=4, msg="flush with the top: in from the side it came from")
        shell.current_box().keep()
        settle()
        self.assertEqual(self.doc.UndoCount, steps + 2, "the drag, then the snap")
        self.assertEqual(self.doc.UndoNames[0], "Snap Together")

    def test_another_of_the_pin_let_go_near_a_hole_snaps_in(self):
        """Clone's copy of a part (engine batch 9: the exhaust tappet), a link to it, dragged to a hole: the copy
        snaps in, not the part it is another of."""
        copy = assembly.another(self.pin)
        copy.Placement.Base = V(100, -30, 0)
        self.doc.recompute()
        settle(100)
        self.drag(V(100, -30, 20), V(12, 21, 20))
        joint = self.joint_between(copy, self.plate)
        self.assertIsNotNone(joint, "the copy snapped")
        self.assertIsNone(self.joint_between(self.pin, self.plate), "the pin didn't")
        self.assertAlmostEqual(self.pin.Placement.Base.x, 60, places=4, msg="the pin where it was")

    def test_let_go_far_from_any_it_only_moves(self):
        self.drag(V(60, -30, 20), V(90, -40, 20))
        self.assertIsNone(self.joint_between(self.pin, self.plate))
        self.assertGreater(self.pin.Placement.Base.x, 70)

    def test_snap_together_however_far(self):
        FreeCADGui.Selection.addSelection(self.pin)
        settle()
        FreeCADGui.runCommand(COMMAND, 0)
        settle(200)
        joint = self.joint_between(self.pin, self.plate)
        self.assertIsNotNone(joint)
        nearest = min((p for p in blocks.found(self.pin)), key=lambda p: p.origin.z)
        self.assertLess(nearest.origin.z, 10.0001)

    # -- the box after a snap ----------------------------------------------------------------------------------

    def snapped(self):
        """The pin by the hole through the plate (10, 20), snapped with Snap Together: the box up."""
        self.pin.Placement.Base = V(13, 24, 0)
        self.doc.recompute()
        self.was = FreeCAD.Placement(self.pin.Placement)
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(self.pin)
        settle()
        FreeCADGui.runCommand(COMMAND, 0)
        settle(200)
        box = shell.current_box()
        self.assertIsNotNone(box, "the box pops up")
        self.assertTrue(box.isVisible())
        return box

    def test_the_box_pops_up_after_a_drag(self):
        steps = self.doc.UndoCount
        self.drag(V(60, -30, 20), V(12, 21, 20))
        box = shell.current_box()
        self.assertIsNotNone(box)
        self.assertIn("snapped into", box.findChild(QtWidgets.QLabel, "snapTitle").text())
        self.assertTrue(box.flush.isChecked(), "flush to start with")
        self.assertTrue(box.flip_button.isEnabled(), "the hole goes through")
        box.keep_button.click()
        settle()
        self.assertIsNone(shell.current_box())
        self.assertEqual(self.doc.UndoCount, steps + 2)

    def test_the_box_is_beside_the_part(self):
        """It pops up beside the two parts, not over them (the try-out's pictures, 2026-12-05: it covered the
        plate the pin went into)."""
        box = self.snapped()
        corner = box.mapToGlobal(box.rect().topLeft())
        mine = (corner.x(), corner.y(), corner.x() + box.width(), corner.y() + box.height())
        for part in (self.pin, self.plate):
            bound = part.Shape.BoundBox
            corners = [StudioGui.view_global(x, y, z) for x in (bound.XMin, bound.XMax)
                       for y in (bound.YMin, bound.YMax) for z in (bound.ZMin, bound.ZMax)]
            xs, ys = [c[0] for c in corners], [c[1] for c in corners]
            on_screen = (min(xs), min(ys), max(xs), max(ys))
            apart = (mine[0] >= on_screen[2] or mine[2] <= on_screen[0] or mine[1] >= on_screen[3]
                     or mine[3] <= on_screen[1])
            self.assertTrue(apart, f"the box {mine} over the {part.Label} {on_screen}")
        fx, fy, fw, fh = StudioGui.view_frame()
        self.assertTrue(fx <= mine[0] and mine[2] <= fx + fw and fy <= mine[1] and mine[3] <= fy + fh, "in the view")

    def test_offset(self):
        steps = self.doc.UndoCount
        box = self.snapped()
        box.offset.setChecked(True)
        box.distance.setProperty("rawValue", 3.0)
        settle()
        self.assertAlmostEqual(self.pin.Shape.BoundBox.ZMax, 13, places=4, msg="3 mm out of the top")
        box.flush.setChecked(True)
        settle()
        self.assertAlmostEqual(self.pin.Shape.BoundBox.ZMax, 10, places=4, msg="flush again")
        box.offset.setChecked(True)
        settle()
        box.keep()
        settle()
        self.assertEqual(self.doc.UndoCount, steps + 1, "one undo step, offset and all")
        self.assertIsNone(FreeCAD.getActiveTransaction(), "closed")
        self.assertAlmostEqual(self.pin.Shape.BoundBox.ZMax, 13, places=4)
        self.doc.undo()
        settle(200)
        self.assertIsNone(self.joint_between(self.pin, self.plate), "Ctrl+Z undoes the snap")

    def test_centered(self):
        """Engine batch 7 (POLISH #102): the wrist pin through both sides of the piston's skirt, in the middle."""
        box = self.snapped()
        self.assertTrue(box.centered.isEnabled(), "a hole through the plate")
        box.centered.setChecked(True)
        settle()
        bound = self.pin.Shape.BoundBox
        self.assertAlmostEqual(bound.ZMax, 15, places=4, msg="20 long, its middle in the plate's middle")
        self.assertAlmostEqual(bound.ZMin, -5, places=4)
        self.assertAlmostEqual(box.distance.property("rawValue"), 5, places=4, msg="the box says how far out")
        self.assertFalse(box.distance.isEnabled(), "worked out, not typed")
        box.flush.setChecked(True)
        settle()
        self.assertAlmostEqual(self.pin.Shape.BoundBox.ZMax, 10, places=4, msg="flush again")
        box.centered.setChecked(True)
        settle()
        box.keep()
        settle()
        self.assertAlmostEqual(self.pin.Shape.BoundBox.ZMax, 15, places=4, msg="kept in the middle")

    def start_a_joint(self):
        """The Joint tool, its first spot picked: a face of another part (FreeCAD's panel then undoes its last
        solve)."""
        from studio.shell import joints as joints_shell

        FreeCADGui.Selection.clearSelection()
        FreeCADGui.runCommand("Studio_Joint", 0)
        settle(100)
        panel = joints_shell.current_panel()
        self.assertIsNotNone(panel, "the Joint tool opened")
        self.addCleanup(lambda: joints_shell.current_panel() and joints_shell.current_panel().reject())
        rod = next(o for o in self.small.Group if o.TypeId == "PartDesign::AdditiveCylinder")
        middle = self.small.getSubObject(f"{rod.Name}.Face1").CenterOfMass
        FreeCADGui.Selection.addSelection(self.doc.Name, self.made.Name, f"{self.small.Name}.{rod.Name}.Face1",
                                          middle.x, middle.y, middle.z)
        settle(200)
        return panel

    def test_centered_stays_when_a_joint_is_started(self):
        """Engine batch 7, step 34 (POLISH #113): the wrist pin, centered and kept, jumped back flush with the piston's
        side (and turned over) at the first pick of the next joint, and the rod went after it."""
        box = self.snapped()
        box.centered.setChecked(True)
        settle()
        box.keep()
        settle()
        kept = FreeCAD.Placement(self.pin.Placement)
        self.assertAlmostEqual(self.pin.Shape.BoundBox.ZMax, 15, places=4)
        self.start_a_joint()
        self.assertTrue(self.pin.Placement.isSame(kept, 1e-6), f"where it was kept: {self.pin.Placement}")

    def test_a_snap_stays_when_a_joint_is_started(self):
        box = self.snapped()
        box.keep()
        settle()
        kept = FreeCAD.Placement(self.pin.Placement)
        self.start_a_joint()
        self.assertTrue(self.pin.Placement.isSame(kept, 1e-6), f"where it was kept: {self.pin.Placement}")

    def test_flipped_stays_when_a_joint_is_started(self):
        box = self.snapped()
        box.flip_button.click()
        settle()
        box.keep()
        settle()
        kept = FreeCAD.Placement(self.pin.Placement)
        self.assertAlmostEqual(self.pin.Shape.BoundBox.ZMin, 0, places=4, msg="in from below")
        self.start_a_joint()
        self.assertTrue(self.pin.Placement.isSame(kept, 1e-6), f"where it was kept: {self.pin.Placement}")

    def test_flip(self):
        box = self.snapped()
        box.flip_button.click()
        settle()
        bound = self.pin.Shape.BoundBox
        self.assertAlmostEqual(bound.ZMin, 0, places=4, msg="in from below, flush with the bottom")
        self.assertAlmostEqual(bound.Center.x, 10, places=4)
        box.keep()
        settle()
        self.assertIsNotNone(self.joint_between(self.pin, self.plate))

    def test_undo(self):
        steps = self.doc.UndoCount
        box = self.snapped()
        box.undo_button.click()
        settle(200)
        self.assertIsNone(shell.current_box())
        self.assertIsNone(self.joint_between(self.pin, self.plate))
        self.assertTrue(self.pin.Placement.isSame(self.was, 1e-6), "back where it was")
        self.assertIsNone(FreeCAD.getActiveTransaction(), "no undo step left open")
        self.assertEqual(self.doc.UndoCount, steps)

    def test_enter_keeps_and_esc_undoes(self):
        from PySide import QtCore, QtGui

        def press(widget, key):
            QtWidgets.QApplication.sendEvent(widget, QtGui.QKeyEvent(QtCore.QEvent.KeyPress, key,
                                                                     QtCore.Qt.NoModifier))

        box = self.snapped()
        press(box, QtCore.Qt.Key_Escape)
        settle(200)
        self.assertIsNone(self.joint_between(self.pin, self.plate), "Esc: undone")
        box = self.snapped()
        press(box, QtCore.Qt.Key_Return)
        settle(200)
        self.assertIsNone(shell.current_box())
        self.assertIsNotNone(self.joint_between(self.pin, self.plate), "Enter: kept")

    def test_ctrl_z_while_the_box_is_up(self):
        self.snapped()
        FreeCADGui.runCommand("Std_Undo", 0)
        settle(300)
        self.assertIsNone(shell.current_box(), "the box goes")
        self.assertIsNone(self.joint_between(self.pin, self.plate), "the snap undone")

    def test_another_tool_keeps_the_snap(self):
        self.snapped()
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(self.plate)
        settle()
        from studio.shell import app

        app.command_service().run("Studio_Explode")
        settle(200)
        self.assertIsNone(shell.current_box())
        self.assertIn("Snap Together", self.doc.UndoNames)


if __name__ == "__main__":
    unittest.main()
