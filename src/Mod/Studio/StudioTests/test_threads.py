# SPDX-License-Identifier: LGPL-2.1-or-later
"""Model all threads on export (PLAN 3.9): studio.services.threads.

Threads stay cosmetic in the model (FreeCAD's default: a threaded hole is drilled at the thread's size,
no thread cut), which keeps it light; an export gets them modeled (for a printer or a machinist). Inside
`modeled(doc)` every cosmetic threaded hole is modeled; after it the document is as it was, with no undo
step left.
"""

import os
import tempfile
import unittest
import uuid

import FreeCAD
import Import
import Part

from studio.services import threads

V = FreeCAD.Vector


class ThreadedPart(unittest.TestCase):
    """A 20 x 20 x 10 mm block with an M6 threaded hole, cosmetic."""

    def setUp(self):
        self.doc = FreeCAD.newDocument("Threads" + uuid.uuid4().hex[:8])
        self.doc.UndoMode = 1
        self.addCleanup(FreeCAD.closeDocument, self.doc.Name)
        self.body = self.doc.addObject("PartDesign::Body", "Body")
        h = 10
        corners = [V(-h, -h, 0), V(h, -h, 0), V(h, h, 0), V(-h, h, 0)]
        base = self.sketch(0, *(Part.LineSegment(a, b) for a, b in zip(corners, corners[1:] + corners[:1])))
        pad = self.body.newObject("PartDesign::Pad", "Pad")
        pad.Profile = base
        pad.Length = 10
        self.doc.recompute()
        self.hole = self.threaded_hole()
        self.cosmetic_faces = len(self.body.Shape.Faces)

    def sketch(self, height, *shapes):
        sketch = self.body.newObject("Sketcher::SketchObject", "Sketch")
        sketch.AttachmentSupport = [(self.body.Origin.OriginFeatures[3], "")]
        sketch.MapMode = "FlatFace"
        sketch.AttachmentOffset = FreeCAD.Placement(V(0, 0, height), FreeCAD.Rotation())
        for shape in shapes:
            sketch.addGeometry(shape)
        self.doc.recompute()
        return sketch

    def threaded_hole(self, modeled=False):
        sketch = self.sketch(10, Part.Circle(V(0, 0, 0), V(0, 0, 1), 3))
        hole = self.body.newObject("PartDesign::Hole", "Hole")
        hole.Profile = sketch
        hole.Threaded = True
        hole.ThreadType = "ISOMetricProfile"
        hole.ThreadSize = "M6x1.0"
        hole.ModelThread = modeled
        hole.Depth = 8
        self.doc.recompute()
        self.assertTrue(hole.isValid(), hole.getStatusString())
        return hole

    def chamfered(self, size=0.5):
        """A chamfer on the hole's top edge."""
        top = next(n for n, edge in enumerate(self.hole.Shape.Edges, 1) if edge.Curve.TypeId == "Part::GeomCircle"
                   and abs(edge.Curve.Radius - TAP_DRILL / 2) < 1e-6 and abs(edge.Curve.Center.z - 10) < 1e-6)
        chamfer = self.body.newObject("PartDesign::Chamfer", "Chamfer")
        chamfer.Base = (self.hole, [f"Edge{top}"])
        chamfer.Size = size
        self.doc.recompute()
        self.assertTrue(chamfer.isValid(), chamfer.getStatusString())
        return chamfer


class Threads(ThreadedPart):
    def test_the_cosmetic_threaded_holes(self):
        self.assertEqual(threads.cosmetic_holes(self.doc), [self.hole])

    def test_inside_threads_are_modeled_after_it_cosmetic_again(self):
        with threads.modeled(self.doc) as holes:
            self.assertEqual(holes, [self.hole])
            self.assertTrue(self.hole.ModelThread)
            self.assertGreater(len(self.body.Shape.Faces), self.cosmetic_faces, "no thread cut")
        self.assertFalse(self.hole.ModelThread)
        self.assertEqual(len(self.body.Shape.Faces), self.cosmetic_faces)

    def test_the_texture_comes_back_after(self):
        # modeling a hole turns its thread texture (CosmeticThread) off; it comes back afterwards, also when
        # a panel's undo step is open (the change is then put back by hand, not undone)
        self.assertTrue(self.hole.CosmeticThread)
        with threads.modeled(self.doc):
            self.assertFalse(self.hole.CosmeticThread)
        self.assertTrue(self.hole.CosmeticThread)
        self.doc.openTransaction("A panel's step")
        self.hole.Depth = 7  # the panel has changed something: its step is open
        self.assertTrue(self.doc.HasPendingTransaction)
        with threads.modeled(self.doc):
            pass
        self.assertTrue(self.hole.CosmeticThread)
        self.doc.abortTransaction()

    def test_no_undo_step_is_left(self):
        undo = self.doc.UndoCount
        with threads.modeled(self.doc):
            pass
        self.assertEqual(self.doc.UndoCount, undo)

    def test_a_document_without_threads_is_left_alone(self):
        self.hole.Threaded = False
        self.doc.recompute()
        with threads.modeled(self.doc) as holes:
            self.assertEqual(holes, [])

    def test_only_the_threads_of_what_is_exported(self):
        # an STL of the piston modeled every thread of the engine, and said two of them couldn't be (engine batch 11,
        # step 55, POLISH #180): the threads modeled are those of the objects exported and what they're made from
        other = self.doc.addObject("PartDesign::Body", "Other")
        box = other.newObject("PartDesign::AdditiveBox", "Box")
        self.doc.recompute()
        with threads.modeled(self.doc, among=[other]) as holes:
            self.assertEqual(holes, [])
            self.assertFalse(self.hole.ModelThread)
        part = self.doc.addObject("App::Part", "Part")
        part.addObject(self.body)
        self.doc.recompute()
        with threads.modeled(self.doc, among=[part]) as holes:
            self.assertEqual(holes, [self.hole], "a part's bodies are what it's made from")
        self.assertTrue(box.isValid())

    def test_a_chamfered_threaded_edge_keeps_its_chamfer(self):
        # modeling the thread changes the hole's faces, and a chamfer on its edge loses the edge: the head's spark plug
        # hole and the crankshaft's threaded end stayed plain in the engine's STEP (engine batch 11, step 55,
        # POLISH #180). The thread is cut from the finished part instead, as a machinist chamfers and then taps.
        chamfer = self.chamfered()
        self.body.Placement = FreeCAD.Placement(V(30, 0, 0), FreeCAD.Rotation())  # the cut placed as the body is
        self.doc.recompute()
        cosmetic = self.body.Shape.copy()
        with threads.modeled(self.doc) as holes:
            self.assertEqual(threads.not_modeled(holes), [], "the thread is plain in the export")
            shape = self.body.Shape
            self.assertTrue(shape.isValid())
            self.assertEqual(len(shape.Solids), 1)
            self.assertGreater(len(shape.Faces), len(cosmetic.Faces), "no thread cut")
            self.assertLess(shape.Volume, cosmetic.Volume)
            # the chamfer is still there: the top's opening is as wide as it made it
            opening = max(e.Curve.Radius for e in shape.Edges if e.Curve.TypeId == "Part::GeomCircle"
                          and abs(e.Curve.Center.z - 10) < 1e-6)
            self.assertAlmostEqual(opening, TAP_DRILL / 2 + 0.5, places=6)
        self.assertEqual(len(self.body.Shape.Faces), len(cosmetic.Faces), "the model keeps its cosmetic thread")
        self.assertAlmostEqual(self.body.Shape.Volume, cosmetic.Volume, places=6)
        self.assertTrue(chamfer.isValid())

    def test_an_exported_step_file_has_the_threads(self):
        path = os.path.join(tempfile.mkdtemp(), "part.step")
        Import.export([self.body], path)
        cosmetic = len(Part.read(path).Faces)
        with threads.modeled(self.doc):
            Import.export([self.body], path)
        self.assertGreater(len(Part.read(path).Faces), cosmetic)


TAP_DRILL = 5.0  # M6x1.0's, FreeCAD's table


class Fit(ThreadedPart):
    """The allowance scrubber's model (PLAN 3.9): a threaded hole's fit, in mm on its diameter, for
    3D-printed parts. FreeCAD's thread clearance, which it applies only to modeled threads; Studio's
    FreeCAD applies it to cosmetic ones too (their drilled hole), so one fit holds for both."""

    def test_no_fit_to_start(self):
        self.assertEqual(threads.fit(self.hole), 0)

    def test_a_fit_widens_a_cosmetic_hole(self):
        volume = self.body.Shape.Volume
        threads.set_fit([self.hole], 0.2)
        self.assertAlmostEqual(threads.fit(self.hole), 0.2)
        self.assertAlmostEqual(self.hole.Diameter.Value, TAP_DRILL + 0.2)
        self.assertLess(self.body.Shape.Volume, volume)

    def test_a_negative_fit_tightens(self):
        threads.set_fit([self.hole], -0.1)
        self.assertAlmostEqual(self.hole.Diameter.Value, TAP_DRILL - 0.1)

    def test_a_modeled_thread_gets_the_fit(self):
        self.hole.ModelThread = True
        self.doc.recompute()
        threads.set_fit([self.hole], 0.2)
        self.assertAlmostEqual(self.hole.Diameter.Value, TAP_DRILL + 0.2)

    def test_an_export_keeps_the_fit(self):
        threads.set_fit([self.hole], 0.2)
        with threads.modeled(self.doc):
            self.assertAlmostEqual(self.hole.Diameter.Value, TAP_DRILL + 0.2)
        self.assertAlmostEqual(threads.fit(self.hole), 0.2)

    def test_a_hole_without_a_thread_is_left_alone(self):
        self.hole.Threaded = False
        self.doc.recompute()
        diameter = self.hole.Diameter.Value
        threads.set_fit([self.hole], 0.2)
        self.assertEqual(threads.fit(self.hole), 0)
        self.assertAlmostEqual(self.hole.Diameter.Value, diameter)

    def test_the_threaded_ones(self):
        self.assertEqual(threads.threaded([self.hole, self.body]), [self.hole])
