# SPDX-License-Identifier: LGPL-2.1-or-later
"""Extend runs a line or an arc on to the next curve it meets with one click near its end, as Inventor's does
(the user's notes on engine batch 5, 2026-12-13, POLISH #82: "the extend isn't working like Inventor's. I'm having to
drag the line to the circle"). The end is kept on that curve. FreeCAD's took a second click for where the end goes,
so the end went where the pointer was, not onto the curve unless the click hit the crossing. With nothing ahead to
meet, the second click still sets the end, as before.
"""

import math

import FreeCAD
import Part
import Sketcher

from StudioTests.gui.sketch_input import INCH, SketchInput


def _v(x, y):
    return FreeCAD.Vector(x * INCH, y * INCH, 0)


class OneClickExtend(SketchInput):
    def add_line(self, start, end):
        return self.sketch.addGeometry(Part.LineSegment(_v(*start), _v(*end)))

    def add_circle(self, center, radius):
        return self.sketch.addGeometry(Part.Circle(_v(*center), FreeCAD.Vector(0, 0, 1), radius * INCH))

    def add_arc(self, center, radius, start_degrees, end_degrees):
        circle = Part.Circle(_v(*center), FreeCAD.Vector(0, 0, 1), radius * INCH)
        return self.sketch.addGeometry(Part.ArcOfCircle(circle, math.radians(start_degrees),
                                                        math.radians(end_degrees)))

    def drawn(self):
        self.doc.recompute()
        self.sketch.solve()

    def ends(self, geo_id):
        curve = self.sketch.Geometry[geo_id]
        return ((round(curve.StartPoint.x / INCH, 3), round(curve.StartPoint.y / INCH, 3)),
                (round(curve.EndPoint.x / INCH, 3), round(curve.EndPoint.y / INCH, 3)))

    def held_on(self):
        """(curve, its end, the curve it's held on) for each PointOnObject."""
        return [(c.First, c.FirstPos, c.Second) for c in self.sketch.Constraints if c.Type == "PointOnObject"]

    def test_one_click_near_a_lines_end_runs_it_on_to_the_curve_it_meets(self):
        line = self.add_line((0.5, 1), (1.25, 1))
        circle = self.add_circle((2.5, 1), 0.75)
        self.add_line((3.75, 0), (3.75, 2))  # further on: not the one met first
        self.drawn()
        self.tool("Sketcher_Extend")
        self.click(1.1, 1)
        self.finish()
        self.assertEqual(self.ends(line), ((0.5, 1.0), (1.75, 1.0)), "the end didn't reach the circle")
        self.assertEqual(self.held_on(), [(line, 2, circle)], "the end isn't kept on the circle")
        self.assertEqual(self.sketch.solve(), 0)

    def test_the_end_nearest_the_click_goes_and_the_tool_stays_on(self):
        first = self.add_line((1, 1.5), (2, 1.5))
        second = self.add_line((1, 0.5), (2, 0.5))
        wall = self.add_line((0.25, 0), (0.25, 2.5))
        self.drawn()
        self.tool("Sketcher_Extend")
        self.click(1.15, 1.5)
        self.click(1.15, 0.5)
        self.finish()
        self.assertEqual(self.ends(first), ((0.25, 1.5), (2.0, 1.5)))
        self.assertEqual(self.ends(second), ((0.25, 0.5), (2.0, 0.5)))
        self.assertEqual(sorted(self.held_on()), [(first, 1, wall), (second, 1, wall)])

    def test_an_arc_runs_on_round_to_the_line_it_meets(self):
        arc = self.add_arc((1.5, 1), 0.75, 90, 180)  # its end at (0.75, 1), going round toward the line below
        floor = self.add_line((0, 0.5), (3, 0.5))
        self.drawn()
        self.tool("Sketcher_Extend")
        angle = math.radians(165)
        self.click(1.5 + 0.75 * math.cos(angle), 1 + 0.75 * math.sin(angle))
        self.finish()
        reach = 1.5 - 0.75 * math.cos(math.asin(0.5 / 0.75))
        self.assertEqual(self.ends(arc), ((1.5, 1.75), (round(reach, 3), 0.5)), "the arc didn't reach the line")
        self.assertEqual(self.held_on(), [(arc, 2, floor)])

    def test_a_click_right_at_a_lines_end_runs_it_on_too(self):
        """Near the end, as the hint says, so near that the end's point lights up and not the line (within some 10 px:
        0.15 in on CI's smaller screen, 2026-12-14): the line still runs on, from that end."""
        line = self.add_line((0.5, 1), (1.25, 1))
        circle = self.add_circle((2.5, 1), 0.75)
        self.drawn()
        self.tool("Sketcher_Extend")
        self.click(1.24, 1)
        self.finish()
        self.assertEqual(self.ends(line), ((0.5, 1.0), (1.75, 1.0)), "the end didn't reach the circle")
        self.assertEqual(self.held_on(), [(line, 2, circle)])

    def test_a_click_right_at_an_arcs_end_runs_it_on_too(self):
        arc = self.add_arc((1.5, 1), 0.75, 90, 180)
        floor = self.add_line((0, 0.5), (3, 0.5))
        self.drawn()
        self.tool("Sketcher_Extend")
        angle = math.radians(179)
        self.click(1.5 + 0.75 * math.cos(angle), 1 + 0.75 * math.sin(angle))
        self.finish()
        reach = 1.5 - 0.75 * math.cos(math.asin(0.5 / 0.75))
        self.assertEqual(self.ends(arc), ((1.5, 1.75), (round(reach, 3), 0.5)), "the arc didn't reach the line")
        self.assertEqual(self.held_on(), [(arc, 2, floor)])

    def test_the_crank_webs_cheek(self):
        """Engine batch 5, step 21: a line tangent to the pin boss at 10 degrees runs on to the counterweight, its
        tangent and angle kept, the sketch fully placed and nothing redundant."""
        counterweight = self.add_circle((1.5, 0.6875), 0.625)
        boss = self.add_circle((1.5, 1.75), 0.375)
        for circle, (x, y), diameter in ((counterweight, (1.5, 0.6875), 1.25), (boss, (1.5, 1.75), 0.75)):
            self.sketch.addConstraint(Sketcher.Constraint("DistanceX", -1, 1, circle, 3, x * INCH))
            self.sketch.addConstraint(Sketcher.Constraint("DistanceY", -1, 1, circle, 3, y * INCH))
            self.sketch.addConstraint(Sketcher.Constraint("Diameter", circle, diameter * INCH))
        tilt = math.radians(10)
        down = (math.sin(tilt), -math.cos(tilt))  # down and out at 10 degrees
        touch = (1.5 + 0.375 * math.cos(tilt), 1.75 + 0.375 * math.sin(tilt))  # where it touches the boss
        end = (touch[0] + 0.6 * down[0], touch[1] + 0.6 * down[1])  # short of the counterweight
        cheek = self.add_line(touch, end)
        self.sketch.addConstraint(Sketcher.Constraint("Tangent", cheek, 1, boss))
        self.sketch.addConstraint(Sketcher.Constraint("Angle", cheek, math.atan2(down[1], down[0])))
        self.drawn()
        self.assertEqual(self.sketch.solve(), 0)
        self.tool("Sketcher_Extend")
        self.click(touch[0] + 0.5 * down[0], touch[1] + 0.5 * down[1])  # near its bottom end
        self.finish()
        # where the line meets the counterweight first, going down
        offset = (touch[0] - 1.5, touch[1] - 0.6875)
        b = offset[0] * down[0] + offset[1] * down[1]
        reach = -b - math.sqrt(b * b - (offset[0] ** 2 + offset[1] ** 2 - 0.625 ** 2))
        wanted = (round(touch[0] + reach * down[0], 3), round(touch[1] + reach * down[1], 3))
        self.assertEqual(self.ends(cheek), ((round(touch[0], 3), round(touch[1], 3)), wanted))
        self.assertEqual(self.held_on(), [(cheek, 2, counterweight)])
        self.assertEqual(self.sketch.solve(), 0)
        self.assertEqual(self.sketch.DoF, 0, "the cheek isn't fully placed")
        self.assertFalse(self.sketch.RedundantConstraints)
        self.assertFalse(self.sketch.ConflictingConstraints)

    def test_with_nothing_ahead_the_second_click_sets_the_end(self):
        line = self.add_line((0.5, 1), (1.25, 1))
        self.drawn()
        self.tool("Sketcher_Extend")
        self.click(1.1, 1)
        self.click(2, 1.3)
        self.finish()
        (start, end) = self.ends(line)
        self.assertEqual(start, (0.5, 1.0))
        # where the pointer was: to the pixel (the view shows 8 in in some 600-800 px)
        self.assertAlmostEqual(end[0], 2.0, delta=0.02)
        self.assertEqual(end[1], 1.0)
