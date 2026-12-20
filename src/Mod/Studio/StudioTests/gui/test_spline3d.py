# SPDX-License-Identifier: LGPL-2.1-or-later
"""The 3D Spline tool in the app (PLAN 4.5, docs/adr/0017; studio.shell.spline3d), with the mouse going through
FreeCAD's 3D view (StudioGui's synthetic events): a 20 x 20 x 10 mm box, seen from the top. Clicks place points
on the box's top or in space beside it, at the last point's height; the spline is made once it has two; Finish
keeps it as one undo step, Cancel takes it back. Double-click edits one: a dot dragged moves its point, a click
on the curve puts a point between two, Delete takes the picked one out, its X, Y, Z typed move it. The view's
picking is off while the panel is open and back after."""

import os
import tempfile
import unittest
import uuid

import FreeCAD
import FreeCADGui
from pivy import coin  # noqa: F401  (FreeCAD hands out Coin nodes, the camera's, only once pivy is loaded)

import StudioGui
from StudioTests.gui.sketch_input import CUBE, TASKS, camera_still, settle
from studio.services import spline3d as spline_service
from studio.shell import spline3d

V = FreeCAD.Vector
HEIGHT = 100.0  # mm across the view's height
MIDDLE = (-5.0, 7.5)  # mm: the middle of where the tests click, on the part of the view the Tasks panel leaves
NEAR = 0.3  # mm: a pixel's worth and a little (100 mm over some 700 pixels)
POINTS = [V(-25, 0, 10), V(-15, 15, 10), V(-25, 25, 10)]


class SplineTool(unittest.TestCase):
    def setUp(self):
        self.doc = FreeCAD.newDocument("SplineTool" + uuid.uuid4().hex[:8])
        self.addCleanup(self.close)
        self.body = self.doc.addObject("PartDesign::Body", "Body")
        self.box = self.body.newObject("PartDesign::AdditiveBox", "Box")
        self.box.Length, self.box.Width, self.box.Height = 20, 20, 10
        self.doc.recompute()
        view = FreeCADGui.ActiveDocument.ActiveView
        view.setActiveObject("pdbody", self.body)
        view.setCameraType("Orthographic")
        view.viewTop()
        self.assertTrue(camera_still(view), "the camera kept moving after turning to the top")
        camera = view.getCameraNode()
        camera.height.setValue(HEIGHT)
        width, height = StudioGui.view_size()
        free_middle = (20 + width - TASKS) / 2
        center_x = MIDDLE[0] + (width / 2 - free_middle) * HEIGHT / height
        camera.position.setValue(center_x, MIDDLE[1], 200)
        self.assertTrue(camera_still(view), "the camera kept moving after zooming")

    def close(self):
        panel = spline3d.current_panel()
        if panel is not None:
            panel.reject()
            settle(200)
        if FreeCADGui.Control.activeDialog():
            FreeCADGui.Control.closeDialog()
            settle(200)
        FreeCAD.closeDocument(self.doc.Name)
        settle(50)

    # -- input ------------------------------------------------------------------------------------------

    def at(self, point):
        px, py = StudioGui.view_point(point.x, point.y, point.z)
        width, height = StudioGui.view_size()
        where = f"{point} is at pixel ({px:.0f}, {py:.0f}) of a {width} x {height} view"
        self.assertTrue(20 <= px <= width - 20 and 20 <= py <= height - 20, f"{where}: outside it")
        self.assertFalse(px > width - CUBE and py < CUBE, f"{where}: under the navigation cube")
        self.assertFalse(px > width - TASKS and py > CUBE, f"{where}: under the Tasks panel")
        return px, py

    def click(self, point):
        StudioGui.view_mouse("move", *self.at(point))
        settle()
        StudioGui.view_mouse("click", *self.at(point))
        settle(150)

    def drag(self, start, end, steps=6):
        (x0, y0), (x1, y1) = self.at(start), self.at(end)
        StudioGui.view_mouse("press", x0, y0)
        settle()
        for n in range(1, steps + 1):
            StudioGui.view_mouse("move", x0 + (x1 - x0) * n / steps, y0 + (y1 - y0) * n / steps)
            settle(30)
        StudioGui.view_mouse("release", x1, y1)
        settle(150)

    def tool(self):
        FreeCADGui.runCommand("Studio_Spline3D", 0)
        settle(300)
        panel = spline3d.current_panel()
        self.assertIsNotNone(panel, "no 3D Spline panel")
        return panel

    def edit(self, points=POINTS, closed=False):
        spline = spline_service.make(self.body, points, closed)
        self.doc.recompute()
        spline3d.SplineView(spline.ViewObject)
        FreeCADGui.ActiveDocument.setEdit(spline.Name, 0)
        settle(300)
        panel = spline3d.current_panel()
        self.assertIsNotNone(panel, "double-click didn't open the panel")
        return spline, panel

    def splines(self):
        return [o for o in self.doc.Objects if isinstance(getattr(o, "Proxy", None), spline_service.SplineFeature)]

    def assertNear(self, a, b, within=NEAR):
        self.assertLess(V(a).distanceToPoint(V(b)), within, f"{a} isn't {b}")

    # -- the tests ---------------------------------------------------------------------------------------

    def test_create_offers_it(self):
        self.assertTrue(FreeCADGui.Command.get("Studio_Spline3D").isActive())

    def test_clicks_place_points_on_the_model_and_in_space(self):
        panel = self.tool()
        self.click(V(10, 10, 10))  # the box's top
        self.assertEqual(self.splines(), [], "one point isn't a spline yet")
        self.assertEqual(panel.count.text(), "1")
        self.click(V(-20, 10, 10))  # beside it: in space, as high as the last point
        self.click(V(-20, -5, 10))
        (spline,) = self.splines()
        self.assertEqual(len(spline.Points), 3)
        for got, wanted in zip(spline.Points, [V(10, 10, 10), V(-20, 10, 10), V(-20, -5, 10)]):
            self.assertNear(got, wanted)
        self.assertAlmostEqual(spline.Points[0].z, 10, places=4, msg="on the box's top")
        self.assertTrue(spline.isValid(), spline.getStatusString())
        self.assertEqual(spline.getParentGeoFeatureGroup(), self.body)
        self.assertTrue(panel.accept())
        settle(200)
        self.assertIsNone(spline3d.current_panel())
        self.assertEqual(self.doc.UndoNames[:1], ["3D Spline"])
        self.doc.undo()
        self.doc.recompute()
        self.assertEqual(self.splines(), [], "one undo step takes it all away")

    def test_cancel_takes_a_new_one_away(self):
        panel = self.tool()
        self.click(V(10, 10, 10))
        self.click(V(-20, 10, 10))
        self.assertEqual(len(self.splines()), 1)
        panel.reject()
        settle(200)
        self.assertEqual(self.splines(), [])

    def test_a_dragged_dot_moves_its_point(self):
        spline, panel = self.edit()
        self.drag(POINTS[1], V(-5, 20, 10))
        self.assertNear(spline.Points[1], V(-5, 20, 10))
        self.assertAlmostEqual(spline.Points[1].z, 10, places=4, msg="at its depth")
        self.assertEqual(panel.picked_label.text(), "Point 2 of 3")
        self.assertTrue(spline.isValid(), spline.getStatusString())
        panel.reject()
        settle(200)
        self.assertEqual(list(spline.Points), POINTS, "Cancel puts it back")

    def test_a_dot_dragged_over_the_model_lands_on_it(self):
        spline, panel = self.edit([V(-25, 0, 30), V(-15, 15, 30), V(-25, 25, 30)])
        self.drag(V(-15, 15, 30), V(10, 10, 30))
        self.assertNear(spline.Points[1], V(10, 10, 10))
        self.assertAlmostEqual(spline.Points[1].z, 10, places=4, msg="on the box's top")

    def test_a_click_on_the_curve_puts_a_point_between_two(self):
        spline, panel = self.edit()
        curve = spline.Shape.Edges[0].Curve
        between = curve.value((curve.parameter(POINTS[0]) + curve.parameter(POINTS[1])) / 2)
        self.click(between)
        self.assertEqual(len(spline.Points), 4)
        self.assertNear(spline.Points[1], between)
        self.assertEqual(panel.picked_label.text(), "Point 2 of 4")

    def test_delete_takes_the_picked_point_out(self):
        spline, panel = self.edit(POINTS + [V(-35, 10, 10)])
        self.click(POINTS[1])  # picks it
        self.assertEqual(panel.picked_label.text(), "Point 2 of 4")
        StudioGui.type_keys("{Delete}")
        settle(150)
        self.assertEqual(list(spline.Points), [POINTS[0], POINTS[2], V(-35, 10, 10)])
        self.assertIn(self.box, self.doc.Objects, "nothing else deleted")
        panel.remove.click()
        settle(150)
        self.assertEqual(len(spline.Points), 2)
        panel.remove.click()
        settle(150)
        self.assertEqual(len(spline.Points), 2, "it keeps two")
        self.assertIn("at least 2 points", panel.problem.text())

    def test_typed_coordinates_move_the_picked_point(self):
        spline, panel = self.edit()
        self.click(POINTS[2])
        self.assertTrue(StudioGui.set_field("splineX", -30.0), "no X box")
        settle(150)
        self.assertNear(spline.Points[2], V(-30, 25, 10), within=1e-6)
        self.assertTrue(StudioGui.set_field("splineZ", 40.0), "no Z box")
        settle(150)
        self.assertNear(spline.Points[2], V(-30, 25, 40), within=1e-6)

    def test_a_click_in_x_then_a_number_typed_replaces_it(self):
        """A point clicked, then its X clicked and typed (engine batch 8: the exhaust's points): the number typed
        went in beside the one there, at the click, and the point went to -787 mm."""
        spline, panel = self.edit()
        self.click(POINTS[2])
        self.assertTrue(StudioGui.click_into("splineX"), "no X box")
        settle(300)
        StudioGui.type_keys("-30 mm")  # a bare number reads in the user's units
        settle(300)
        self.assertEqual(StudioGui.field_text("splineX"), "-30 mm", "what was typed, all of it")
        StudioGui.type_keys("{Tab}")
        settle(300)
        self.assertNear(spline.Points[2], V(-30, 25, 10), within=1e-6)

    def test_picking_is_off_while_open_and_back_after(self):
        self.edit()
        FreeCADGui.Selection.clearSelection()
        self.click(V(10, 10, 10))  # a point on the box, not the box picked
        self.assertEqual(FreeCADGui.Selection.getSelectionEx(), [])
        spline3d.current_panel().accept()
        settle(200)
        self.click(V(16, 3, 10))  # the box, away from the spline (which now ends at the point placed)
        self.assertEqual([s.Object for s in FreeCADGui.Selection.getSelectionEx()], [self.box])

    def test_reopened_its_icon_and_panel_come_back(self):
        spline, panel = self.edit()
        panel.accept()
        settle(200)
        path = os.path.join(tempfile.mkdtemp(), "Spline.FCStd")
        self.doc.saveAs(path)
        name = spline.Name
        FreeCAD.closeDocument(self.doc.Name)
        settle(100)
        self.doc = FreeCAD.openDocument(path)
        settle(300)
        reopened = self.doc.getObject(name)
        self.assertIsInstance(reopened.ViewObject.Proxy, spline3d.SplineView)
        FreeCADGui.ActiveDocument.setEdit(reopened.Name, 0)
        settle(300)
        self.assertIsNotNone(spline3d.current_panel())


if __name__ == "__main__":
    unittest.main()
