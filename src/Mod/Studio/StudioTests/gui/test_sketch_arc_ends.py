# SPDX-License-Identifier: LGPL-2.1-or-later
"""An Arc drawn from a line's end round to its mirror's end (engine batch 6, step 28, POLISH #94).

The rod's lightening pocket: a line inside the beam's side, mirrored about the dashed line up the rod's middle, and an
Arc round the big hole's center from one line's bottom end to the other's. The Arc held its end to the mirrored line's
end with a Coincident; that end is already as far from the center as the first (Mirror's Symmetric constraints, about a
line through the center), so the Coincident came out redundant: "Redundant constraints" in red, and the Radius typed
next wouldn't go in.
"""

import math

import FreeCAD
import Part
import Sketcher

from StudioTests.gui.sketch_input import INCH, SketchInput, settle

CENTER = (1.5, 0.3)
HALF = 0.45  # each line's distance from the dashed line
BOTTOM, TOP = 1.0, 2.3


def _v(x, y):
    return FreeCAD.Vector(x * INCH, y * INCH, 0)


class ArcBetweenMirrors(SketchInput):
    def mirrored_lines(self):
        """The dashed line up from a placed point, a line beside it (upright, its ends free to slide) and its mirror."""
        s = self.sketch
        dashed = s.addGeometry(Part.LineSegment(_v(*CENTER), _v(CENTER[0], TOP)), True)
        right = s.addGeometry(Part.LineSegment(_v(CENTER[0] + HALF, BOTTOM), _v(CENTER[0] + HALF, TOP)))
        left = s.addGeometry(Part.LineSegment(_v(CENTER[0] - HALF, BOTTOM), _v(CENTER[0] - HALF, TOP)))
        for c in (Sketcher.Constraint("DistanceX", dashed, 1, CENTER[0] * INCH),
                  Sketcher.Constraint("DistanceY", dashed, 1, CENTER[1] * INCH),
                  Sketcher.Constraint("Vertical", dashed),
                  Sketcher.Constraint("Distance", dashed, (TOP - CENTER[1]) * INCH),
                  Sketcher.Constraint("Vertical", right),
                  Sketcher.Constraint("DistanceX", dashed, 1, right, 1, HALF * INCH),
                  Sketcher.Constraint("Symmetric", right, 1, left, 1, dashed),  # as Mirror leaves it
                  Sketcher.Constraint("Symmetric", right, 2, left, 2, dashed)):
            s.addConstraint(c)
        self.doc.recompute()
        self.assertEqual(s.solve(), 0)
        # the right line's two ends slide up and down
        self.assertEqual((s.DoF, list(s.RedundantConstraints)), (2, []), "not as Mirror leaves it")
        return right, left

    def arc_round_the_center(self):
        """Center on the dashed line's start, from the right line's bottom end over the top to the left's."""
        r = math.hypot(HALF, BOTTOM - CENTER[1])
        start = math.atan2(BOTTOM - CENTER[1], HALF)
        self.tool("Sketcher_CreateArc")
        self.click(*CENTER)
        self.click(CENTER[0] + HALF, BOTTOM)
        for a in (start + 0.2, math.pi / 2, math.pi - start - 0.2):  # round, as a pointer goes
            self.move(CENTER[0] + r * math.cos(a), CENTER[1] + r * math.sin(a))
        self.click(CENTER[0] - HALF, BOTTOM)
        self.finish()
        settle(200)
        self.doc.recompute()
        arcs = [i for i, g in enumerate(self.sketch.Geometry) if g.TypeId == "Part::GeomArcOfCircle"]
        self.assertEqual(len(arcs), 1, "no arc drawn")
        return arcs[0]

    def point(self, geo_id, pos):
        p = self.sketch.getPoint(geo_id, pos)
        return round(p.x / INCH, 4), round(p.y / INCH, 4)

    def test_nothing_redundant_and_the_ends_held(self):
        right, left = self.mirrored_lines()
        arc = self.arc_round_the_center()
        s = self.sketch
        s.solve()
        self.assertEqual(list(s.RedundantConstraints), [], self.kinds())
        self.assertEqual(list(s.ConflictingConstraints), [])
        # the lines' ends still slide (the arc's radius follows), nothing else moves
        self.assertEqual(s.DoF, 2, self.kinds())
        self.assertEqual(sorted([self.point(arc, 1), self.point(arc, 2)]),
                         sorted([self.point(left, 1), self.point(right, 1)]), "the arc doesn't meet the lines")

    def test_a_radius_then_places_it(self):
        right, _left = self.mirrored_lines()
        arc = self.arc_round_the_center()
        s = self.sketch
        s.addConstraint(Sketcher.Constraint("Radius", arc, 0.5625 * INCH))
        s.addConstraint(Sketcher.Constraint("DistanceY", right, 2, TOP * INCH))
        self.doc.recompute()
        s.solve()
        self.assertEqual((s.DoF, list(s.RedundantConstraints), list(s.ConflictingConstraints)), (0, [], []),
                         self.kinds())
        self.assertAlmostEqual(s.Geometry[arc].Radius / INCH, 0.5625, places=6)
