# SPDX-License-Identifier: LGPL-2.1-or-later
"""Snap together in the app (PLAN 5.9, docs/adr/0027; studio.shell.snap).

A loose pin dragged in the view (real mouse events, seen from the top) and let go near the plate's hole snaps
into it: a revolute joint, its own undo step after the drag's. Let go far from any, it is only moved. Snap
Together (Assemble) snaps the picked part to the nearest fitting point, however far.
"""

import unittest

import FreeCAD
import FreeCADGui

import StudioGui
from StudioTests.gui.sketch_input import camera_still, settle
from StudioTests.test_snap import _Snap
from studio.services import assembly, blocks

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
        self.assertEqual(self.doc.UndoCount, steps + 2, "the drag, then the snap")
        self.assertEqual(self.doc.UndoNames[0], "Snap Together")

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


if __name__ == "__main__":
    unittest.main()
