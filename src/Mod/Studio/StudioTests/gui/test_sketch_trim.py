# SPDX-License-Identifier: LGPL-2.1-or-later
"""Trim where a curve meets a mirrored line's end (engine batch 6, step 27, POLISH #91).

The rod's sketch: a line from the big end's circle up to the small end's, mirrored about the dashed line Copy drew
up the middle, and the circles trimmed between the two lines. FreeCAD's Trim held each new end of the arc to the line
it met with a Coincident; the mirrored line's end is already placed by Mirror's Symmetric constraints, so that
Coincident came out redundant: "Redundant constraints" in red, and the sketch kept its old shape, the Extrude made
from the circles as they were before the trim.
"""

import math

import FreeCAD
import FreeCADGui
import Part
import Sketcher

from StudioTests.gui.sketch_input import INCH, SketchInput, settle

CENTER = (1.5, 0.3)
RADIUS = 1.2  # the rod's big end, larger: clicks well clear of the lines' ends at this zoom
HALF = 0.45  # the beam's half width
TOP = 2.3
# Between the dashed line and each line; the second click kept clear of the icon of what the first trim held to
# the dashed line (a constraint's icon over a curve takes Trim's click: POLISH #93)
CLICKS = (HALF / 2, -0.73 * HALF)
SIDE_Y = CENTER[1] + math.sqrt(RADIUS ** 2 - HALF ** 2)


def _v(x, y):
    return FreeCAD.Vector(x * INCH, y * INCH, 0)


class TrimTool(SketchInput):
    def end_of_a_mirrored_line(self):
        """A circle, the dashed line up from its center, a line from the circle up and its mirror about the dashed
        line, all placed (as the rod's big end is before the trim)."""
        s = self.sketch
        ring = s.addGeometry(Part.Circle(_v(*CENTER), FreeCAD.Vector(0, 0, 1), RADIUS * INCH))
        dashed = s.addGeometry(Part.LineSegment(_v(*CENTER), _v(CENTER[0], TOP)), True)
        right = s.addGeometry(Part.LineSegment(_v(CENTER[0] + HALF, SIDE_Y), _v(CENTER[0] + HALF, TOP)))
        left = s.addGeometry(Part.LineSegment(_v(CENTER[0] - HALF, SIDE_Y), _v(CENTER[0] - HALF, TOP)))
        for c in (Sketcher.Constraint("DistanceX", ring, 3, CENTER[0] * INCH),
                  Sketcher.Constraint("DistanceY", ring, 3, CENTER[1] * INCH),
                  Sketcher.Constraint("Diameter", ring, 2 * RADIUS * INCH),
                  Sketcher.Constraint("Coincident", dashed, 1, ring, 3),
                  Sketcher.Constraint("Vertical", dashed),
                  Sketcher.Constraint("Distance", dashed, (TOP - CENTER[1]) * INCH),
                  Sketcher.Constraint("PointOnObject", right, 1, ring),  # as the line was drawn: its end on the circle
                  Sketcher.Constraint("Vertical", right),
                  Sketcher.Constraint("DistanceX", dashed, 1, right, 1, HALF * INCH),
                  Sketcher.Constraint("DistanceY", right, 2, TOP * INCH),
                  Sketcher.Constraint("Symmetric", right, 1, left, 1, dashed),  # as Mirror leaves it
                  Sketcher.Constraint("Symmetric", right, 2, left, 2, dashed)):
            s.addConstraint(c)
        self.doc.recompute()
        self.assertEqual(s.solve(), 0)
        self.assertEqual((s.DoF, list(s.RedundantConstraints)), (0, []), "not placed before the trim")
        return ring, right, left

    def trim_the_top(self):
        """A click each side of the dashed line, between the two lines (it cuts the circle too)."""
        self.tool("Sketcher_Trimming")
        for dx in CLICKS:
            self.click(CENTER[0] + dx, CENTER[1] + math.sqrt(RADIUS ** 2 - dx ** 2))
            settle(400)
        self.finish()
        self.doc.recompute()

    def point(self, geo_id, pos):
        p = self.sketch.getPoint(geo_id, pos)
        return round(p.x / INCH, 4), round(p.y / INCH, 4)

    def test_trimmed_between_a_line_and_its_mirror_nothing_is_redundant(self):
        ring, right, left = self.end_of_a_mirrored_line()
        self.trim_the_top()
        s = self.sketch
        self.assertEqual(s.Geometry[ring].TypeId, "Part::GeomArcOfCircle", "the circle wasn't trimmed")
        s.solve()
        self.assertEqual(list(s.RedundantConstraints), [], self.kinds())
        self.assertEqual(list(s.ConflictingConstraints), [])
        self.assertEqual(s.DoF, 0, f"the trimmed ends aren't held: {self.kinds()}")
        ends = sorted([self.point(ring, 1), self.point(ring, 2)])
        self.assertEqual(ends, sorted([self.point(left, 1), self.point(right, 1)]), "the arc doesn't meet the lines")

    def test_the_sketch_takes_the_trimmed_shape(self):
        ring, _right, _left = self.end_of_a_mirrored_line()
        self.trim_the_top()
        self.assertTrue(self.sketch.isValid(), "the sketch didn't recompute after the trim")
        # the arc round the bottom and the two lines up from its ends: one wire (the lines' tops are left open)
        self.assertEqual([len(w.Edges) for w in self.sketch.Shape.Wires], [3],
                         "the sketch's shape isn't the arc joined to the two lines")

    def test_a_click_on_a_constraints_icon_over_the_curve_trims_it(self):
        """POLISH #93: the first trim's constraint draws its icon over the curve on the other side; a click there
        took the icon (Trim turns icons away), so nothing was trimmed."""
        ring, _right, _left = self.end_of_a_mirrored_line()
        self.tool("Sketcher_Trimming")
        self.click(CENTER[0] + CLICKS[0], CENTER[1] + math.sqrt(RADIUS ** 2 - CLICKS[0] ** 2))
        settle(400)
        self.finish()
        settle(200)
        on_icon = None
        for i in range(5, 44):  # along the arc between the dashed line and the left line, without a tool
            dx = -i / 100
            self.move(CENTER[0] + dx, CENTER[1] + math.sqrt(RADIUS ** 2 - dx * dx))
            settle(20)
            pre = FreeCADGui.Selection.getPreselection()
            names = list(pre.SubElementNames) if pre is not None and pre.ObjectName else []
            if any("Constraint" in n for n in names):
                on_icon = dx
                break
        self.assertIsNotNone(on_icon, "no constraint icon over the arc to click on")
        self.tool("Sketcher_Trimming")
        self.click(CENTER[0] + on_icon, CENTER[1] + math.sqrt(RADIUS ** 2 - on_icon ** 2))
        settle(400)
        self.finish()
        self.doc.recompute()
        self.assertEqual([len(w.Edges) for w in self.sketch.Shape.Wires], [3],
                         f"the click on the icon at {on_icon} didn't trim the arc there")

    def test_one_undo_puts_the_circle_back(self):
        ring, _right, _left = self.end_of_a_mirrored_line()
        constraints = len(self.sketch.Constraints)
        self.tool("Sketcher_Trimming")
        for dx in CLICKS:
            self.click(CENTER[0] + dx, CENTER[1] + math.sqrt(RADIUS ** 2 - dx ** 2))
            settle(400)
        self.finish()
        self.doc.undo()
        self.doc.recompute()
        self.assertEqual(self.sketch.Geometry[ring].TypeId, "Part::GeomArcOfCircle", "the first trim went too")
        self.doc.undo()
        self.doc.recompute()
        self.assertEqual(self.sketch.Geometry[ring].TypeId, "Part::GeomCircle")
        self.assertEqual(len(self.sketch.Constraints), constraints)
