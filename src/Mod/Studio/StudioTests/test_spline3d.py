# SPDX-License-Identifier: LGPL-2.1-or-later
"""3D sketch splines (PLAN 4.5, docs/adr/0017): studio.services.spline3d.

A 3D Spline is a curve through points placed anywhere in space, in a Part Design body: smooth (cubic, C2: no
kinks, no jumps in how sharply it bends) and through every point exactly, in order. Moving a point, adding one
at either end, putting one on the curve or taking one out keeps it smooth and through the points. A closed
one is a smooth loop. Mistakes are named; Part Design's pipe can follow it.
"""

import math
import os
import tempfile
import unittest
import uuid

import FreeCAD
import Part

from studio.services import spline3d

V = FreeCAD.Vector
POINTS = [V(0, 0, 0), V(10, 5, 5), V(20, 0, 15), V(30, -5, 10)]


class _Body:
    def setUp(self):
        self.doc = FreeCAD.newDocument(f"Spline3D_{uuid.uuid4().hex[:8]}")
        self.body = self.doc.addObject("PartDesign::Body", "Body")
        self.addCleanup(lambda: FreeCAD.closeDocument(self.doc.Name))

    def spline(self, points=POINTS, closed=False):
        made = spline3d.make(self.body, points, closed)
        self.doc.recompute()
        self.assertTrue(made.isValid(), made.getStatusString())
        return made

    def assertThrough(self, spline, points):
        """The spline's one curve goes through `points`, in order, and is smooth."""
        self.assertEqual(len(spline.Shape.Edges), 1)
        curve = spline.Shape.Edges[0].Curve
        self.assertIsInstance(curve, Part.BSplineCurve)
        # cubic; through three points one quadratic piece does (no joins: smooth all along, CN)
        self.assertEqual(curve.Degree, 3 if len(points) > 3 else 2)
        self.assertIn(curve.Continuity, ("C2", "CN"))
        params = []
        for n, point in enumerate(points):
            on = spline.Shape.Edges[0].distToShape(Part.Vertex(point))[0]
            self.assertLess(on, 1e-7, f"point {n + 1} is {on} off the curve")
            params.append(curve.parameter(point))
        self.assertEqual(params, sorted(params), "the curve goes through the points in order")
        self.assertEqual(list(spline.Points), list(points))


class ThroughThePoints(_Body, unittest.TestCase):
    def test_the_curve_goes_through_every_point_smoothly(self):
        made = self.spline()
        self.assertThrough(made, POINTS)
        self.assertTrue(made.Shape.isValid())
        self.assertFalse(made.Shape.Edges[0].Curve.isClosed())

    def test_it_is_in_the_body_and_leaves_its_tip(self):
        pad = self.body.newObject("PartDesign::AdditiveBox", "Box")
        self.doc.recompute()
        made = self.spline()
        self.assertEqual(made.getParentGeoFeatureGroup(), self.body)
        self.assertEqual(self.body.Tip, pad)
        self.assertEqual(made.Label, "3D Spline")

    def test_its_points_are_the_bodys(self):
        self.body.Placement = FreeCAD.Placement(V(100, 0, 0), FreeCAD.Rotation(V(0, 0, 1), 90))
        made = self.spline()
        self.assertThrough(made, POINTS)  # its shape, in the body
        world = V(100, 0, 0) + FreeCAD.Rotation(V(0, 0, 1), 90).multVec(POINTS[1])
        self.assertLess(made.getGlobalPlacement().multVec(POINTS[1]).distanceToPoint(world), 1e-9)
        self.assertLess(spline3d.local(made, world).distanceToPoint(POINTS[1]), 1e-9)
        self.assertLess(spline3d.world(made, POINTS[1]).distanceToPoint(world), 1e-9)

    def test_two_points_make_a_line(self):
        made = self.spline([V(0, 0, 0), V(10, 0, 0)])
        self.assertAlmostEqual(made.Shape.Length, 10.0, places=9)

    def test_a_closed_one_is_a_smooth_loop(self):
        made = self.spline(closed=True)
        curve = made.Shape.Edges[0].Curve
        self.assertTrue(curve.isPeriodic())
        self.assertTrue(made.Shape.isClosed())
        for n, point in enumerate(POINTS):
            self.assertLess(made.Shape.Edges[0].distToShape(Part.Vertex(point))[0], 1e-7, f"point {n + 1}")
        start, end = curve.tangent(curve.FirstParameter)[0], curve.tangent(curve.LastParameter)[0]
        self.assertLess((start - end).Length, 1e-9, "smooth where it joins")
        made.Closed = False
        self.doc.recompute()
        self.assertFalse(made.Shape.isClosed())


class Edits(_Body, unittest.TestCase):
    def test_moving_a_point_keeps_a_smooth_curve_through_all_of_them(self):
        made = self.spline()
        spline3d.move(made, 2, V(20, 10, 25))
        self.doc.recompute()
        self.assertThrough(made, [POINTS[0], POINTS[1], V(20, 10, 25), POINTS[3]])

    def test_adding_points_extends_it_at_either_end(self):
        made = self.spline()
        length = made.Shape.Length
        spline3d.add(made, V(40, 0, 0))
        self.doc.recompute()
        self.assertThrough(made, POINTS + [V(40, 0, 0)])
        self.assertGreater(made.Shape.Length, length + 10)
        spline3d.add(made, V(-10, 0, -5), at_start=True)
        self.doc.recompute()
        self.assertThrough(made, [V(-10, 0, -5)] + POINTS + [V(40, 0, 0)])

    def test_a_point_put_on_the_curve_goes_between_its_neighbours(self):
        made = self.spline()
        edge = made.Shape.Edges[0]
        between = edge.Curve.value((edge.Curve.parameter(POINTS[1]) + edge.Curve.parameter(POINTS[2])) / 2)
        self.assertEqual(spline3d.insert_on_curve(made, between), 2)
        self.doc.recompute()
        self.assertThrough(made, POINTS[:2] + [between] + POINTS[2:])

    def test_on_a_loop_past_the_last_point_goes_before_the_first_again(self):
        made = self.spline(closed=True)
        curve = made.Shape.Edges[0].Curve
        closing = curve.value((curve.parameter(POINTS[3]) + curve.LastParameter) / 2)
        self.assertEqual(spline3d.insert_on_curve(made, closing), 4)
        self.doc.recompute()
        self.assertEqual(list(made.Points), POINTS + [closing])

    def test_taking_a_point_out(self):
        made = self.spline()
        spline3d.remove(made, 1)
        self.doc.recompute()
        self.assertThrough(made, [POINTS[0]] + POINTS[2:])

    def test_its_placement_moves_it(self):
        made = self.spline()
        made.Placement = FreeCAD.Placement(V(0, 0, 50), FreeCAD.Rotation())
        self.doc.recompute()
        self.assertLess(made.Shape.Edges[0].distToShape(Part.Vertex(POINTS[0] + V(0, 0, 50)))[0], 1e-7)


class Mistakes(_Body, unittest.TestCase):
    def test_too_few_points(self):
        with self.assertRaisesRegex(ValueError, "at least 2 points"):
            spline3d.make(self.body, [V(0, 0, 0)])
        with self.assertRaisesRegex(ValueError, "at least 3 points"):
            spline3d.make(self.body, POINTS[:2], closed=True)
        self.assertEqual([o for o in self.doc.Objects if o.TypeId == "Part::Part2DObjectPython"], [])
        made = self.spline(POINTS[:2])
        with self.assertRaisesRegex(ValueError, "at least 2 points"):
            spline3d.remove(made, 0)
        self.assertEqual(list(made.Points), POINTS[:2], "a refused edit changes nothing")

    def test_two_points_in_a_row_at_the_same_place(self):
        with self.assertRaisesRegex(ValueError, "Points 2 and 3 are at the same place"):
            spline3d.make(self.body, [POINTS[0], POINTS[1], POINTS[1], POINTS[2]])
        made = self.spline()
        with self.assertRaisesRegex(ValueError, "Points 3 and 4 are at the same place"):
            spline3d.move(made, 2, POINTS[3])
        self.assertEqual(list(made.Points), POINTS)
        with self.assertRaisesRegex(ValueError, "Points 4 and 5 are at the same place"):
            spline3d.add(made, POINTS[3])
        made.Closed = True  # in a loop, the last point and the first are neighbours
        with self.assertRaisesRegex(ValueError, "Points 5 and 1 are at the same place"):
            spline3d.add(made, POINTS[0])
        self.assertEqual(list(made.Points), POINTS)

    def test_set_some_other_way_the_feature_says_what_is_wrong(self):
        made = self.spline()
        made.Points = [POINTS[0], POINTS[0], POINTS[1]]
        self.doc.recompute()
        self.assertFalse(made.isValid())
        self.assertIn("Points 1 and 2 are at the same place", made.getStatusString())


class Kept(_Body, unittest.TestCase):
    def test_saved_and_reopened_it_can_still_be_changed(self):
        made = self.spline(closed=True)
        path = os.path.join(tempfile.mkdtemp(), "Spline.FCStd")
        self.doc.saveAs(path)
        name = made.Name
        FreeCAD.closeDocument(self.doc.Name)
        self.doc = FreeCAD.openDocument(path)
        made = self.doc.getObject(name)
        self.assertIsInstance(made.Proxy, spline3d.SplineFeature)
        self.assertTrue(made.Closed)
        spline3d.move(made, 0, V(0, 0, -10))
        self.doc.recompute()
        self.assertTrue(made.isValid(), made.getStatusString())
        self.assertLess(made.Shape.Edges[0].distToShape(Part.Vertex(V(0, 0, -10)))[0], 1e-7)

    def test_part_designs_pipe_follows_it(self):
        made = self.spline()
        curve = made.Shape.Edges[0].Curve
        section = self.body.newObject("Sketcher::SketchObject", "Section")
        section.Placement = FreeCAD.Placement(POINTS[0], FreeCAD.Rotation(V(0, 0, 1), curve.tangent(curve.FirstParameter)[0]))
        section.addGeometry(Part.Circle(V(0, 0, 0), V(0, 0, 1), 1.0))
        pipe = self.body.newObject("PartDesign::AdditivePipe", "Pipe")
        pipe.Profile = section
        pipe.Spine = (made, ["Edge1"])
        self.doc.recompute()
        self.assertTrue(pipe.isValid(), pipe.getStatusString())
        self.assertAlmostEqual(pipe.Shape.Volume, math.pi * made.Shape.Length, delta=1e-3 * pipe.Shape.Volume)
        before = pipe.Shape.Volume
        spline3d.move(made, 2, V(20, 0, 25))
        self.doc.recompute()
        self.assertTrue(pipe.isValid(), pipe.getStatusString())
        self.assertTrue(pipe.Shape.isValid())
        self.assertNotAlmostEqual(pipe.Shape.Volume, before, places=1)


if __name__ == "__main__":
    unittest.main()
