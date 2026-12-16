# SPDX-License-Identifier: LGPL-2.1-or-later
"""Scale in a sketch: the geometry picked first, a click on the point it scales about, a click to measure from,
the factor typed (engine batch 6, step 26: the rod's small end is a Copy of its big end, at half size).

Found in the checking (2026-12-15): Copy holds the copy's center to the end of a line it draws from the original
(its length and angle dimensioned), and FreeCAD's Scale of the copies then failed ("Failed to scale", an access
violation caught): it kept a label to scale for the constraint holding them to that line, which it doesn't copy
(the line isn't scaled), and read past the end of the constraints.
"""

import FreeCAD
import Part
import Sketcher
import FreeCADGui

from StudioTests.gui.sketch_input import INCH, SketchInput, settle


def _v(x, y):
    return FreeCAD.Vector(x * INCH, y * INCH, 0)


class ScaleTool(SketchInput):
    def add_circle(self, center, radius):
        return self.sketch.addGeometry(Part.Circle(_v(*center), FreeCAD.Vector(0, 0, 1), radius * INCH))

    def radii(self):
        return sorted(round(g.Radius / INCH, 4) for g in self.sketch.Geometry if g.TypeId == "Part::GeomCircle")

    def scale(self, edges, about, measure_from, factor):
        FreeCADGui.Selection.clearSelection()
        for edge in edges:
            FreeCADGui.Selection.addSelection(self.doc.Name, self.sketch.Name, edge)
        settle(200)
        self.tool("Sketcher_Scale")
        self.click(*about)
        self.click(*measure_from)
        self.type(f"{factor}{{Return}}")
        settle(300)  # Scale ends by itself (an Escape now would close the sketch)

    def test_circles_held_to_a_line_not_scaled_with_them(self):
        # as Copy leaves them: the copies' own constraints, then the line from the original's center to theirs
        ring = self.add_circle((0, 2), 0.5)
        hole = self.add_circle((0, 2), 0.25)
        vector = self.sketch.addGeometry(Part.LineSegment(_v(0, 0), _v(0, 2)), True)
        self.sketch.addConstraint(Sketcher.Constraint("Diameter", ring, 1 * INCH))
        self.sketch.addConstraint(Sketcher.Constraint("Diameter", hole, 0.5 * INCH))
        self.sketch.addConstraint(Sketcher.Constraint("Coincident", hole, 3, ring, 3))
        self.sketch.addConstraint(Sketcher.Constraint("Coincident", ring, 3, vector, 2))  # the ring named first
        self.doc.recompute()
        self.scale(["Edge1", "Edge2"], (0, 2), (0.5, 2), 0.5)
        self.assertEqual(self.radii(), [0.125, 0.25], "the circles weren't scaled")
        self.assertEqual(self.dimensions(), [("Diameter", round(0.25 * INCH, 4)), ("Diameter", round(0.5 * INCH, 4))])
        centers = {(round(g.Center.x / INCH, 4), round(g.Center.y / INCH, 4))
                   for g in self.sketch.Geometry if g.TypeId == "Part::GeomCircle"}
        self.assertEqual(centers, {(0.0, 2.0)}, "they didn't stay on the point they were scaled about")

    def test_circles_on_their_own(self):
        ring = self.add_circle((1, 1), 0.5)
        hole = self.add_circle((1, 1), 0.25)
        self.sketch.addConstraint(Sketcher.Constraint("Coincident", ring, 3, hole, 3))
        self.sketch.addConstraint(Sketcher.Constraint("Diameter", ring, 1 * INCH))
        self.sketch.addConstraint(Sketcher.Constraint("Diameter", hole, 0.5 * INCH))
        self.doc.recompute()
        self.scale(["Edge1", "Edge2"], (1, 1), (1.5, 1), 0.5)
        self.assertEqual(self.radii(), [0.125, 0.25])
