# SPDX-License-Identifier: LGPL-2.1-or-later
"""Trim with the pointer just past a curve's end (POLISH #202, core).

The user's journal, 2026-12-28: "Geom2dAPI_ProjectPointOnCurve:LowerDistanceParameter" as they moved Trim over their
arcs. Past an arc's end no point of it is square to the pointer, and FreeCAD asked for one all the same.
"""

import math
import unittest
import uuid

import FreeCAD
import Part

V = FreeCAD.Vector


class PastTheEnd(unittest.TestCase):
    def setUp(self):
        self.doc = FreeCAD.newDocument("Trim" + uuid.uuid4().hex[:8])
        self.addCleanup(FreeCAD.closeDocument, self.doc.Name)
        self.sketch = self.doc.addObject("Sketcher::SketchObject", "Sketch")

    def test_an_arc(self):
        """A quarter of a 10 mm circle, crossed at 45 degrees: pointed at past its start, that half goes."""
        arc = self.sketch.addGeometry(Part.ArcOfCircle(Part.Circle(V(), V(0, 0, 1), 10), 0, math.pi / 2))
        self.sketch.addGeometry(Part.LineSegment(V(), V(20, 20, 0)))
        self.sketch.trim(arc, V(10.05, -0.4, 0))
        left = self.sketch.Geometry[arc]
        self.assertAlmostEqual(left.FirstParameter, math.pi / 4, 6)
        self.assertAlmostEqual(left.LastParameter, math.pi / 2, 6)

    def test_a_line(self):
        line = self.sketch.addGeometry(Part.LineSegment(V(0, 0, 0), V(20, 0, 0)))
        self.sketch.addGeometry(Part.LineSegment(V(12, -5, 0), V(12, 5, 0)))
        self.sketch.trim(line, V(20.4, 0.1, 0))
        left = self.sketch.Geometry[line]
        self.assertAlmostEqual(left.EndPoint.x, 12, 6)
        self.assertAlmostEqual(left.StartPoint.x, 0, 6)
