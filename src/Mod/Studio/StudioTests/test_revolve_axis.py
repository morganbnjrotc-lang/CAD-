# SPDX-License-Identifier: LGPL-2.1-or-later
"""The axis Revolve starts on (studio.services.revolve_axis; the user's notes on engine batch 5, 2026-12-13, POLISH
#84: "error when I start the revolve"). FreeCAD starts every Revolve on the sketch's up-and-down axis, and when that
runs through the sketch the tool opens on an error ("Revolve axis intersects the sketch") before anything is picked.
It starts on one that works instead: a construction line drawn in the sketch (Inventor takes a sketch's centerline;
engine batch 8's carburetor), else the up-and-down axis, else the sideways axis. With none working it stays as FreeCAD
has it.
"""

import unittest
import uuid

import FreeCAD
import Part
import Sketcher

from studio.services import revolve_axis

V = FreeCAD.Vector


class StartAxis(unittest.TestCase):
    def setUp(self):
        self.doc = FreeCAD.newDocument("RevolveAxis" + uuid.uuid4().hex[:8])
        self.addCleanup(FreeCAD.closeDocument, self.doc.Name)
        self.sketch = self.doc.addObject("Sketcher::SketchObject", "Sketch")
        # placed off the origin and turned, as a sketch on a part's face is: the axes are its own
        self.sketch.Placement = FreeCAD.Placement(V(30, -20, 5), FreeCAD.Rotation(V(1, 0, 0), 90))

    def rectangle(self, x0, y0, x1, y1):
        corners = [V(x0, y0, 0), V(x1, y0, 0), V(x1, y1, 0), V(x0, y1, 0)]
        first = len(self.sketch.Geometry)
        for a, b in zip(corners, corners[1:] + corners[:1]):
            self.sketch.addGeometry(Part.LineSegment(a, b))
        for i in range(4):
            self.sketch.addConstraint(Sketcher.Constraint("Coincident", first + i, 2, first + (i + 1) % 4, 1))

    def construction_line(self, start, end):
        self.sketch.addGeometry(Part.LineSegment(V(*start, 0), V(*end, 0)), True)

    def start(self):
        self.doc.recompute()
        return revolve_axis.start_axis(self.sketch)

    def test_the_up_and_down_axis_when_it_works(self):
        self.rectangle(10, -5, 20, 5)
        self.assertEqual(self.start(), "V_Axis")

    def test_the_sideways_axis_when_the_up_and_down_one_runs_through(self):
        self.rectangle(-39.7, 0, 39.7, 6)  # engine batch 5's journal: on the sideways axis, across the other
        self.assertEqual(self.start(), "H_Axis")

    def test_a_construction_line_drawn_in_the_sketch_comes_first(self):
        self.rectangle(-10, 5, 10, 10)
        self.construction_line((-20, -2), (20, -2))
        self.assertEqual(self.start(), "Axis0")

    def test_a_construction_line_comes_before_the_up_and_down_axis(self):
        """Engine batch 8, the carburetor: drawn off to the side with its axis, a construction line along the
        middle; the up-and-down axis doesn't run through it either, and the Revolve made a ring round it."""
        self.rectangle(-82.55, 124.6, -57.15, 133.35)
        self.construction_line((-82.55, 120.65), (-57.15, 120.65))
        self.assertEqual(self.start(), "Axis0")

    def test_a_construction_line_through_the_sketch_is_passed_over(self):
        self.rectangle(-10, 5, 10, 10)
        self.construction_line((0, 0), (0, 20))
        self.construction_line((-20, 15), (20, 15))  # above it all: this one
        self.assertEqual(self.start(), "Axis1")

    def test_shapes_either_side_of_the_up_and_down_axis(self):
        self.rectangle(-20, -5, -10, 5)
        self.rectangle(10, -5, 20, 5)
        self.assertEqual(self.start(), "V_Axis")

    def test_none_when_every_axis_runs_through(self):
        self.rectangle(-10, -10, 10, 10)
        self.assertIsNone(self.start())


class MadeRevolve(unittest.TestCase):
    """`start` on a Revolve as FreeCAD makes it: on the sketch's up-and-down axis."""

    def setUp(self):
        self.doc = FreeCAD.newDocument("RevolveStart" + uuid.uuid4().hex[:8])
        self.addCleanup(FreeCAD.closeDocument, self.doc.Name)
        self.body = self.doc.addObject("PartDesign::Body", "Body")
        self.sketch = self.body.newObject("Sketcher::SketchObject", "Journal")
        self.sketch.AttachmentSupport = [(next(f for f in self.body.Origin.OriginFeatures if f.Role == "XZ_Plane"), "")]
        self.sketch.MapMode = "FlatFace"

    def made(self, kind, x0, y0, x1, y1):
        corners = [V(x0, y0, 0), V(x1, y0, 0), V(x1, y1, 0), V(x0, y1, 0)]
        for a, b in zip(corners, corners[1:] + corners[:1]):
            self.sketch.addGeometry(Part.LineSegment(a, b))
        self.doc.recompute()
        feature = self.body.newObject(kind, "Revolve")
        feature.Profile = self.sketch
        feature.ReferenceAxis = (self.sketch, ["V_Axis"])
        return feature

    def test_moved_to_the_axis_that_works_and_made_without_an_error(self):
        revolve = self.made("PartDesign::Revolution", -39.7, 0, 39.7, 6)
        self.assertTrue(revolve_axis.start(revolve))
        self.assertEqual(revolve.ReferenceAxis, (self.sketch, ["H_Axis"]))
        self.doc.recompute()
        self.assertTrue(revolve.isValid(), revolve.getStatusString())

    def test_a_revolve_cut_too(self):
        cut = self.made("PartDesign::Groove", -20, 0, 20, 4)
        self.assertTrue(revolve_axis.start(cut))
        self.assertEqual(cut.ReferenceAxis, (self.sketch, ["H_Axis"]))

    def test_moved_to_a_construction_line_drawn_for_it(self):
        revolve = self.made("PartDesign::Revolution", -82.55, 124.6, -57.15, 133.35)
        self.sketch.addGeometry(Part.LineSegment(V(-82.55, 120.65, 0), V(-57.15, 120.65, 0)), True)
        self.doc.recompute()
        self.assertTrue(revolve_axis.start(revolve))
        self.doc.recompute()
        self.assertTrue(revolve.isValid(), revolve.getStatusString())
        box = revolve.Shape.BoundBox  # round the line (sketch y 120.65 is z here), 12.7 out from it
        self.assertAlmostEqual(box.Center.z, 120.65, places=3)
        self.assertAlmostEqual(box.ZMax - box.ZMin, 2 * 12.7, places=3)
        self.assertAlmostEqual(box.YMax - box.YMin, 2 * 12.7, places=3)

    def test_left_alone_where_it_works(self):
        revolve = self.made("PartDesign::Revolution", 10, -5, 20, 5)
        self.assertFalse(revolve_axis.start(revolve))
        self.assertEqual(revolve.ReferenceAxis, (self.sketch, ["V_Axis"]))

    def helix(self, kind):
        """A spring's wire (engine batch 9's tappet spring): a circle 3 out from a construction line drawn for its
        axis, off the sketch's own axes; FreeCAD's Helix starts on the up-and-down axis, as its Revolve does."""
        self.sketch.addGeometry(Part.LineSegment(V(50, 50, 0), V(50, 60, 0)), True)
        self.sketch.addGeometry(Part.Circle(V(53, 52, 0), V(0, 0, 1), 0.4))
        self.doc.recompute()
        if kind == "PartDesign::SubtractiveHelix":  # something to cut from
            pad = self.body.newObject("PartDesign::AdditiveCylinder", "Stock")
            pad.Radius, pad.Height = 6, 10
            pad.Placement = FreeCAD.Placement(V(50, 0, 50), FreeCAD.Rotation())
            self.doc.recompute()
        feature = self.body.newObject(kind, "Helix")
        feature.Profile = self.sketch
        feature.ReferenceAxis = (self.sketch, ["V_Axis"])
        feature.Pitch, feature.Height = 1.6, 4.8
        return feature

    def on_the_line(self, feature):
        """On the sketch's first construction line: "Axis0", which FreeCAD keeps as "Axis" (an index 0 left off)."""
        axis_object, names = feature.ReferenceAxis
        return axis_object == self.sketch and list(names) in (["Axis0"], ["Axis"])

    def test_a_helix_goes_round_a_construction_line_drawn_for_it(self):
        helix = self.helix("PartDesign::AdditiveHelix")
        self.assertTrue(revolve_axis.start(helix))
        self.assertTrue(self.on_the_line(helix))
        self.doc.recompute()
        self.assertTrue(helix.isValid(), helix.getStatusString())
        box = helix.Shape.optimalBoundingBox()  # round the line (sketch x 50 is x here), 3.4 out to the wire's outside
        self.assertAlmostEqual(box.XMin, 46.6, places=2)
        self.assertAlmostEqual(box.XMax, 53.4, places=2)
        self.assertAlmostEqual(box.YMax - box.YMin, 6.8, places=2)
        self.assertAlmostEqual(box.ZMin, 51.6, places=2)
        self.assertAlmostEqual(box.ZMax, 52.4 + 4.8, places=2)

    def test_a_subtractive_helix_too(self):
        cut = self.helix("PartDesign::SubtractiveHelix")
        self.assertTrue(revolve_axis.start(cut))
        self.assertTrue(self.on_the_line(cut))

    def test_left_alone_on_an_axis_picked(self):
        revolve = self.made("PartDesign::Revolution", -39.7, 0, 39.7, 6)
        revolve.ReferenceAxis = (self.body.Origin.OriginFeatures[0], [""])
        self.assertFalse(revolve_axis.start(revolve))
