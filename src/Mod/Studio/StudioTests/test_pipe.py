# SPDX-License-Identifier: LGPL-2.1-or-later
"""A pipe along a path, like Fusion's (PLAN 4.6, docs/adr/0018): studio.services.pipe.

A section (circle, square or triangle), square to the path at its start, swept along a 3D Spline, a sketch or a
feature's edges in the same body, as a Part Design feature: a Pipe adds, a Pipe Cut cuts. Hollow makes a tube.
The volume is the section's area times the path's length (Pappus), its side's area the section's perimeter
times it. The pipe follows its path: a node edit updates it with a valid solid. Mistakes are named.

Along a 3D spline the tube is checked by its side's area and its surface's distance from the path: OCC's
volume of a swept B-spline surface can be off by 5e-4 (its integration; measured on a 5-point spline, while
the surface was within 3.4e-6 mm of the radius and its area within 4.6e-6, ADR 0018).
"""

import math
import os
import tempfile
import unittest
import uuid

import FreeCAD
import Part

from studio.services import pipe, spline3d

V = FreeCAD.Vector
POINTS = [V(0, 0, 0), V(10, 5, 5), V(20, 0, 15), V(30, -5, 10)]
EXACT = 1e-9  # relative: along a line, a line and an arc
SWEPT = 1e-5  # relative: along a 3D spline OCC approximates the swept surface (areas measured within 5e-6)
OFF = 1e-4  # mm: how far OCC's sweep may put the surface off the radius (BRepOffsetAPI_MakePipeShell's 3D tolerance)


class _Body:
    def setUp(self):
        self.doc = FreeCAD.newDocument(f"Pipe_{uuid.uuid4().hex[:8]}")
        self.body = self.doc.addObject("PartDesign::Body", "Body")
        self.addCleanup(lambda: FreeCAD.closeDocument(self.doc.Name))

    def spline(self, points=POINTS, closed=False):
        made = spline3d.make(self.body, points, closed)
        self.doc.recompute()
        return made

    def line_sketch(self, start=V(0, 0, 0), end=V(50, 0, 0), arc=False):
        """A sketch with a line from `start` to `end` (both at one height: the sketch is put there, since a
        sketch's geometry lies on its own plane)."""
        sketch = self.body.newObject("Sketcher::SketchObject", "Path")
        sketch.Placement = FreeCAD.Placement(V(0, 0, start.z), FreeCAD.Rotation())
        start, end = V(start.x, start.y, 0), V(end.x, end.y, 0)
        sketch.addGeometry(Part.LineSegment(start, end))
        if arc:  # a quarter circle of radius 10 going on from the line's end, tangent to it
            sketch.addGeometry(Part.ArcOfCircle(Part.Circle(end + V(0, 10, 0), V(0, 0, 1), 10), -math.pi / 2, 0))
        self.doc.recompute()
        return sketch

    def pipe(self, path, subs=(), **settings):
        made = pipe.make(self.body, path, subs, **settings)
        self.doc.recompute()
        self.assertTrue(made.isValid(), made.getStatusString())
        self.assertTrue(made.Shape.isValid())
        return made

    def assertVolume(self, feature, expected, within=EXACT):
        self.assertAlmostEqual(feature.Shape.Volume, expected, delta=within * expected)

    def assertTube(self, feature, path, radius, inner=None):
        """A round tube along `path`: its side's area 2 pi r L (both sides when hollow), and its outside at
        `radius` from the path all along."""
        shape, length = feature.AddSubShape, path.Shape.Length
        side = [f for f in shape.Faces if f.Surface.__class__.__name__ != "Plane"]
        expected = 2 * math.pi * (radius + (inner or 0)) * length
        self.assertAlmostEqual(sum(f.Area for f in side), expected, delta=SWEPT * expected)
        worst = 0.0
        for face in side:
            u0, u1, v0, v1 = face.ParameterRange
            for i in range(9):
                for j in range(5):
                    point = face.valueAt(u0 + (u1 - u0) * i / 8, v0 + (v1 - v0) * j / 4)
                    away = path.Shape.distToShape(Part.Vertex(point))[0]
                    worst = max(worst, min(abs(away - radius), abs(away - (inner or radius))))
        self.assertLess(worst, OFF, "the surface is off the radius")


class Sections(_Body, unittest.TestCase):
    def test_a_circle_along_a_line(self):
        made = self.pipe(self.line_sketch(), section="Circle", size=4)
        self.assertVolume(made, math.pi * 2 ** 2 * 50)
        self.assertEqual(made.Label, "Pipe")
        ends = sorted(round(f.CenterOfMass.x, 9) for f in made.Shape.Faces if f.Surface.__class__.__name__ == "Plane")
        self.assertEqual(ends, [0, 50], "flat ends, square to the path")

    def test_a_square_and_a_triangle(self):
        self.assertVolume(self.pipe(self.line_sketch(), section="Square", size=4), 16 * 50)
        triangle = self.pipe(self.line_sketch(V(0, 30, 0), V(50, 30, 0)), section="Triangle", size=4)
        expected = math.sqrt(3) / 4 * 16 * 50  # its own: the square pipe is in the body before it
        self.assertAlmostEqual(triangle.AddSubShape.Volume, expected, delta=1e-9 * expected)

    def test_hollow_is_a_tube(self):
        made = self.pipe(self.line_sketch(), section="Circle", size=4, hollow=True, wall=0.5)
        self.assertVolume(made, math.pi * (2 ** 2 - 1.5 ** 2) * 50)
        for x in (0.5, 25, 49.5):
            self.assertFalse(made.Shape.isInside(V(x, 0, 0), 1e-6, True), f"a bore through it, at x {x}")
            self.assertTrue(made.Shape.isInside(V(x, 0, 1.75), 1e-6, True), f"the wall, at x {x}")

    def test_a_square_tube_has_an_even_wall(self):
        made = self.pipe(self.line_sketch(), section="Square", size=4, hollow=True, wall=0.5)
        self.assertVolume(made, (16 - 9) * 50)

    def test_along_a_line_and_an_arc(self):
        path = self.line_sketch(arc=True)
        made = self.pipe(path, section="Circle", size=2)
        self.assertVolume(made, math.pi * (50 + math.pi * 10 / 2))
        self.assertEqual(len(made.Shape.Solids), 1)


class AlongASpline(_Body, unittest.TestCase):
    def test_along_a_3d_spline(self):
        path = self.spline()
        made = self.pipe(path, section="Circle", size=2)
        self.assertTube(made, path, 1)
        self.assertVolume(made, math.pi * path.Shape.Length, within=SWEPT)  # 4 points: measured 2e-7
        self.assertEqual(len(made.Shape.Solids), 1)

    def test_a_node_edit_updates_the_pipe_with_a_valid_solid(self):
        path = self.spline()
        made = self.pipe(path, section="Circle", size=2)
        for index, point in ((2, V(20, 10, 25)), (0, V(-5, 0, 0)), (3, V(30, -15, 10))):
            with self.subTest(point=index):
                spline3d.move(path, index, point)
                self.doc.recompute()
                self.assertTrue(made.isValid(), made.getStatusString())
                self.assertTrue(made.Shape.isValid())
                self.assertEqual(len(made.Shape.Solids), 1)
                self.assertTube(made, path, 1)
        spline3d.add(path, V(40, 0, 0))
        self.doc.recompute()
        self.assertTrue(made.isValid(), made.getStatusString())
        self.assertTube(made, path, 1)

    def test_around_a_closed_loop(self):
        path = self.spline([V(0, 0, 0), V(20, 0, 5), V(20, 20, 0), V(0, 20, -5)], closed=True)
        made = self.pipe(path, section="Circle", size=2)
        self.assertTube(made, path, 1)
        self.assertEqual([f for f in made.Shape.Faces if f.Surface.__class__.__name__ == "Plane"], [], "no ends")

    def test_a_square_section_along_a_spline(self):
        path = self.spline()
        made = self.pipe(path, section="Square", size=2, hollow=True, wall=0.25)
        side = sum(f.Area for f in made.AddSubShape.Faces if f.Surface.__class__.__name__ != "Plane")
        expected = (4 * 2 + 4 * 1.5) * path.Shape.Length  # the outside's and the inside's perimeters
        self.assertAlmostEqual(side, expected, delta=SWEPT * expected)


class WithThePart(_Body, unittest.TestCase):
    def box(self):
        box = self.body.newObject("PartDesign::AdditiveBox", "Box")
        box.Length, box.Width, box.Height = 40, 40, 20
        self.doc.recompute()
        return box

    def test_joined_to_the_part(self):
        box = self.box()
        made = self.pipe(self.line_sketch(V(20, 20, 10), V(70, 20, 10)), size=4)
        self.assertEqual(len(made.Shape.Solids), 1)
        self.assertVolume(made, box.Shape.Volume + math.pi * 4 * 30)  # half of it outside the box
        self.assertEqual(self.body.Tip, made)

    def test_a_cable_beside_the_part_may_stand_apart(self):
        box = self.box()
        made = self.pipe(self.line_sketch(V(0, 60, 10), V(40, 60, 10)), size=4)
        self.assertEqual(len(made.Shape.Solids), 2)
        self.assertVolume(made, box.Shape.Volume + math.pi * 4 * 40)

    def test_a_cut_is_a_channel(self):
        box = self.box()
        made = self.pipe(self.line_sketch(V(-10, 20, 20), V(50, 20, 20)), size=4, cut=True)
        self.assertEqual(made.Label, "Pipe Cut")
        self.assertVolume(made, box.Shape.Volume - math.pi * 4 * 40 / 2, within=1e-9)  # half sunk in the top

    def test_add_and_cut_swap_in_place(self):
        self.box()
        made = self.pipe(self.line_sketch(V(-10, 20, 20), V(50, 20, 20)), size=4)
        after = self.body.newObject("PartDesign::AdditiveCylinder", "After")
        self.doc.recompute()
        cut = pipe.set_cut(made, True)
        self.doc.recompute()
        self.assertEqual(cut.TypeId, pipe.CUT)
        self.assertEqual(self.body.Group.index(cut) + 1, self.body.Group.index(after), "in its place")
        self.assertEqual(after.BaseFeature, cut)

    def test_along_a_features_edge(self):
        box = self.box()
        top_edges = [f"Edge{n}" for n, e in enumerate(box.Shape.Edges, 1)
                     if abs(e.Vertexes[0].Point.z - 20) < 1e-9 and abs(e.Vertexes[1].Point.z - 20) < 1e-9
                     and abs(e.Vertexes[0].Point.y - e.Vertexes[1].Point.y) < 1e-9 and e.Vertexes[0].Point.y < 1e-9]
        self.assertEqual(len(top_edges), 1)
        made = self.pipe(box, top_edges, size=4)
        self.assertVolume(made, box.Shape.Volume + math.pi * 4 * 40 * 3 / 4, within=1e-6)  # a quarter inside


class Mistakes(_Body, unittest.TestCase):
    def assertProblem(self, made, words):
        self.doc.recompute()
        self.assertFalse(made.isValid())
        self.assertIn(words, made.getStatusString())

    def test_a_size_of_nothing(self):
        with self.assertRaisesRegex(ValueError, "size"):
            pipe.make(self.body, self.line_sketch(), size=0)

    def test_a_wall_as_thick_as_the_pipe(self):
        with self.assertRaisesRegex(ValueError, "nothing is left inside"):
            pipe.make(self.body, self.line_sketch(), size=4, hollow=True, wall=2)
        made = self.pipe(self.line_sketch(V(0, 30, 0), V(50, 30, 0)), size=4, hollow=True, wall=1)
        made.Wall = 3
        self.assertProblem(made, "nothing is left inside")

    def test_thicker_than_the_tightest_bend(self):
        path = self.line_sketch(arc=True)  # the arc's radius is 10
        made = pipe.make(self.body, path, size=24)
        self.assertProblem(made, "tightest bend")
        self.assertIn("10", made.getStatusString())
        made.Size = 18
        self.doc.recompute()
        self.assertTrue(made.isValid(), made.getStatusString())

    def test_edges_that_dont_join_up(self):
        sketch = self.line_sketch()
        sketch.addGeometry(Part.LineSegment(V(0, 10, 0), V(50, 10, 0)))
        self.doc.recompute()
        with self.assertRaisesRegex(ValueError, "don't join up"):
            pipe.make(self.body, sketch, size=2)
        made = self.pipe(self.line_sketch(V(0, 30, 0), V(50, 30, 0)), size=2)
        made.Path[0].addGeometry(Part.LineSegment(V(0, 40, 0), V(50, 40, 0)))  # the path broken after
        self.assertProblem(made, "don't join up")

    def test_a_path_in_another_body(self):
        other = self.doc.addObject("PartDesign::Body", "Other")
        sketch = other.newObject("Sketcher::SketchObject", "Elsewhere")
        sketch.addGeometry(Part.LineSegment(V(0, 0, 0), V(10, 0, 0)))
        self.doc.recompute()
        with self.assertRaisesRegex(ValueError, "same body"):
            pipe.make(self.body, sketch, size=2)


class Kept(_Body, unittest.TestCase):
    def test_saved_and_reopened_it_still_follows_its_path(self):
        path = self.spline()
        made = self.pipe(path, size=2, hollow=True, wall=0.5)
        file = os.path.join(tempfile.mkdtemp(), "Pipe.FCStd")
        self.doc.saveAs(file)
        names = made.Name, path.Name
        FreeCAD.closeDocument(self.doc.Name)
        self.doc = FreeCAD.openDocument(file)
        made, path = (self.doc.getObject(n) for n in names)
        self.assertIsInstance(made.Proxy, pipe.PipeFeature)
        self.assertEqual((made.Section, made.Size.Value, made.Hollow, made.Wall.Value), ("Circle", 2.0, True, 0.5))
        spline3d.move(path, 1, V(10, 10, 5))
        self.doc.recompute()
        self.assertTrue(made.isValid(), made.getStatusString())
        self.assertTube(made, path, 1, inner=0.5)


if __name__ == "__main__":
    unittest.main()
