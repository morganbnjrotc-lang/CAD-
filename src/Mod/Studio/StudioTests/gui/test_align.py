# SPDX-License-Identifier: LGPL-2.1-or-later
"""Align in the app (POLISH #197, ADR 0043; studio.shell.align): two imported assemblies put together with real
clicks in the view, the spot under the pointer marked first."""

import unittest
import uuid

import FreeCAD
import FreeCADGui
import Part
import StudioGui
from pivy import coin  # noqa: F401  (FreeCAD hands out Coin nodes only once pivy is loaded)

from StudioTests.gui.sketch_input import camera_still, settle
from studio.services import align as service
from studio.shell import align as shell

V = FreeCAD.Vector


class AlignPanel(unittest.TestCase):
    """"Frame", a 100 x 80 x 5 plate, and "Motor", a 40 x 30 x 20 block beside it, 60 mm up; each a plain shape two
    parts deep, as a STEP assembly comes in."""

    def setUp(self):
        self.doc = FreeCAD.newDocument("AlignPanel" + uuid.uuid4().hex[:8])
        self.doc.UndoMode = 1
        self.addCleanup(self.close)
        self.motor = self.imported("Motor", Part.makeBox(40, 30, 20), V(130, 10, 60))
        self.frame = self.imported("Frame", Part.makeBox(100, 80, 5), V(0, 0, 0))
        self.doc.recompute()
        FreeCADGui.setActiveDocument(self.doc.Name)
        FreeCADGui.Selection.clearSelection()
        view = FreeCADGui.ActiveDocument.ActiveView
        view.setAnimationEnabled(False)
        view.setCameraType("Orthographic")
        view.viewIsometric()
        view.fitAll()
        view.getCameraNode().height.setValue(view.getCameraNode().height.getValue() * 1.8)  # clear of the panels
        self.assertTrue(camera_still(view))
        FreeCADGui.runCommand("Studio_Align")
        settle(200)
        self.panel = shell.current_panel()

    def imported(self, name, shape, at):
        top = self.doc.addObject("App::Part", name)
        solid = top.newObject("App::Part", name + "Inner").newObject("Part::Feature", name + "Solid")
        solid.Shape = shape
        top.Placement.Base = at
        return top

    def close(self):
        if shell.current_panel() is not None:
            shell.current_panel().reject()
        if FreeCADGui.Control.activeDialog():
            FreeCADGui.Control.closeDialog()
        settle(50)
        FreeCAD.closeDocument(self.doc.Name)
        settle(50)

    def click(self, point):
        at = StudioGui.view_point(*point)
        StudioGui.view_mouse("move", *at)
        settle(150)
        self.marked = "hover" in self.panel.marks.shown
        StudioGui.view_mouse("click", *at)
        settle(200)

    def top_of(self, name):
        root = self.doc.getObject(name)
        inner = root.Group[0]
        solid = inner.Group[0]
        n = next(n for n, f in enumerate(solid.Shape.Faces, 1) if f.normalAt(0, 0).z > 0.9)
        return service.spot(root, f"{inner.Name}.{solid.Name}.Face{n}")

    def test_two_clicks_put_it_there_and_the_panel_changes_it(self):
        self.assertIn("move", self.panel.what.text())
        self.assertFalse(self.panel.box.isVisible())
        self.click(self.top_of("Motor").point)
        self.assertTrue(self.marked, "the spot under the pointer isn't marked")
        self.assertIn("goes", self.panel.what.text())
        self.click(self.top_of("Frame").point)
        self.assertIsNotNone(self.panel.align, self.panel.note.text())
        self.assertEqual(self.panel.align.moving, self.motor)
        self.assertIn("Motor", self.panel.what.text())
        self.assertIn("Frame", self.panel.what.text())
        self.assertTrue(self.panel.box.isVisible())
        moved = self.top_of("Motor")
        self.assertLess((moved.point - V(50, 40, 5)).Length, 1e-6)
        self.assertLess((moved.direction - V(0, 0, -1)).Length, 1e-6)
        self.panel.flip_button.click()
        self.panel.gap.setProperty("rawValue", 25.4)
        self.panel.quarter.click()
        settle(50)
        moved = self.top_of("Motor")
        self.assertLess((moved.point - V(50, 40, 30.4)).Length, 1e-6)
        self.assertLess((moved.direction - V(0, 0, 1)).Length, 1e-6)
        self.assertAlmostEqual(float(self.panel.turn.property("rawValue")), 90)
        self.panel.accept()
        settle(50)
        self.assertIsNone(shell.current_panel())
        self.doc.undo()
        self.assertLess((self.motor.Placement.Base - V(130, 10, 60)).Length, 1e-9, "one step to undo")

    def test_align_another_keeps_the_first_and_cancel_puts_the_second_back(self):
        self.panel.take(self.motor, "MotorInner.MotorSolid.Face6")
        self.panel.take(self.frame, "FrameInner.FrameSolid.Face6")
        self.panel.another.click()
        settle(50)
        put = FreeCAD.Placement(self.motor.Placement)
        self.assertIn("move", self.panel.what.text())
        self.assertFalse(self.panel.flip_button.isChecked())
        self.panel.take(self.motor, "MotorInner.MotorSolid.Face1")
        self.panel.take(self.frame, "FrameInner.FrameSolid.Face1")
        self.assertFalse(self.motor.Placement.isSame(put, 1e-6))
        self.panel.reject()
        settle(50)
        self.assertTrue(self.motor.Placement.isSame(put, 1e-9))

    def test_both_clicks_on_one_thing_say_so_and_wait_for_the_other(self):
        self.panel.take(self.motor, "MotorInner.MotorSolid.Face6")
        self.panel.take(self.motor, "MotorInner.MotorSolid.Face5")
        self.assertIn("Both spots are on", self.panel.note.text())
        self.panel.take(self.frame, "FrameInner.FrameSolid.Face6")
        self.assertIsNotNone(self.panel.align)
        self.assertFalse(self.panel.note.isVisible())

    def test_the_marks_go_with_the_panel(self):
        root = FreeCADGui.ActiveDocument.ActiveView.getSceneGraph()

        def marks():
            return [n for n in range(root.getNumChildren()) if root.getChild(n).getName() == shell.MARKS]

        self.assertEqual(len(marks()), 1)
        self.panel.reject()
        settle(50)
        self.assertEqual(marks(), [])
