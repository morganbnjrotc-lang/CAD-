# SPDX-License-Identifier: LGPL-2.1-or-later
"""Snapping onto geometry already in the sketch (PLAN 3.15; the user, 2026-11-19: "some snaps would be much
appreciated to help placing geometry on pre-existing geometry"). Added to FreeCAD's sketcher: where two curves
cross, a circle's quadrants, a circle's center offered from hovering its edge, an easier middle of a line.
A point snaps within about 12 pixels and keeps to what it snapped onto (constraints).
"""

import FreeCAD
import Part

from StudioTests.gui.sketch_input import INCH, SketchInput, settle


class _Snapping(SketchInput):
    def start_of(self, geo_id):
        point = self.sketch.getPoint(geo_id, 1)
        return point.x / INCH, point.y / INCH

    def assertAt(self, got, wanted):
        for g, w in zip(got, wanted):
            self.assertAlmostEqual(g, w, places=6, msg=f"{got} != {wanted}: didn't snap")

    def held(self, geo_id, pos=1):
        """(type, other geometry, its position) of the constraints holding a point of `geo_id`."""
        held = []
        for c in self.sketch.Constraints:
            if c.First == geo_id and c.FirstPos == pos:
                held.append((c.Type, c.Second, c.SecondPos))
            elif c.Second == geo_id and c.SecondPos == pos:
                held.append((c.Type, c.First, c.FirstPos))
            elif c.Third == geo_id and c.ThirdPos == pos:  # Symmetric: the middle of First and Second
                held.append((c.Type, c.First, 0))
        return sorted(held)


class Snaps(_Snapping):
    def circle(self):
        """A circle at (1, 1), 1 in across its radius, made directly: the pointer hasn't been on it (the
        circle tool leaves the pointer on the edge it drew)."""
        self.sketch.addGeometry(Part.Circle(FreeCAD.Vector(INCH, INCH, 0), FreeCAD.Vector(0, 0, 1), INCH))
        self.doc.recompute()
        settle(100)
        return 1, 1, 1

    def test_where_two_lines_cross(self):
        self.line((0, 0), (3, 3))  # they cross at about (1, 1), away from either's middle
        self.line((0, 2), (2.5, -0.5))
        self.tool("Sketcher_CreateLine")
        self.click(1.05, 1.05)  # on the first line, near where they cross
        self.click(3, 1.5)
        self.finish()
        (a, b), (c, d) = [((g.StartPoint.x / INCH, g.StartPoint.y / INCH), (g.EndPoint.x / INCH, g.EndPoint.y / INCH))
                          for g in self.sketch.Geometry[:2]]
        # where the two lines, as drawn, cross
        u, v = (b[0] - a[0], b[1] - a[1]), (d[0] - c[0], d[1] - c[1])
        t = ((c[0] - a[0]) * v[1] - (c[1] - a[1]) * v[0]) / (u[0] * v[1] - u[1] * v[0])
        self.assertAt(self.start_of(2), (a[0] + t * u[0], a[1] + t * u[1]))
        self.assertEqual(self.held(2), [("PointOnObject", 0, 0), ("PointOnObject", 1, 0)])

    def test_a_circles_quadrant(self):
        x, y, r = self.circle()
        self.tool("Sketcher_CreateLine")
        self.click(0.9128, 1.9962)  # on the circle, a few pixels left of its top
        self.click(3, 2.5)
        self.finish()
        self.assertAt(self.start_of(1), (x, y + r))

    # Near the center, beyond FreeCAD's own pick of its dot (about 8 pixels; this is 14 or more at the
    # tests' zoom) and within the center snap (about 24 pixels).
    NEAR_CENTER = (1.13, 1.12)

    def test_the_center_after_hovering_the_edge(self):
        # The center dot is small; hovering the edge offers it from farther.
        x, y, _ = self.circle()
        self.tool("Sketcher_CreateLine")
        self.move(2, 1)  # on the edge
        self.click(*self.NEAR_CENTER)
        self.click(3, 2.5)
        self.finish()
        self.assertAt(self.start_of(1), (x, y))
        self.assertEqual(self.held(1), [("Coincident", 0, 3)])

    def test_the_center_stays_put_without_hovering_the_edge(self):
        x, y, _ = self.circle()
        self.tool("Sketcher_CreateLine")
        self.click(*self.NEAR_CENTER)
        self.click(3, 2.5)
        self.finish()
        start = self.start_of(1)
        self.assertGreater(abs(start[0] - x) + abs(start[1] - y), 0.05, start)

    def test_the_middle_of_a_short_line_is_easier_to_catch(self):
        # FreeCAD caught the middle within 5 % of the length: 0.05 in on this 1 in line.
        self.line((0, 0), (1, 0))
        self.tool("Sketcher_CreateLine")
        self.click(0.58, 0)
        self.click(0.5, 2)
        self.finish()
        line = self.sketch.Geometry[0]
        middle = ((line.StartPoint.x + line.EndPoint.x) / 2 / INCH, (line.StartPoint.y + line.EndPoint.y) / 2 / INCH)
        self.assertAt(self.start_of(1), middle)
        self.assertIn("Symmetric", [t for t, _, _ in self.held(1)])


class SquareSnap(SketchInput):
    """A line snaps level, plumb, square or parallel to the line it starts from when the pointer is within 5° of it
    (FreeCAD: 2°). The user's top line, pointed about 3° off level from the end of a plumb line, came out slanted
    with nothing to say so (engine batch 1: "the perpendicular snap did not happen")."""

    def constraints(self, geo_id):
        return sorted(c.Type for c in self.sketch.Constraints
                      if geo_id in (c.First, c.Second) and c.Type not in ("Coincident",))

    def draw(self, start, angle_deg, length=2.0):
        import math

        end = (start[0] + length * math.cos(math.radians(angle_deg)), start[1] + length * math.sin(math.radians(angle_deg)))
        self.tool("Sketcher_CreateLine")
        self.click(*start)
        self.click(*end)
        self.finish()
        line = self.sketch.Geometry[-1]
        return math.degrees(math.atan2(line.EndPoint.y - line.StartPoint.y, line.EndPoint.x - line.StartPoint.x))

    def test_four_degrees_off_level_snaps_level(self):
        self.assertAlmostEqual(self.draw((0, 0), 4.0), 0.0, places=6)
        self.assertEqual(self.constraints(0), ["Horizontal"])

    def test_four_degrees_off_plumb_snaps_plumb(self):
        self.assertAlmostEqual(self.draw((0, 0), 94.0), 90.0, places=6)
        self.assertEqual(self.constraints(0), ["Vertical"])

    def test_from_the_end_of_a_plumb_line_three_degrees_off_square(self):
        self.line((0, 0), (0, 1.25))  # the crankcase's left side
        self.assertAlmostEqual(self.draw((0, 1.25), 3.0), 0.0, places=6)  # the top
        self.assertEqual(self.constraints(1), ["Horizontal"])

    def test_square_to_a_slanted_line(self):
        import math

        self.line((0, 0), (2, 1))  # about 26.57°: its end is where the click landed, to the pixel
        first = self.sketch.Geometry[0]
        square = math.degrees(math.atan2(first.EndPoint.y - first.StartPoint.y, first.EndPoint.x - first.StartPoint.x)) + 90
        self.assertAlmostEqual(self.draw((2, 1), square + 4.0, length=1.5), square, places=6)
        self.assertEqual(self.constraints(1), ["Perpendicular"])

    def test_ten_degrees_off_stays_as_drawn(self):
        self.assertAlmostEqual(self.draw((0, 0), 10.0), 10.0, delta=0.5)
        self.assertEqual(self.constraints(0), [])


class SnapSeen(_Snapping):
    """The user, 2026-12-28: "the 90 degree snap needs to be more visually obvious and have the line move to the
    position" (POLISH #198): the line being drawn goes level, plumb or square before the click, a green line along
    it and a square corner's mark where it is square to the line it starts from."""

    def preview(self):
        """The end of the line as it shows while drawn, in inches."""
        from pivy import coin

        x, y, _ = coin.SoNode.getByName("EditCurvesCoordinate").point.getValues()[-1].getValue()
        return x / INCH, y / INCH

    def guides(self):
        """The guide lines shown active: [((x, y), (x, y))] in inches."""
        from pivy import coin

        points = [p.getValue() for p in coin.SoNode.getByName("ParallelPerpendicularHintCoordinate").point.getValues()]
        colors = [tuple(c.getValue()) for c in
                  coin.SoNode.getByName("ParallelPerpendicularHintMaterials").diffuseColor.getValues()]
        lines = [tuple((x / INCH, y / INCH) for x, y, _ in points[i:i + 2]) for i in range(0, len(points) - 1, 2)]
        return [line for line, color in zip(lines, colors) if color == (0.0, 1.0, 0.0)]

    def mark(self):
        """The square corner's mark shown: its points, in inches."""
        from pivy import coin

        points = coin.SoNode.getByName("SquareMarkCoordinate").point.getValues()
        return [(x / INCH, y / INCH) for x, y, _ in (p.getValue() for p in points)]

    def test_the_line_goes_level_before_the_click(self):
        self.tool("Sketcher_CreateLine")
        self.click(0.2, 1)
        self.move(1.5, 1)
        start = self.preview()
        self.move(2.2, 1.1)
        self.assertAlmostEqual(self.preview()[1], start[1], places=4)
        self.assertAlmostEqual(self.preview()[0], 2.2, delta=0.02)
        self.assertEqual(len(self.guides()), 1, "a line along it")
        self.assertEqual(self.mark(), [], "no corner to mark")
        self.move(2.2, 1.6)
        self.assertAlmostEqual(self.preview()[1], 1.6, delta=0.02)
        self.assertEqual(self.guides(), [])

    def test_a_square_corner_is_marked(self):
        self.line((0.3, 0.2), (0.3, 1.5))
        corner = self.sketch.getPoint(0, 2).x / INCH, self.sketch.getPoint(0, 2).y / INCH
        self.tool("Sketcher_CreateLine")
        self.click(0.3, 1.5)
        self.move(2.3, 1.58)
        self.assertAlmostEqual(self.preview()[1], corner[1], places=4)
        self.assertEqual(len(self.guides()), 1, "the line along it")
        mark = self.mark()
        self.assertEqual(len(mark), 3, "the mark's two sides")
        for x, y in mark:
            self.assertTrue(corner[0] - 1e-4 <= x < corner[0] + 0.4, mark)  # inside the corner
            self.assertTrue(corner[1] - 0.4 < y <= corner[1] + 1e-4, mark)
        self.move(2.3, 2.6)
        self.assertEqual(self.mark(), [], "no longer square")

    def test_square_to_a_slanted_line_is_marked(self):
        self.line((0, 0), (2, 1))
        self.tool("Sketcher_CreateLine")
        self.click(2, 1)
        self.move(1.38, 2.3)
        self.assertEqual(len(self.guides()), 1)
        self.assertEqual(len(self.mark()), 3)

    def test_ending_on_a_line_it_stops_where_it_crosses(self):
        self.line((1.7, 0.5), (3.2, 2.5))
        a, b = self.sketch.Geometry[0].StartPoint / INCH, self.sketch.Geometry[0].EndPoint / INCH
        self.tool("Sketcher_CreateLine")
        self.click(0.2, 1)
        self.move(1, 1)
        y = self.preview()[1]
        self.move(1.7 + 1.5 * 0.27, 0.5 + 2 * 0.27)  # on the line, 1.04 up, away from its middle
        x = a.x + (y - a.y) * (b.x - a.x) / (b.y - a.y)
        self.assertAlmostEqual(self.preview()[0], x, places=4)
        self.assertAlmostEqual(self.preview()[1], y, places=4)

    def test_a_point_it_ends_on_stays_put(self):
        """Its end put on another line's end 2 degrees off level: joined there, that line not pulled level with it."""
        self.line((2.5, 1.1), (3, 2.2))
        there = self.start_of(0)
        self.tool("Sketcher_CreateLine")
        self.click(0.2, 1)
        self.click(2.5, 1.1)
        self.finish()
        self.assertAt(self.start_of(0), there)
        self.assertEqual([c.Type for c in self.sketch.Constraints], ["Coincident"])


class LinedUp(_Snapping):
    """In line with a point hovered, as in Fusion (engine batch 11, the user: "the ability to hover over a point or
    snap point and move away in a line, allowing you to place geometry in reference to that point"; core, POLISH
    #187): rest the pointer on a point, move away level or plumb with it, and the new point snaps in line, a dashed
    line showing it, and is held so. Two points rested on: where their lines cross too. Forgotten at the next click."""

    REST = 400  # ms on a point, longer than a pointer passing over it

    def setUp(self):
        super().setUp()
        self.line((0, 0), (1, 0.5))
        self.end = self.sketch.getPoint(0, 2).x / INCH, self.sketch.getPoint(0, 2).y / INCH

    def rest_on(self, x, y):
        self.move(x, y)
        settle(self.REST)

    def dashes(self):
        """How many points the dashed line in view goes through."""
        from pivy import coin

        return coin.SoNode.getByName("LineExtensionAutoConstraintHintLineSet").numVertices[0]

    def start_a_line(self, x, y):
        self.click(x, y)
        self.click(3, 2.5)
        self.finish()

    def test_level_with_a_point(self):
        self.tool("Sketcher_CreateLine")
        self.rest_on(*self.end)
        self.move(2, 0.53)
        self.assertEqual(self.dashes(), 2, "a dashed line from the point")
        self.start_a_line(2, 0.53)
        self.assertAlmostEqual(self.start_of(1)[1], self.end[1], places=6)
        self.assertAlmostEqual(self.start_of(1)[0], 2, delta=0.02)
        self.assertEqual(self.held(1), [("Horizontal", 0, 2)])

    def test_plumb_with_a_point(self):
        self.tool("Sketcher_CreateLine")
        self.rest_on(*self.end)
        self.start_a_line(0.97, 1.7)
        self.assertAlmostEqual(self.start_of(1)[0], self.end[0], places=6)
        self.assertAlmostEqual(self.start_of(1)[1], 1.7, delta=0.02)
        self.assertEqual(self.held(1), [("Vertical", 0, 2)])

    def test_where_two_points_lines_cross(self):
        self.line((2, 2.2), (2.5, 1.5))
        other = self.sketch.getPoint(1, 2).y / INCH
        self.tool("Sketcher_CreateLine")
        self.rest_on(*self.end)
        self.rest_on(2.5, 1.5)
        self.move(1.03, 1.47)
        self.assertEqual(self.dashes(), 3, "from one point to the crossing to the other")
        self.start_a_line(1.03, 1.47)
        self.assertAt(self.start_of(2), (self.end[0], other))
        self.assertEqual(self.held(2), [("Horizontal", 1, 2), ("Vertical", 0, 2)])

    def test_plumb_with_the_middle_of_a_line(self):
        self.tool("Sketcher_CreateLine")
        self.rest_on(0.5, 0.25)
        self.start_a_line(0.53, 1.7)
        self.assertAlmostEqual(self.start_of(1)[0], self.end[0] / 2, delta=0.001)

    def test_a_splines_point(self):
        self.tool("Sketcher_CreateBSplineByInterpolation")
        self.click(1.5, 1.8)
        self.rest_on(*self.end)
        self.click(2.2, 0.53)
        self.click(3, 1.8)
        self.finish()
        self.finish()
        held = [c for c in self.sketch.Constraints if c.Type == "Horizontal" and (c.Second, c.SecondPos) == (0, 2)]
        self.assertEqual(len(held), 1, [(c.Type, c.First, c.FirstPos, c.Second, c.SecondPos)
                                        for c in self.sketch.Constraints])
        point = self.sketch.getPoint(held[0].First, held[0].FirstPos)
        self.assertAlmostEqual(point.x / INCH, 2.2, delta=0.02)
        self.assertAlmostEqual(point.y / INCH, self.sketch.getPoint(0, 2).y / INCH, places=6)

    def test_what_is_there_stays_put(self):
        """The line to it nearly level: level with the point, not the point pulled level with the line."""
        self.tool("Sketcher_CreateLine")
        self.click(2.5, self.end[1] - 0.05)
        self.rest_on(*self.end)
        self.click(1.7, self.end[1] + 0.02)
        self.finish()
        self.assertAt((self.sketch.getPoint(0, 2).x / INCH, self.sketch.getPoint(0, 2).y / INCH), self.end)
        self.assertAlmostEqual(self.sketch.getPoint(1, 2).y / INCH, self.end[1], places=6)
        self.assertAlmostEqual(self.start_of(1)[1], self.end[1] - 0.05, delta=0.02)

    def test_a_point_passed_over_isnt_lined_up_with(self):
        self.tool("Sketcher_CreateLine")
        self.move(*self.end)
        self.start_a_line(2, self.end[1] + 0.04)
        self.assertGreater(abs(self.start_of(1)[1] - self.end[1]), 0.01)
        self.assertEqual(self.held(1), [])

    def test_forgotten_at_the_next_click(self):
        self.tool("Sketcher_CreateLine")
        self.rest_on(*self.end)
        self.click(2, 0.53)
        self.move(1.5, 2)
        self.click(0.96, 2.5)
        self.finish()
        self.assertGreater(abs(self.sketch.getPoint(1, 2).x / INCH - self.end[0]), 0.01)
