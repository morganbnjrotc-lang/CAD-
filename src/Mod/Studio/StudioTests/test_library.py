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
from StudioTests.support import dome_cut
from studio.services import assembly, blocks, fasten, holes_for, joints, library

V = FreeCAD.Vector
UP, DOWN = V(0, 0, 1), V(0, 0, -1)


class _Design:
    AT = V(25.4, 25.4, 12.7)  # 1 in in from a corner, on the user's practice plate's top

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

    def inch_plate(self):
        """The plate as the user's practice one: 4 x 2.5 x 1/2 in (grounded once a second part makes the design an
        assembly)."""
        box = next(f for f in self.plate.Group if f.TypeId == "PartDesign::AdditiveBox")
        box.Length, box.Width, box.Height = 4 * library.IN, 2.5 * library.IN, 0.5 * library.IN
        self.doc.recompute()
        return self.plate

    def stub(self, radius):
        """A stub of `radius` standing on the plate's top at (30, 20), as the crankshaft's for its gear (engine
        batch 9). Returns where its end is."""
        pin = self.plate.newObject("PartDesign::AdditiveCylinder", "Stub")
        pin.Radius, pin.Height = radius, 8
        pin.Placement.Base = V(30, 20, 10)
        self.doc.recompute()
        return V(30, 20, 18)

    def threaded_shaft(self, wheel=0.5):
        """A shaft of the design's own, not the library's: 3/8 in across, 1 in long, standing on the plate's top at AT,
        its top 3/8 in threaded 3/8-24 (UNF), as the engine's crankshaft's end (batch 8); a wheel `wheel` in thick on
        it against the plate, as the flywheel. Returns the shaft and the wheel."""
        from studio.services import shaft_threads

        self.inch_plate()
        shaft = assembly.new_part(self.doc)
        rod = shaft.newObject("PartDesign::AdditiveCylinder", "Shaft")
        rod.Radius, rod.Height = 0.1875 * library.IN, 1.0 * library.IN
        self.doc.recompute()
        face = next(f"Face{n}" for n, f in enumerate(rod.Shape.Faces, 1) if f.Surface.TypeId == "Part::GeomCylinder")
        thread = shaft_threads.make(shaft, rod, face, "inches")
        shaft_threads.set_size(thread, "UNF", "3/8")
        thread.FullLength, thread.Length = False, 0.375 * library.IN
        thread.Reversed = True  # at the top: a plain pin's starts at the end its face lists last, here the bottom
        shaft.Placement.Base = _Design.AT
        hub = assembly.new_part(self.doc)
        ring = hub.newObject("PartDesign::AdditiveCylinder", "Ring")
        ring.Radius, ring.Height = 0.75 * library.IN, wheel * library.IN
        bore = hub.newObject("PartDesign::SubtractiveCylinder", "Bore")
        bore.Radius, bore.Height = 0.1875 * library.IN, wheel * library.IN
        hub.Placement.Base = _Design.AT
        self.doc.recompute()
        return shaft, hub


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

    def test_a_countersunk_screw(self):
        """The user, 2026-12-04 (#19): a screw should offer countersunk or not. A socket head doesn't sit in a
        countersink: a countersunk (flat head) screw does, ISO 10642's, its head a 90° cone, its length overall as
        the standard measures it."""
        screw = library.make(self.doc, "Countersunk screw", "M6", length=16)
        self.assertEqual(screw.Label, "Countersunk screw M6 x 16 mm")
        box = screw.Shape.BoundBox
        self.assertAlmostEqual(box.ZMin, -3.72, places=4, msg="the head's cone under z = 0")
        self.assertAlmostEqual(box.ZMax, 16 - 3.72, places=4, msg="16 mm overall")
        self.assertAlmostEqual(box.XLength, 13.44, places=4, msg="the head 13.44 mm across")
        (thread,) = [p for p in blocks.found(screw) if p.kind == "screw"]
        self.assertAlmostEqual(thread.size, 6, places=6)
        self.assertLess(thread.origin.Length, 1e-6, "where the thread starts, under the head")
        self.assertAlmostEqual(thread.depth, 16 - 3.72, places=4)

    def test_an_inch_countersunk_screw(self):
        """ASME B18.3's flat head: an 82° head, 0.531 in across for 1/4."""
        screw = library.make(self.doc, "Countersunk screw", "1/4", length=0.75 * library.IN)
        self.assertEqual(screw.Label, "Countersunk screw 1/4 x 0.75 in")
        k = (0.531 - 0.25) / 2 / math.tan(math.radians(41)) * library.IN
        self.assertAlmostEqual(screw.Shape.BoundBox.ZMin, -k, places=4)
        self.assertAlmostEqual(screw.Shape.BoundBox.XLength, 0.531 * library.IN, places=4)
        self.assertIn("Countersunk screw", library.items())
        self.assertEqual(library.items()["Countersunk screw"], library.items()["Socket head screw"],
                         "the same sizes: a nut or washer fits either")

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

    def test_an_inch_spur_gear(self):
        """The user's try of engine batch 9 (POLISH #156): "some imperial sized spur gears would be nice". Inch gears
        go by diametral pitch, teeth an inch of pitch diameter: 32 DP, 16 teeth, 1/2 in across its pitch circle."""
        gear = library.make(self.doc, "Spur gear", "32 DP", teeth=16)
        self.assertEqual(gear.Label, "Spur gear 32 DP, 16 teeth")
        box = gear.Shape.BoundBox
        self.assertAlmostEqual(box.XLength, 0.5625 * library.IN, delta=0.01 * library.IN, msg="18/32 in over the tips")
        self.assertAlmostEqual(box.ZLength, 0.25 * library.IN, places=4, msg="a 1/4 in face")
        bore = next(p for p in blocks.found(gear) if p.kind == "hole")
        self.assertAlmostEqual(bore.size / (library.IN / 32), round(bore.size / (library.IN / 32)), places=6, msg="in 32nds")
        self.assertEqual(library.units_of("32 DP"), "inches")
        from studio.services import interactions

        self.assertAlmostEqual(interactions.pitch_of(gear), 0.5 * library.IN, places=6)

    def test_a_compression_spring(self):
        """The user's try of engine batch 9 (POLISH #157): "will the springs be springy?" The tappet's spring was a
        Helix in the tappet, and went up and down with it. A spring of its own sits on one part and is squashed by
        another (Play, studio.services.play): its size is its outside diameter, its length its free length."""
        spring = library.make(self.doc, "Compression spring", "3/8 in", length=0.5 * library.IN)
        self.assertEqual(spring.Label, "Compression spring 3/8 in x 0.5 in")
        box = spring.Shape.optimalBoundingBox()  # a helix's BoundBox is its curve's control points': loose
        self.assertAlmostEqual(box.XLength, 0.375 * library.IN, delta=0.002 * library.IN, msg="3/8 across")
        self.assertAlmostEqual(box.ZMin, 0, places=4, msg="from where it sits")
        self.assertAlmostEqual(box.ZLength, 0.5 * library.IN, places=3, msg="its free length")
        self.assertTrue(spring.Shape.isValid())
        self.assertEqual(len(spring.Shape.Solids), 1)
        self.assertEqual(library.length_to_start("Compression spring", "3/8 in"), library.LENGTH_INCH)

    def test_a_spring_of_any_length_is_whole(self):
        """The engine's springs, squeezed into their room (0.46 and 0.38 in), had their top seat fail: the app draws a
        part by its last feature, and they were drawn as nothing (engine batch 10, POLISH #167)."""
        broken = []
        for hundredths in range(12, 101, 2):
            spring = library.make(self.doc, "Compression spring", "1/4 in", length=hundredths / 100 * library.IN)
            self.doc.recompute()
            failed = [f.Label for f in spring.Group if "Invalid" in f.State]
            if failed or spring.Tip.Shape.isNull() or len(spring.Tip.Shape.Solids) != 1:
                broken.append((hundredths, failed))
        self.assertEqual(broken, [], "(hundredths of an inch long, its features that failed)")

    def test_a_spring_put_on_a_part_is_held_where_it_was_put(self):
        top = V(30, 20, 10)  # the middle of the plate's top
        (spring,) = library.insert(self.doc, "Compression spring", "1/4 in", length=0.5 * library.IN,
                                   at=[(top, DOWN, self.plate)])
        self.assertEqual(len(self.joined(spring, self.plate)), 1, "held to the plate it was put on")
        self.assertAlmostEqual(spring.Shape.optimalBoundingBox().ZMin, top.z, places=3, msg="sitting on it")
        self.assertAlmostEqual(spring.Shape.optimalBoundingBox().Center.x, top.x, delta=0.05)
        self.assertEqual(assembly.assembly_of(self.doc).solve(), 0)
        self.assertAlmostEqual(spring.Shape.optimalBoundingBox().ZMin, top.z, places=3, msg="still there, solved")

    def bridge(self, height):
        """A grounded bar across the plate's middle, its underside `height` above the plate's top."""
        bar = assembly.new_part(self.doc)
        box = bar.newObject("PartDesign::AdditiveBox", "Shape")
        box.Length, box.Width, box.Height = 60, 10, 5
        self.doc.recompute()
        bar.Placement.Base = V(0, 15, 10 + height)
        self.doc.recompute()
        return bar

    def test_a_spring_longer_than_its_room_is_squeezed_into_it(self):
        """The engine's tappet spring goes between the tappet's foot and the guide's arm above it (engine batch 10):
        put on the foot, it reaches up to the arm, squeezed (its free length kept, for Play); a newcomer can't know
        how far that is."""
        self.bridge(12)
        top = V(30, 20, 10)
        (spring,) = library.insert(self.doc, "Compression spring", "1/4 in", length=0.75 * library.IN,
                                   at=[(top, DOWN, self.plate)])
        box = spring.Shape.optimalBoundingBox()
        self.assertAlmostEqual(box.ZMin, 10, places=3, msg="sitting on the plate")
        self.assertAlmostEqual(box.ZMax, 22, places=3, msg="up to the bar's underside")
        self.assertAlmostEqual(library.free_length(spring), 0.75 * library.IN, places=6)
        self.assertEqual(spring.Label, "Compression spring 1/4 in x 0.75 in", "named by its free length")

    def test_a_spring_shorter_than_its_room_keeps_its_length(self):
        self.bridge(30)
        (spring,) = library.insert(self.doc, "Compression spring", "1/4 in", length=20,
                                   at=[(V(30, 20, 10), DOWN, self.plate)])
        self.assertAlmostEqual(spring.Shape.optimalBoundingBox().ZMax, 30, places=3)

    def test_a_spring_put_on_a_round_face_goes_round_its_middle(self):
        """The tappet's foot is round, its stem up its middle: a click anywhere on the foot's top puts the spring
        round the stem, not through it."""
        boss = assembly.new_part(self.doc)
        disc = boss.newObject("PartDesign::AdditiveCylinder", "Disc")
        disc.Radius, disc.Height = 6, 2
        stem = boss.newObject("PartDesign::AdditiveCylinder", "Stem")
        stem.Radius, stem.Height = 1.5, 20
        self.doc.recompute()
        boss.Placement.Base = V(30, 20, 10)  # on the plate's top
        self.doc.recompute()
        clicked = V(34, 21, 12)  # on the disc's top, off to the side
        (spring,) = library.insert(self.doc, "Compression spring", "6 mm", length=10, at=[(clicked, DOWN, boss)])
        box = spring.Shape.optimalBoundingBox()
        self.assertAlmostEqual(box.Center.x, 30, delta=0.05, msg="round the stem")
        self.assertAlmostEqual(box.Center.y, 20, delta=0.05, msg="round the stem")
        self.assertAlmostEqual(box.ZMin, 12, places=3)
        self.assertEqual(len(self.joined(spring, boss)), 1)

    def test_a_spring_put_where_the_view_says_sits_on_the_face(self):
        """A point picked in the view is a hair off the face (the view's numbers are short): on the engine's tappet
        foot the spring stood 0.001 mm above it, held to nothing, and off its middle (engine batch 10)."""
        boss = self.stemmed_disc()
        clicked = V(34, 21, 12 + 4e-4)
        (spring,) = library.insert(self.doc, "Compression spring", "6 mm", length=10, at=[(clicked, DOWN, boss)])
        box = spring.Shape.optimalBoundingBox()
        self.assertAlmostEqual(box.Center.x, 30, delta=0.05, msg="round the stem")
        self.assertAlmostEqual(box.ZMin, 12, places=5, msg="on the face")
        self.assertEqual(len(self.joined(spring, boss)), 1, "held to it")

    def test_a_spring_put_on_a_copy_is_held_to_the_copy(self):
        """The engine's exhaust tappet is the intake one's copy (Clone): its spring goes on its own foot."""
        boss = self.stemmed_disc()
        copy = assembly.another(boss)
        at = copy.Placement.multVec(V(4, 1, 2))  # on the copy's disc's top
        (spring,) = library.insert(self.doc, "Compression spring", "6 mm", length=10, at=[(at, DOWN, copy)])
        box = spring.Shape.optimalBoundingBox()
        middle = copy.Placement.multVec(V(0, 0, 2))
        self.assertAlmostEqual(box.Center.x, middle.x, delta=0.05)
        self.assertAlmostEqual(box.Center.y, middle.y, delta=0.05)
        self.assertEqual(len(self.joined(spring, copy)), 1, "held to the copy")
        self.assertEqual(len(self.joined(spring, boss)), 0, "not to the original")

    def stemmed_disc(self):
        """A round part on the plate's top: a disc 12 across, 2 thick, a stem 3 across up its middle."""
        boss = assembly.new_part(self.doc)
        disc = boss.newObject("PartDesign::AdditiveCylinder", "Disc")
        disc.Radius, disc.Height = 6, 2
        stem = boss.newObject("PartDesign::AdditiveCylinder", "Stem")
        stem.Radius, stem.Height = 1.5, 20
        self.doc.recompute()
        boss.Placement.Base = V(30, 20, 10)
        self.doc.recompute()
        return boss

    def test_making_a_part_says_nothing_went_wrong(self):
        """A screw's head was a pad made before its sketch: FreeCAD said "Head: No object linked" (in red, as an
        error) while it was made, and the user took their screws for failed (2026-12-05)."""
        for item, size in (("Socket head screw", "1/4"), ("Hex nut", "M6"), ("Washer", "M6"),
                           ("Ball bearing", "608"), ("Dowel pin", "1/4 in"), ("Spur gear", "module 1")):
            length = library.length_to_start(item, size)
            said = console.said_during(lambda: library.make(self.doc, item, size, length=length))
            self.assertNotIn("No object linked", said, f"making a {item.lower()} {size}")

    def test_a_parts_sketches_are_hidden(self):
        """The user saw no screw (2026-12-05: "the screw is not physically appearing"), only two flat discs where it
        should be: its sketches, which the app draws filled, left showing."""
        for item, size in (("Socket head screw", "1/4"), ("Hex nut", "M6"), ("Washer", "M6"), ("Ball bearing", "608"),
                           ("Spur gear", "module 1")):
            part = library.make(self.doc, item, size, length=library.length_to_start(item, size))
            shown = [o.Name for o in part.Group if o.TypeId == "Sketcher::SketchObject" and o.Visibility]
            self.assertEqual(shown, [], f"a {item.lower()}'s sketches showing")
            self.assertTrue(part.Tip.Visibility, f"a {item.lower()}'s shape showing")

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

    def seat(self):
        """A bearing's seat in the plate's top: 28 across, 8 deep, at (30, 20), a 12.7 hole on through."""
        for radius, height, z in ((14, 8, 2), (6.35, 10, 0)):
            cut = self.plate.newObject("PartDesign::SubtractiveCylinder", "Seat")
            cut.Radius, cut.Height = radius, height
            cut.Placement.Base = V(30, 20, z)
        self.doc.recompute()

    def test_a_bearing_on_its_seats_floor_goes_into_the_seat(self):
        # engine batch 7 (POLISH #98): the bearing went where the seat's floor was clicked, into the metal
        self.seat()
        (bearing,) = library.insert(self.doc, "Ball bearing", "6001", at=[(V(40, 20, 2), DOWN, self.plate)])
        box = bearing.Shape.BoundBox
        self.assertAlmostEqual(box.Center.x, 30, places=4, msg="on the seat's axis")
        self.assertAlmostEqual(box.Center.y, 20, places=4)
        self.assertAlmostEqual(box.ZMin, 2, places=4, msg="down on the floor")
        self.assertAlmostEqual(box.ZMax, 10, places=4, msg="flush with the top")
        self.assertEqual([j.JointType for j in self.joined(bearing, self.plate)], ["Fixed"], "pressed in")

    def test_a_bearing_on_the_face_beside_its_seat_goes_into_it(self):
        self.seat()
        (bearing,) = library.insert(self.doc, "Ball bearing", "6001", at=[(V(48, 20, 10), DOWN, self.plate)])
        self.assertAlmostEqual(bearing.Shape.BoundBox.Center.x, 30, places=4)
        self.assertAlmostEqual(bearing.Shape.BoundBox.ZMin, 2, places=4)

    def test_a_gear_its_bore_fits_on_the_stub_picked(self):
        end = self.stub(2.0)  # a 16-tooth gear's 4 mm bore
        (gear,) = library.insert(self.doc, "Spur gear", "module 1", teeth=16, at=[(end, DOWN, self.plate)])
        self.assertEqual(len(self.joined(gear, self.plate)), 1)
        self.assertEqual(library.loose([gear]), [])

    def test_one_that_fits_nothing_where_it_was_put_is_said_loose(self):
        # engine batch 9: 16 typed into Teeth made a 120-tooth gear, its 5 mm bore too big for the crankshaft's
        # 4 mm stub; it went in at the spot joined to nothing, and the panel said only "Inserted 1"
        end = self.stub(2.0)
        (gear,) = library.insert(self.doc, "Spur gear", "module 1", teeth=120, at=[(end, DOWN, self.plate)])
        self.assertEqual(self.joined(gear, self.plate), [])
        self.assertEqual(library.loose([gear]), [gear])

    def test_beside_the_design_with_nowhere_given(self):
        (washer,) = library.insert(self.doc, "Washer", "M8")
        self.assertTrue(library.is_library_part(washer))
        # engine batch 7 (POLISH #107): the back bearing, put in with nothing picked, was at the origin inside the
        # crankcase, where nobody could see it, let alone click it for its joint
        self.assertGreater(washer.Shape.BoundBox.XMin, self.plate.Shape.BoundBox.XMax, "past the design, as it says")
        (pin,) = library.insert(self.doc, "Dowel pin", "4 mm", length=8)
        self.assertGreater(pin.Shape.BoundBox.XMin, washer.Shape.BoundBox.XMax, "and the next past that")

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

    def test_one_from_a_saved_design(self):
        # engine batch 11, step 55 (POLISH #182): the piston, picked in the saved engine, Save to Library: nothing
        # kept and nothing said. FreeCAD wouldn't copy a part of a saved design into the library's new, unsaved file
        # ("Document must be saved at least once before link to external objects").
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        original = library.folder
        library.folder = lambda: folder
        self.addCleanup(setattr, library, "folder", original)
        elsewhere = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, elsewhere, True)
        # the engine links a part from another file (its spark plug)
        other = FreeCAD.newDocument(f"Plug_{uuid.uuid4().hex[:8]}")
        self.addCleanup(lambda: FreeCAD.closeDocument(other.Name) if other.Name in FreeCAD.listDocuments() else None)
        plug = other.addObject("Part::Box", "Plug")
        other.recompute()
        other.saveAs(os.path.join(elsewhere, "Plug.FCStd"))
        design = os.path.join(elsewhere, "Design.FCStd")
        self.doc.saveAs(design)
        link = self.doc.addObject("App::Link", "Link")
        link.LinkedObject = plug
        self.doc.recompute()
        self.doc.save()
        volume, name = self.plate.Shape.Volume, self.plate.Name
        FreeCAD.closeDocument(self.doc.Name)
        self.doc = FreeCAD.openDocument(design)  # the design as it's opened from its file
        path = library.save(self.doc.getObject(name), "Plate")
        self.assertEqual(library.own_parts(), {"Plate": path})
        kept = FreeCAD.openDocument(path, hidden=True)
        self.addCleanup(FreeCAD.closeDocument, kept.Name)
        (body,) = [o for o in kept.Objects if o.TypeId == "PartDesign::Body"]
        self.assertAlmostEqual(body.Shape.Volume, volume, places=6)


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

    def test_beside_a_dome(self):
        # the user's engine head (2026-12-12): Library made nothing, "undefined curve type", from its dome's point
        dome_cut(self.plate, V(10, 20, 10), 4)
        screw, hole = self.screw_on_top()
        self.assertTrue(hole.Threaded)
        self.assertAlmostEqual(screw.Shape.BoundBox.ZMax, 10, places=4, msg="its head flush with the top")
        self.assertEqual([j.JointType for j in self.joined(screw, self.plate)], ["Fixed"], "fastened")

    def test_a_clearance_hole(self):
        screw, hole = self.screw_on_top(how="clearance", flush=False)
        self.assertFalse(hole.Threaded)
        self.assertAlmostEqual(hole.Diameter.Value, 6.6, places=6)
        self.assertEqual(hole.DepthType, "ThroughAll")
        self.assertAlmostEqual(screw.Shape.BoundBox.ZMin, 10 - 12, places=4)
        self.assertAlmostEqual(screw.Shape.BoundBox.ZMax, 16, places=4, msg="the head on the face")
        self.assertEqual([j.JointType for j in self.joined(screw, self.plate)], ["Revolute"], "it turns in it")

    def test_an_inch_screw_turns_in_its_clearance_hole(self):
        """An inch clearance hole is 1/32 in bigger than its screw; the snap's fit (a tenth) never joined them, so the
        user's 1/4 in screws in clearance holes were held by nothing (found 2026-12-06)."""
        screw, hole = self.screw_on_top(how="clearance", size="1/4", length=0.5 * library.IN)
        self.assertEqual([j.JointType for j in self.joined(screw, self.plate)], ["Revolute"], "it turns in it")
        big = library.make(self.doc, "Socket head screw", "M12", length=20)
        hole = holes_for.make(self.plate, big, V(10, 20, 10), DOWN, how="clearance", flush=False)
        self.assertTrue(hole.isValid(), hole.getStatusString())
        self.assertEqual([j.JointType for j in self.joined(big, self.plate)], ["Revolute"], "M12's 13.5 mm too")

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

    def test_a_countersunk_screw_sits_flush_in_its_countersink(self):
        screw = library.make(self.doc, "Countersunk screw", "M6", length=16)
        hole = holes_for.make(self.plate, screw, V(30, 20, 10), DOWN, how="clearance")
        self.assertTrue(hole.isValid(), hole.getStatusString())
        self.assertEqual(hole.HoleCutType, "Countersink")
        self.assertAlmostEqual(hole.HoleCutCountersinkAngle.Value, 90, places=6)
        self.assertAlmostEqual(hole.HoleCutDiameter.Value, 13.44, places=6)
        self.assertAlmostEqual(screw.Shape.BoundBox.ZMax, 10, places=4, msg="its head flush with the top")
        self.assertAlmostEqual(screw.Shape.BoundBox.ZMin, -6, places=4, msg="16 mm overall, from the top")
        self.assertLess(screw.Shape.common(self.plate.Shape).Volume, 1e-3, "its head fits its countersink")
        self.assertEqual([j.JointType for j in self.joined(screw, self.plate)], ["Revolute"], "it turns in it")

    def test_a_countersunk_screw_in_a_threaded_hole(self):
        screw = library.make(self.doc, "Countersunk screw", "1/4", length=0.5 * library.IN)
        hole = holes_for.make(self.plate, screw, V(30, 20, 10), DOWN, how="threaded")
        self.assertTrue(hole.isValid(), hole.getStatusString())
        self.assertTrue(hole.Threaded)
        self.assertEqual(hole.HoleCutType, "Countersink")
        self.assertAlmostEqual(hole.HoleCutCountersinkAngle.Value, 82, places=6)
        self.assertAlmostEqual(screw.Shape.BoundBox.ZMax, 10, places=4, msg="flush")
        self.assertEqual([j.JointType for j in self.joined(screw, self.plate)], ["Fixed"], "fastened")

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

    def test_screws_saved_before_the_fix_stay_in_their_holes(self):
        """Polish #29: joints saved before 2026-12-05 (ADR 0033) name the plate's edges through its features
        ("Hole001.Edge12"), and went on jumping to other holes as the plate got new ones. Opened, the design's joints
        are put as FreeCAD's own have them, then they follow the plate. A screw saved where it should be (its joint
        through the plate's last feature then), then three more holes: it went to another one."""
        plate = self.inch_plate()
        corners = [V(12.7, 12.7, 12.7), V(88.9, 12.7, 12.7), V(88.9, 50.8, 12.7), V(12.7, 50.8, 12.7)]
        original = joints._by_part
        joints._by_part = lambda part, element: element  # the joints as Studio made them before
        try:
            screws = [self.corner_screw(plate, at) for at in corners[:1]]
        finally:
            joints._by_part = original
        self.assertTrue(any("." in sub for j in self.joints() for sub in j.Reference2[1] + j.Reference1[1]),
                        "made the old way, through the plate's features")
        self.assertLess(math.hypot(screws[0].Shape.BoundBox.Center.x - corners[0].x,
                                   screws[0].Shape.BoundBox.Center.y - corners[0].y), 1e-3, "where it should be, saved")
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        path = os.path.join(folder, "old screws.FCStd")
        self.doc.saveAs(path)
        names, plate_name = [s.Name for s in screws], plate.Name
        FreeCAD.closeDocument(self.doc.Name)
        self.doc = FreeCAD.openDocument(path)
        plate = self.doc.getObject(plate_name)
        changed = joints.migrate(self.doc)
        self.assertEqual(len(changed), 1, "the screw's joint")
        self.assertFalse(any("." in sub for j in self.joints() for sub in j.Reference2[1] + j.Reference1[1]))
        screws = [self.doc.getObject(n) for n in names] + [self.corner_screw(plate, at) for at in corners[1:]]
        self.doc.recompute()
        assembly.assembly_of(self.doc).solve()
        for at, screw in zip(corners, screws):
            middle = screw.Shape.BoundBox.Center
            self.assertLess(math.hypot(middle.x - at.x, middle.y - at.y), 1e-3, f"{screw.Label} is at {middle}, not {at}")
        self.assertEqual(joints.migrate(self.doc), [], "once is enough")

    def corner_screw(self, plate, at):
        screw = library.make(self.doc, "Socket head screw", "1/4", length=0.75 * library.IN)
        holes_for.make(plate, screw, at, DOWN, how="clearance")
        return screw

    def joints(self):
        made = assembly.assembly_of(self.doc)
        return [j for j in assembly.joint_group(made).Group if hasattr(j, "JointType") and hasattr(j, "Reference1")]

    def test_a_hole_made_for_a_part_warns_of_nothing(self):
        """Its record of what it was made for (a part outside the plate) made FreeCAD warn "Hole links are out of
        scope" at every recompute: the user saw it pop up inserting dowel pins (2026-12-05)."""
        screw, hole = self.screw_on_top(how="clearance")

        def again():
            hole.touch()
            self.doc.recompute()

        self.assertNotIn("out of scope", console.said_during(again))

    def test_mistakes(self):
        nut = library.make(self.doc, "Hex nut", "M6")
        with self.assertRaisesRegex(ValueError, "makes no hole"):
            holes_for.make(self.plate, nut, V(30, 20, 10), DOWN)
        screw = library.make(self.doc, "Socket head screw", "M6", length=10)
        with self.assertRaisesRegex(ValueError, "not a pin"):
            holes_for.make(self.plate, screw, V(30, 20, 10), DOWN, how="pin")


class Through(_Design, unittest.TestCase):
    """A screw or pin through several parts cuts its hole in each (polish #20, the user's play test: "pins and screws
    going through several solids: two plates held together with screws, a cam between them turning on a pin that
    goes through both plates"). The user's 1/4 in sizes: a 1/2 in top plate on a 1/4 in base."""

    IN = library.IN

    def setUp(self):
        super().setUp()
        box = next(f for f in self.plate.Group if f.TypeId == "PartDesign::AdditiveBox")  # the base, grounded
        box.Length, box.Width, box.Height = 4 * self.IN, 2.5 * self.IN, 0.25 * self.IN
        self.top = assembly.new_part(self.doc)
        box = self.top.newObject("PartDesign::AdditiveBox", "Shape")
        box.Length, box.Width, box.Height = 4 * self.IN, 2.5 * self.IN, 0.5 * self.IN
        self.doc.recompute()
        self.top.Placement.Base = V(0, 0, 0.25 * self.IN)
        self.doc.recompute()
        self.at = V(self.IN, self.IN, 0.75 * self.IN)  # on the top plate's top face

    def types(self, a, b):
        return sorted(j.JointType for j in self.joined(a, b))

    def hole_in(self, part, screw):
        return [h for h in holes_for.holes_for(screw) if h.getParentGeoFeatureGroup() == part]

    def test_a_clearance_screw_goes_through_both_plates(self):
        screw = library.make(self.doc, "Socket head screw", "1/4", length=0.75 * self.IN)
        holes_for.make(self.top, screw, self.at, DOWN, how="clearance")
        self.doc.recompute()
        (top,), (base,) = self.hole_in(self.top, screw), self.hole_in(self.plate, screw)
        self.assertTrue(top.isValid() and base.isValid(), (top.getStatusString(), base.getStatusString()))
        self.assertEqual((top.HoleCutType, base.HoleCutType), ("Counterbore", "None"), "the head's in the top one")
        self.assertFalse(base.Threaded)
        for plate in (self.top, self.plate):
            self.assertLess(screw.Shape.common(plate.Shape).Volume, 1e-3, f"nothing of it in {plate.Label}")
        self.assertEqual(self.types(screw, self.top), ["Revolute"])
        self.assertEqual(self.types(screw, self.plate), ["Revolute"], "it turns in both")
        fasten.onto(screw, "Hex nut")  # 1/4 in out of the base: a nut clamps both plates
        self.assertEqual(self.types(screw, self.top), ["Fixed"])
        self.assertEqual(self.types(screw, self.plate), ["Fixed"])

    def test_through_a_plate_with_a_dome(self):
        """Where the screw goes into a plate it passes through is its hole's round edge there, looked for among all
        the plate's edges; the user's dome (2026-12-12) has an edge with no curve."""
        dome_cut(self.plate, V(3 * self.IN, 1.25 * self.IN, 0.25 * self.IN), 3)
        screw = library.make(self.doc, "Socket head screw", "1/4", length=0.75 * self.IN)
        holes_for.make(self.top, screw, self.at, DOWN, how="clearance")
        self.doc.recompute()
        self.assertEqual(self.types(screw, self.plate), ["Revolute"], "it turns in the base too")

    def test_a_threaded_screw_fastens_into_the_last_and_clamps_the_rest(self):
        """Threaded: it threads into the last part it reaches, through a clearance hole in the others, which its head
        then clamps (as a screw holding a plate down)."""
        screw = library.make(self.doc, "Socket head screw", "1/4", length=0.5 * self.IN)
        holes_for.make(self.top, screw, self.at, DOWN, how="threaded")
        self.doc.recompute()
        (top,), (base,) = self.hole_in(self.top, screw), self.hole_in(self.plate, screw)
        self.assertTrue(top.isValid() and base.isValid(), (top.getStatusString(), base.getStatusString()))
        self.assertFalse(top.Threaded, "a clearance hole where it passes")
        self.assertTrue(base.Threaded, "threaded where it fastens")
        self.assertEqual(self.types(screw, self.plate), ["Fixed"], "fastened in the base")
        self.assertEqual(self.types(screw, self.top), ["Fixed"], "the top plate clamped under its head")
        self.assertAlmostEqual(screw.Shape.BoundBox.ZMax, 0.75 * self.IN, places=4, msg="its head flush")

    def test_a_pin_through_two_plates_and_a_cam_between(self):
        """A dowel pin is pressed into the parts it goes through at its ends and what is between turns on it: a cam
        between two plates (the user's play test). Turning in every one, the cam had two turning joints on its way to
        the ground and said "Drag to move"."""
        from studio.services import motion

        self.top.Placement.Base = V(0, 0, 0.75 * self.IN)  # 1/2 in above the base: room for the cam
        cam = assembly.new_part(self.doc)
        disc = cam.newObject("PartDesign::AdditiveCylinder", "Disc")
        disc.Radius, disc.Height = 0.6 * self.IN, 0.25 * self.IN
        self.doc.recompute()
        cam.Placement.Base = V(self.IN + 0.25 * self.IN, self.IN, 0.25 * self.IN)  # its pivot 1/4 in off its middle
        self.doc.recompute()
        pin = library.make(self.doc, "Dowel pin", "1/4 in", length=1.25 * self.IN)
        holes_for.make(self.top, pin, V(self.IN, self.IN, 1.25 * self.IN), DOWN, how="pin")
        self.doc.recompute()
        holes = holes_for.holes_for(pin)
        self.assertEqual(sorted(h.getParentGeoFeatureGroup().Name for h in holes),
                         sorted((self.top.Name, cam.Name, self.plate.Name)))
        self.assertTrue(all(h.isValid() for h in holes))
        for part in (self.top, cam, self.plate):
            self.assertLess(pin.Shape.common(part.Shape).Volume, 1e-3, f"nothing of it in {part.Label}")
        self.assertEqual(self.types(pin, self.plate), ["Fixed"], "pressed into the base")
        self.assertEqual(self.types(pin, self.top), ["Fixed"], "and the top plate")
        self.assertEqual(self.types(pin, cam), ["Revolute"], "the cam turns on it")
        self.assertEqual(motion.how(cam), "turn")

    def test_ctrl_z_of_another_hole_leaves_the_joints_whole(self):
        """The play test (2026-12-06): screws through the top plate into the base, a pin through both, then Ctrl+Z:
        "Broken link" for a screw's joints. A later hole renews an element's inner (mapped) name in the joints naming
        it; when it reads the same ("Edge10") Ctrl+Z doesn't put that back, and the plate as it was can't find it.
        After Ctrl+Z the joints are named again from their elements (`joints.relink`, run by the app)."""
        self.doc.UndoMode = 1
        self.doc.openTransaction("Screws")
        for x in (0.5, 3.5):
            screw = library.make(self.doc, "Socket head screw", "1/4", length=0.5 * self.IN)
            holes_for.make(self.top, screw, V(x * self.IN, self.IN, 0.75 * self.IN), DOWN, how="threaded")
        self.doc.recompute()
        self.doc.commitTransaction()
        self.doc.openTransaction("Pin")
        pin = library.make(self.doc, "Dowel pin", "1/4 in", length=0.75 * self.IN)
        holes_for.make(self.top, pin, V(2 * self.IN, self.IN, 0.75 * self.IN), DOWN, how="pin")
        self.doc.recompute()
        self.doc.commitTransaction()
        self.doc.undo()
        joints.relink(self.doc)

        def recompute():
            self.doc.recompute()
            assembly.assembly_of(self.doc).solve()

        said = console.said_during(recompute)
        self.assertNotIn("Broken link", said, said[-400:])
        made = assembly.assembly_of(self.doc)
        broken = [j.Name for j in assembly.joint_group(made).Group if hasattr(j, "Reference1") and not j.isValid()]
        self.assertEqual(broken, [])

    def test_one_part_as_before(self):
        screw = library.make(self.doc, "Socket head screw", "1/4", length=0.25 * self.IN)  # stays in the top plate
        holes_for.make(self.top, screw, self.at, DOWN, how="threaded")
        self.assertEqual(len(holes_for.holes_for(screw)), 1)
        self.assertEqual(self.types(screw, self.top), ["Fixed"])


class Fastening(_Design, unittest.TestCase):
    """Nuts and washers on a screw (PLAN 5.12; the user, 2026-12-05: "have washers and nuts default to the appropriate
    size when going onto a fastener" and "the nuts/bolts clamp down like they would in real life"): one goes on the
    screw's thread in its size, run down till it seats on the part the screw comes out of (or on a washer or nut
    already there), fastened on the screw; what the screw goes through is then clamped, held fast where it is."""

    IN = library.IN
    AT = V(25.4, 25.4, 12.7)  # 1 in in from a corner, on the plate's top

    def screw_through(self, how="threaded", length=0.75 * library.IN):
        """A 1/4 in screw down into the user's 1/2 in plate, its head flush (counterbored 1/4 in): the screw's thread
        starts 1/4 in down, so a 3/4 in screw comes 1/2 in out of the bottom."""
        self.inch_plate()
        screw = library.make(self.doc, "Socket head screw", "1/4", length=length)
        holes_for.make(self.plate, screw, self.AT, DOWN, how=how)
        self.doc.recompute()
        return screw

    def assertAround(self, part, x, y, msg=""):
        middle = part.Shape.BoundBox.Center
        self.assertLess(math.hypot(middle.x - x, middle.y - y), 1e-4, f"{part.Label} at {middle}: {msg}")

    def types(self, a, b):
        return sorted(j.JointType for j in self.joined(a, b))

    def test_a_nut_goes_on_the_screws_thread_against_the_plate(self):
        screw = self.screw_through()
        nut = fasten.onto(screw, "Hex nut")
        self.assertEqual(library.describe(nut), "Hex nut 1/4", "the screw's size")
        box = nut.Shape.BoundBox
        self.assertAlmostEqual(box.ZMax, 0, places=4, msg="run down tight against the plate's underside")
        self.assertAlmostEqual(box.ZMin, -0.219 * self.IN, places=4)
        self.assertAround(nut, 25.4, 25.4, "on the screw")
        self.assertEqual(self.types(nut, screw), ["Fixed"], "fastened on the screw")
        assembly.assembly_of(self.doc).solve()
        self.assertAlmostEqual(nut.Shape.BoundBox.ZMax, 0, places=4, msg="it stays when the design is solved")

    def test_a_washer_then_a_nut_on_it(self):
        screw = self.screw_through()
        washer = fasten.onto(screw, "Washer")
        self.assertEqual(library.describe(washer), "Washer 1/4")
        self.assertAlmostEqual(washer.Shape.BoundBox.ZMax, 0, places=4, msg="the washer on the plate")
        nut = fasten.onto(screw, "Hex nut")
        self.assertAlmostEqual(nut.Shape.BoundBox.ZMax, -0.065 * self.IN, places=4, msg="the nut on the washer")
        self.assertAround(washer, 25.4, 25.4)

    def test_a_nut_clamps_a_plate_the_screw_turns_in(self):
        """A screw through a clearance hole turns in it (Revolute); with a nut tightened on it the plate is clamped,
        as in real life: the screw's joint with it fastened (Rigid), nothing moved."""
        screw = self.screw_through(how="clearance")
        self.assertEqual(self.types(screw, self.plate), ["Revolute"])
        before = FreeCAD.Placement(screw.Placement)
        fasten.onto(screw, "Hex nut")
        self.assertEqual(self.types(screw, self.plate), ["Fixed"], "clamped: the screw no longer turns in its hole")
        self.assertTrue(screw.Placement.isSame(before, 1e-6), "nothing moved")

    def test_a_countersunk_screw_clamps_a_plate_with_a_dome(self):
        """A countersunk hole's way in is its round edge on the screw's axis, looked for among all the plate's edges
        (its cone opens it, no building block mouth); the user's dome (2026-12-12) has an edge with no curve."""
        self.inch_plate()
        dome_cut(self.plate, V(76.2, 38.1, 12.7), 6)
        screw = library.make(self.doc, "Countersunk screw", "1/4", length=1.0 * self.IN)
        holes_for.make(self.plate, screw, self.AT, DOWN, how="clearance")
        self.doc.recompute()
        fasten.onto(screw, "Hex nut")
        self.assertEqual(self.types(screw, self.plate), ["Fixed"], "clamped: the screw no longer turns in its hole")

    def test_two_plates_clamped_together(self):
        """The user's play-test wish (#20): two plates held together with a screw. A second plate, loose under the
        first with a hole for the screw, is clamped between them by the nut."""
        screw = self.screw_through(how="clearance", length=1.0 * self.IN)
        under = assembly.new_part(self.doc)
        box = under.newObject("PartDesign::AdditiveBox", "Shape")
        box.Length, box.Width, box.Height = 4 * self.IN, 2.5 * self.IN, 0.25 * self.IN
        bore = under.newObject("PartDesign::SubtractiveCylinder", "Bore")
        bore.Radius, bore.Height = 3.6, 0.25 * self.IN
        bore.Placement.Base = V(25.4, 25.4, 0)
        self.doc.recompute()
        under.Placement.Base = V(0, 0, -0.25 * self.IN)
        self.doc.recompute()
        where = FreeCAD.Placement(under.Placement)
        nut = fasten.onto(screw, "Hex nut")
        self.assertAlmostEqual(nut.Shape.BoundBox.ZMax, -0.25 * self.IN, places=4, msg="under the second plate")
        self.assertEqual(self.types(under, screw), ["Fixed"], "the second plate held fast on the screw")
        self.assertTrue(under.Placement.isSame(where, 1e-6), "where it was")

    def test_a_screw_made_again_keeps_its_joints(self):
        """Polish #33: a part made again at another size or length (library.resize) is built anew, so its joints
        named elements of features that were gone: FreeCAD said "Broken link in: Reference2", and a nut on the screw
        lost its hold. Its joints are made again on the new part, where they were."""
        screw = self.screw_through(length=1.0 * self.IN)
        nut = fasten.onto(screw, "Hex nut")
        where = FreeCAD.Placement(nut.Placement)
        said = console.said_during(lambda: library.resize(screw, length=1.25 * self.IN))
        self.doc.recompute()
        self.assertNotIn("Broken link", said, said[-500:])
        self.assertEqual(screw.Label, "Socket head screw 1/4 x 1.25 in")
        self.assertEqual(self.types(screw, self.plate), ["Fixed"], "still fastened in its hole")
        self.assertEqual(self.types(nut, screw), ["Fixed"], "the nut still on it")
        assembly.assembly_of(self.doc).solve()
        self.assertTrue(nut.Placement.isSame(where, 1e-6), f"the nut where it was: {nut.Placement}")
        self.assertAlmostEqual(screw.Shape.BoundBox.ZMax, 12.7, places=4, msg="its head still flush")

    def test_a_screw_too_short_for_a_nut_says_so(self):
        screw = self.screw_through(length=0.375 * self.IN)  # 1/8 in out of the plate; the nut is 0.219 in thick
        with self.assertRaisesRegex(ValueError, r"too short for a 0\.219 in nut"):
            fasten.onto(screw, "Hex nut")
        with self.assertRaisesRegex(ValueError, "is a hex nut or a washer"):
            fasten.onto(screw, "Dowel pin")

    def test_a_nut_goes_on_a_parts_own_thread(self):
        """The engine's flywheel nut (batch 8): the crankshaft's threaded end is no library screw. The nut goes on in
        its size, its thread the shaft's (3/8-24, fine), run down tight against the wheel on it, fastened on the
        shaft, the wheel held fast."""
        shaft, hub = self.threaded_shaft()
        self.assertTrue(fasten.is_screw(shaft), "a part with a thread of its own takes a nut")
        nut = fasten.onto(shaft, "Hex nut")
        self.assertEqual(library.describe(nut), "Hex nut 3/8", "the thread's size")
        hole = next(f for f in nut.Group if f.TypeId == "PartDesign::Hole")
        self.assertEqual((hole.ThreadType, hole.ThreadSize), ("UNF", "3/8"), "the shaft's thread")
        box = nut.Shape.BoundBox
        self.assertAlmostEqual(box.ZMin, 12.7 + 0.5 * self.IN, places=4, msg="run down tight against the wheel")
        self.assertAlmostEqual(box.ZMax, 12.7 + (0.5 + 0.328) * self.IN, places=4)
        self.assertAround(nut, 25.4, 25.4, "on the shaft")
        self.assertEqual(self.types(nut, shaft), ["Fixed"], "fastened on the shaft")
        self.assertEqual(self.types(hub, shaft), ["Fixed"], "the wheel clamped on it")

    def test_a_parts_thread_too_short_for_a_nut_says_so(self):
        shaft, _hub = self.threaded_shaft(wheel=0.8)  # 0.2 in left; the nut is 0.328 in thick
        with self.assertRaisesRegex(ValueError, r"comes 0\.2 in out of .*too short for a 0\.328 in nut"):
            fasten.onto(shaft, "Hex nut")

    def test_the_parts_thread_at_a_spot(self):
        shaft, _hub = self.threaded_shaft()
        self.assertEqual(fasten.screw_at(self.doc, self.AT + V(0, 0, 0.9 * self.IN), DOWN), shaft, "on its axis")
        self.assertIsNone(fasten.screw_at(self.doc, self.AT + V(0, 0, 0.9 * self.IN), V(1, 0, 0)), "across it")

    def test_the_screw_at_a_spot(self):
        screw = self.screw_through()
        self.assertEqual(fasten.screw_at(self.doc, self.AT, DOWN), screw, "the spot it was put at")
        self.assertEqual(fasten.screw_at(self.doc, V(25.4, 25.4, -12), UP), screw, "anywhere along it, either way")
        self.assertIsNone(fasten.screw_at(self.doc, V(60, 25.4, 12.7), DOWN), "nowhere near")
        self.assertIsNone(fasten.screw_at(self.doc, self.AT, V(1, 0, 0)), "across it")


if __name__ == "__main__":
    unittest.main()
