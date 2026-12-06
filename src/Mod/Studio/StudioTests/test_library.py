# SPDX-License-Identifier: LGPL-2.1-or-later
"""The library and the holes its parts make (PLAN 5.11, 5.12; docs/adr/0029, 0030): studio.services.library and
studio.services.holes_for.

Studio's own parts, made from the standards' tables, carry their building block points (a screw's thread, a nut's
threaded hole, a washer's hole, a pin, a bearing's bore and outside, a gear's bore); they go at a building block
point they fit (snapped), or one at each point of a sketch; the user's own parts are kept in their library folder.
A screw put on a face cuts its hole: threaded or clearance, counterbored so its head is flush; a pin's hole is as
deep as it is long; and the hole follows the screw when it is made again at another size.
"""

import math
import os
import shutil
import tempfile
import unittest
import uuid

import FreeCAD
import Part

from StudioTests import console
from studio.services import assembly, blocks, holes_for, joints, library

V = FreeCAD.Vector
UP, DOWN = V(0, 0, 1), V(0, 0, -1)


class _Design:
    def setUp(self):
        self.addCleanup(self.close)
        self.doc = FreeCAD.newDocument(f"Library_{uuid.uuid4().hex[:8]}")
        self.plate = assembly.new_part(self.doc)  # 60 x 40 x 10, grounded
        box = self.plate.newObject("PartDesign::AdditiveBox", "Shape")
        box.Length, box.Width, box.Height = 60, 40, 10
        self.doc.recompute()

    def close(self):
        if self.doc.Name in FreeCAD.listDocuments():
            FreeCAD.closeDocument(self.doc.Name)

    def kinds(self, part):
        return sorted(p.kind for p in blocks.found(part))

    def joined(self, a, b):
        made = assembly.assembly_of(self.doc)
        return [j for j in assembly.joint_group(made).Group if hasattr(j, "JointType") and joints._joins(j) == {a, b}]


class Parts(_Design, unittest.TestCase):
    def test_a_screw_its_head_and_thread(self):
        screw = library.make(self.doc, "Socket head screw", "M6", length=16)
        self.assertEqual(screw.Label, "Socket head screw M6 x 16 mm")
        box = screw.Shape.BoundBox
        self.assertAlmostEqual(box.ZMin, -6, places=4, msg="the head under z = 0")
        self.assertAlmostEqual(box.ZMax, 16, places=4, msg="the thread 16 mm up")
        self.assertAlmostEqual(box.XLength, 10, places=4, msg="the head 10 mm across")
        (thread,) = [p for p in blocks.found(screw) if p.kind == "screw"]
        self.assertAlmostEqual(thread.size, 6, places=6)
        self.assertLess((thread.origin - V(0, 0, 0)).Length, 1e-6, "where the thread starts, under the head")
        self.assertLess((thread.direction - UP).Length, 1e-6)

    def test_repeats_are_numbered(self):
        first = library.make(self.doc, "Dowel pin", "6 mm", length=20)
        second = library.make(self.doc, "Dowel pin", "6 mm", length=20)
        third = library.make(self.doc, "Dowel pin", "6 mm", length=20)
        self.assertEqual([p.Label for p in (first, second, third)],
                         ["Dowel pin 6 mm x 20 mm", "Dowel pin 6 mm x 20 mm (2)", "Dowel pin 6 mm x 20 mm (3)"])

    def test_an_inch_screw(self):
        screw = library.make(self.doc, "Socket head screw", "1/4", length=25.4 * 0.75)
        self.assertEqual(screw.Label, "Socket head screw 1/4 x 0.75 in")
        (thread,) = [p for p in blocks.found(screw) if p.kind == "screw"]
        self.assertAlmostEqual(thread.size, 6.35, places=4)
        self.assertIn("1/4", thread.thread)

    def test_inch_dowel_pins(self):
        """The user, 2026-12-04: "please some inch pattern dowel pins" (ASME B18.8.2 sizes)."""
        sizes = library.items()["Dowel pin"]
        for size in ("1/8 in", "3/16 in", "1/4 in", "5/16 in", "3/8 in", "1/2 in"):
            self.assertIn(size, sizes)
        self.assertIn("6 mm", sizes, "the metric ones stay")
        pin = library.make(self.doc, "Dowel pin", "1/4 in", length=25.4)
        self.assertEqual(pin.Label, "Dowel pin 1/4 in x 1 in")
        self.assertAlmostEqual(pin.Shape.BoundBox.XLength, 6.35, places=4)
        self.assertAlmostEqual(pin.Shape.BoundBox.ZLength, 25.4, places=4)
        self.assertEqual({round(p.size, 4) for p in blocks.found(pin) if p.kind == "pin"}, {6.35})

    def test_a_length_to_start_with_in_the_sizes_units(self):
        self.assertAlmostEqual(library.length_to_start("Dowel pin", "6 mm"), 20)
        self.assertAlmostEqual(library.length_to_start("Dowel pin", "1/4 in"), 0.75 * 25.4)
        self.assertAlmostEqual(library.length_to_start("Socket head screw", "M6"), 20)
        self.assertAlmostEqual(library.length_to_start("Socket head screw", "1/4"), 0.75 * 25.4)
        self.assertIsNone(library.length_to_start("Washer", "M6"))

    def test_a_nut_a_washer_a_pin_a_bearing(self):
        nut = library.make(self.doc, "Hex nut", "M6")
        self.assertIn("threaded hole", self.kinds(nut))
        self.assertAlmostEqual(nut.Shape.BoundBox.ZLength, 5.2, places=4)
        washer = library.make(self.doc, "Washer", "M6")
        self.assertEqual(self.kinds(washer).count("hole"), 2, "open on both sides")
        pin = library.make(self.doc, "Dowel pin", "6 mm", length=20)
        self.assertEqual(self.kinds(pin), ["pin", "pin"])
        bearing = library.make(self.doc, "Ball bearing", "608")
        sizes = sorted({(p.kind, round(p.size, 3)) for p in blocks.found(bearing)})
        self.assertEqual(sizes, [("hole", 8.0), ("pin", 22.0)], "its bore takes a shaft; it goes in a housing")

    def test_a_spur_gear(self):
        gear = library.make(self.doc, "Spur gear", "module 1", teeth=24)
        self.assertEqual(gear.Label, "Spur gear module 1, 24 teeth")
        box = gear.Shape.BoundBox
        self.assertAlmostEqual(box.XLength, 26, delta=0.3, msg="24 teeth of module 1: 26 mm over the tips")
        self.assertIn("hole", self.kinds(gear))

    def test_making_a_part_says_nothing_went_wrong(self):
        """A screw's head was a pad made before its sketch: FreeCAD said "Head: No object linked" (in red, as an
        error) while it was made, and the user took their screws for failed (2026-12-05)."""
        for item, size in (("Socket head screw", "1/4"), ("Hex nut", "M6"), ("Washer", "M6"),
                           ("Ball bearing", "608"), ("Dowel pin", "1/4 in"), ("Spur gear", "module 1")):
            length = library.length_to_start(item, size)
            said = console.said_during(lambda: library.make(self.doc, item, size, length=length))
            self.assertNotIn("No object linked", said, f"making a {item.lower()} {size}")

    def test_mistakes(self):
        with self.assertRaisesRegex(ValueError, "comes in"):
            library.make(self.doc, "Hex nut", "M7")
        with self.assertRaisesRegex(ValueError, "library's parts"):
            library.make(self.doc, "Rivet", "M6")


class Placing(_Design, unittest.TestCase):
    def test_one_at_each_point_of_a_sketch(self):
        sketch = self.plate.newObject("Sketcher::SketchObject", "Spots")
        sketch.AttachmentSupport = [(self.plate.Origin.OriginFeatures[3], "")]
        sketch.MapMode = "FlatFace"
        sketch.AttachmentOffset = FreeCAD.Placement(V(0, 0, 10), FreeCAD.Rotation())
        for x in (10, 30, 50):
            sketch.addGeometry(Part.Point(V(x, 20, 0)))
        self.doc.recompute()
        points, normal = library.sketch_points(sketch)
        made = library.insert(self.doc, "Dowel pin", "4 mm", length=8, at=[(p, normal * -1) for p in points])
        self.assertEqual(len(made), 3)
        for part, x in zip(made, (10, 30, 50)):
            box = part.Shape.BoundBox
            self.assertAlmostEqual(box.Center.x, x, places=4)
            self.assertAlmostEqual(box.ZMax, 10, places=4, msg="its end on the face, going in")

    def test_at_a_fitting_point_it_snaps(self):
        nut = library.make(self.doc, "Hex nut", "M6")
        nut.Placement.Base = V(100, 0, 0)
        self.doc.recompute()
        (mouth,) = [p for p in blocks.found(nut) if p.kind == "threaded hole" and p.direction.z > 0]
        (screw,) = library.insert(self.doc, "Socket head screw", "M6", length=12, at=[(mouth.origin, DOWN)])
        self.assertEqual([j.JointType for j in self.joined(screw, nut)], ["Fixed"])

    def test_beside_the_design_with_nowhere_given(self):
        (washer,) = library.insert(self.doc, "Washer", "M8")
        self.assertTrue(library.is_library_part(washer))

    def test_the_users_own(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        original = library.folder
        library.folder = lambda: folder
        self.addCleanup(setattr, library, "folder", original)
        blocks.place(self.plate, "groove", self.plate.Tip, "Face6", size=3)
        path = library.save(self.plate, "My plate")
        self.assertEqual(library.own_parts(), {"My plate": path})
        other = FreeCAD.newDocument("LibraryOther")
        self.addCleanup(FreeCAD.closeDocument, other.Name)
        assembly.new_part(other).newObject("PartDesign::AdditiveBox", "Shape")
        other.recompute()
        (copy,) = assembly.insert(other, path, link=False)
        self.assertEqual([(p.kind, p.size) for p in blocks.placed(copy)], [("groove", 3)], "its points come along")


class Holes(_Design, unittest.TestCase):
    def screw_on_top(self, how="threaded", flush=True, size="M6", length=12):
        screw = library.make(self.doc, "Socket head screw", size, length=length)
        hole = holes_for.make(self.plate, screw, V(30, 20, 10), DOWN, how=how, flush=flush)
        self.assertTrue(hole.isValid(), hole.getStatusString())
        return screw, hole

    def test_a_screw_cuts_its_threaded_hole_head_flush(self):
        screw, hole = self.screw_on_top()
        self.assertTrue(hole.Threaded)
        self.assertEqual(hole.ThreadSize, "M6x1.0")
        self.assertEqual(hole.HoleCutType, "Counterbore")
        self.assertAlmostEqual(hole.HoleCutDiameter.Value, 11, places=6)
        self.assertAlmostEqual(hole.HoleCutDepth.Value, 6, places=6)
        self.assertAlmostEqual(screw.Shape.BoundBox.ZMax, 10, places=4, msg="its head flush with the top")
        self.assertAlmostEqual(screw.Shape.BoundBox.ZMin, -8, places=4, msg="its thread 12 mm down from the head")
        self.assertEqual([j.JointType for j in self.joined(screw, self.plate)], ["Fixed"], "fastened")

    def test_a_clearance_hole(self):
        screw, hole = self.screw_on_top(how="clearance", flush=False)
        self.assertFalse(hole.Threaded)
        self.assertAlmostEqual(hole.Diameter.Value, 6.6, places=6)
        self.assertEqual(hole.DepthType, "ThroughAll")
        self.assertAlmostEqual(screw.Shape.BoundBox.ZMin, 10 - 12, places=4)
        self.assertAlmostEqual(screw.Shape.BoundBox.ZMax, 16, places=4, msg="the head on the face")
        self.assertEqual([j.JointType for j in self.joined(screw, self.plate)], ["Revolute"], "it turns in it")

    def test_a_pin_cuts_its_hole_as_deep_as_it_is_long(self):
        pin = library.make(self.doc, "Dowel pin", "6 mm", length=8)
        hole = holes_for.make(self.plate, pin, V(15, 20, 10), DOWN)
        self.assertTrue(hole.isValid(), hole.getStatusString())
        self.assertAlmostEqual(hole.Diameter.Value, 6, places=6)
        self.assertAlmostEqual(hole.Depth.Value, 8, places=6)
        self.assertAlmostEqual(pin.Shape.BoundBox.ZMax, 10, places=4, msg="flush")

    def test_an_inch_pin_cuts_its_hole(self):
        pin = library.make(self.doc, "Dowel pin", "1/4 in", length=0.375 * 25.4)
        hole = holes_for.make(self.plate, pin, V(15, 20, 10), DOWN)
        self.assertTrue(hole.isValid(), hole.getStatusString())
        self.assertAlmostEqual(hole.Diameter.Value, 6.35, places=6)
        self.assertAlmostEqual(hole.Depth.Value, 0.375 * 25.4, places=6)
        self.assertAlmostEqual(pin.Shape.BoundBox.ZMax, 10, places=4, msg="flush")

    def test_the_hole_follows_the_screw(self):
        screw, hole = self.screw_on_top()
        library.resize(screw, size="M8", length=14)
        self.doc.recompute()
        self.assertEqual(screw.Label, "Socket head screw M8 x 14 mm")
        self.assertEqual(hole.ThreadSize, "M8x1.25")
        self.assertAlmostEqual(hole.HoleCutDiameter.Value, 14, places=6)
        self.assertAlmostEqual(hole.HoleCutDepth.Value, 8, places=6)
        self.assertTrue(hole.isValid(), hole.getStatusString())
        self.assertAlmostEqual(screw.Shape.BoundBox.ZMax, 10, places=4, msg="still flush")

    def test_screws_at_a_sketchs_corners_each_stay_in_their_own_hole(self):
        """The user's four 1/4 in screws with clearance holes (the try-out, 2026-12-05): two ended up in one hole and
        one hole was left empty. Each joint kept its hole's edge as the plate's feature then ("Hole002.Edge12"),
        which FreeCAD reads as the plate's edge 12 whatever the plate has become: the next hole renumbered it."""
        plate = self.inch_plate()
        corners = [V(12.7, 12.7, 12.7), V(88.9, 12.7, 12.7), V(88.9, 50.8, 12.7), V(12.7, 50.8, 12.7)]
        screws = []
        for at in corners:
            screw = library.make(self.doc, "Socket head screw", "1/4", length=0.75 * library.IN)
            holes_for.make(plate, screw, at, DOWN, how="clearance")
            screws.append(screw)
        self.doc.recompute()
        for at, screw in zip(corners, screws):
            middle = screw.Shape.BoundBox.Center
            self.assertLess(math.hypot(middle.x - at.x, middle.y - at.y), 1e-3, f"{screw.Label} is at {middle}, not {at}")

    def test_a_hole_made_for_a_part_warns_of_nothing(self):
        """Its record of what it was made for (a part outside the plate) made FreeCAD warn "Hole links are out of
        scope" at every recompute: the user saw it pop up inserting dowel pins (2026-12-05)."""
        screw, hole = self.screw_on_top(how="clearance")

        def again():
            hole.touch()
            self.doc.recompute()

        self.assertNotIn("out of scope", console.said_during(again))

    def inch_plate(self):
        """The plate as the user's practice one: 4 x 2.5 x 1/2 in (grounded once a second part makes the design an
        assembly)."""
        box = next(f for f in self.plate.Group if f.TypeId == "PartDesign::AdditiveBox")
        box.Length, box.Width, box.Height = 4 * library.IN, 2.5 * library.IN, 0.5 * library.IN
        self.doc.recompute()
        return self.plate

    def test_mistakes(self):
        nut = library.make(self.doc, "Hex nut", "M6")
        with self.assertRaisesRegex(ValueError, "makes no hole"):
            holes_for.make(self.plate, nut, V(30, 20, 10), DOWN)
        screw = library.make(self.doc, "Socket head screw", "M6", length=10)
        with self.assertRaisesRegex(ValueError, "not a pin"):
            holes_for.make(self.plate, screw, V(30, 20, 10), DOWN, how="pin")


if __name__ == "__main__":
    unittest.main()
