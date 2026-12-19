# SPDX-License-Identifier: LGPL-2.1-or-later
"""Building block points (PLAN 5.8, docs/adr/0026): studio.services.blocks.

A part's points say how it connects: a kind (hole, threaded hole, pin, screw, slot, tongue, groove, gear teeth,
cam face), a size (a hole's or pin's diameter, a thread's nominal size, a slot's width), where it is and which way
it opens (out of a hole's mouth; from a pin's root toward its tip), how deep or long, and the spot a joint takes.
Holes, pins, slots and threads are found on their own from the part's shape; any kind is placed by hand on a
feature's face, edge or corner or a sketch's point, and keeps its place when the part changes.

The plate (60 x 40 x 10 mm): a through hole, a blind hole, an M6 threaded hole, a through slot, a round boss and a
dome cut in its top (the point at the dome's bottom is an edge with no curve). A loose pin and a threaded rod are
parts of their own.
"""

import os
import tempfile
import unittest
import uuid

import FreeCAD
import Part

from StudioTests.support import dome_cut
from studio.services import assembly, blocks, shaft_threads

V = FreeCAD.Vector
UP, DOWN = V(0, 0, 1), V(0, 0, -1)


def circle(x, y, r):
    return Part.Circle(V(x, y, 0), UP, r)


def slot(x0, x1, y, r):
    """A slot's outline from (x0, y) to (x1, y), `r` round its ends."""
    return [Part.ArcOfCircle(Part.Circle(V(x0, y, 0), UP, r), 1.5707963267948966, 4.71238898038469),
            Part.LineSegment(V(x0, y - r, 0), V(x1, y - r, 0)),
            Part.ArcOfCircle(Part.Circle(V(x1, y, 0), UP, r), -1.5707963267948966, 1.5707963267948966),
            Part.LineSegment(V(x1, y + r, 0), V(x0, y + r, 0))]


class _Parts:
    def setUp(self):
        self.addCleanup(self.close)
        self.doc = FreeCAD.newDocument(f"Blocks_{uuid.uuid4().hex[:8]}")
        self.plate = assembly.new_part(self.doc)
        corners = [V(0, 0, 0), V(60, 0, 0), V(60, 40, 0), V(0, 40, 0)]
        self.base = self.sketch(self.plate, 0, *(Part.LineSegment(a, b) for a, b in zip(corners, corners[1:] + corners[:1])))
        pad = self.feature(self.plate, "Pad", self.base, Length=10)
        self.through = self.feature(self.plate, "Pocket", self.sketch(self.plate, 10, circle(10, 20, 3)),
                                    Type="ThroughAll")
        self.blind = self.feature(self.plate, "Pocket", self.sketch(self.plate, 10, circle(20, 10, 3)), Length=6)
        hole_sketch = self.sketch(self.plate, 10, circle(30, 20, 3))
        self.threaded = self.feature(self.plate, "Hole", hole_sketch, Threaded=True, ThreadType="ISOMetricProfile",
                                     ThreadSize="M6x1.0", Depth=8)
        self.slotted = self.feature(self.plate, "Pocket", self.sketch(self.plate, 10, *slot(42, 52, 20, 3)),
                                    Type="ThroughAll")
        self.boss_sketch = self.sketch(self.plate, 10, circle(10, 34, 2))
        self.boss = self.feature(self.plate, "Pad", self.boss_sketch, Length=8)
        dome_cut(self.plate, V(53, 7, 10), 3)
        self.pad = pad
        self.pin = assembly.new_part(self.doc)
        rod = self.pin.newObject("PartDesign::AdditiveCylinder", "Rod")
        rod.Radius, rod.Height = 3, 20
        self.rod = assembly.new_part(self.doc)
        threaded_rod = self.rod.newObject("PartDesign::AdditiveCylinder", "Rod")
        threaded_rod.Radius, threaded_rod.Height = 3, 20
        self.doc.recompute()
        self.pin.Placement.Base = V(100, 0, 0)
        self.rod.Placement.Base = V(130, 0, 0)
        shaft_threads.make(self.rod, threaded_rod, "Face1", "millimeters")
        self.doc.recompute()

    def sketch(self, body, height, *shapes):
        sketch = body.newObject("Sketcher::SketchObject", "Sketch")
        sketch.AttachmentSupport = [(body.Origin.OriginFeatures[3], "")]
        sketch.MapMode = "FlatFace"
        sketch.AttachmentOffset = FreeCAD.Placement(V(0, 0, height), FreeCAD.Rotation())
        for shape in shapes:
            sketch.addGeometry(shape)
        self.doc.recompute()
        return sketch

    def feature(self, body, kind, profile, **values):
        feature = body.newObject(f"PartDesign::{kind}", kind)
        feature.Profile = profile
        for name, value in values.items():
            setattr(feature, name, value)
        self.doc.recompute()
        self.assertTrue(feature.isValid(), f"{kind}: {feature.getStatusString()}")
        return feature

    def close(self):
        if self.doc.Name in FreeCAD.listDocuments():
            FreeCAD.closeDocument(self.doc.Name)

    def at(self, points, x, y, kind=None):
        """The points whose axis passes through (x, y) seen from above, of `kind`."""
        return [p for p in points if abs(p.origin.x - x) < 1e-6 and abs(p.origin.y - y) < 1e-6
                and (kind is None or p.kind == kind)]

    def assertPoint(self, point, kind, size, origin, direction):
        self.assertEqual(point.kind, kind)
        self.assertAlmostEqual(point.size, size, places=6)
        self.assertLess((point.origin - origin).Length, 1e-6, f"at {point.origin}, not {origin}")
        self.assertLess((point.direction - direction).Length, 1e-6, f"facing {point.direction}, not {direction}")


class Found(_Parts, unittest.TestCase):
    def test_a_through_hole_opens_on_both_sides(self):
        found = self.at(blocks.found(self.plate), 10, 20)
        self.assertEqual(len(found), 2, found)
        top, bottom = sorted(found, key=lambda p: -p.origin.z)
        self.assertPoint(top, "hole", 6, V(10, 20, 10), UP)
        self.assertPoint(bottom, "hole", 6, V(10, 20, 0), DOWN)
        self.assertAlmostEqual(top.depth, 10, places=6)

    def test_a_blind_hole_at_its_mouth(self):
        (point,) = self.at(blocks.found(self.plate), 20, 10)
        self.assertPoint(point, "hole", 6, V(20, 10, 10), UP)
        self.assertAlmostEqual(point.depth, 6, places=6)

    def test_a_threaded_hole_by_its_thread(self):
        (point,) = self.at(blocks.found(self.plate), 30, 20)
        self.assertPoint(point, "threaded hole", 6, V(30, 20, 10), UP)
        self.assertEqual(point.thread, "M6x1.0")

    def test_a_slot_its_width_length_and_way(self):
        found = self.at(blocks.found(self.plate), 47, 20, "slot")
        self.assertEqual(len(found), 2, "through: open on both sides")
        top = max(found, key=lambda p: p.origin.z)
        self.assertPoint(top, "slot", 6, V(47, 20, 10), UP)
        self.assertAlmostEqual(top.length, 16, places=6)
        self.assertAlmostEqual(abs(top.along.x), 1, places=6)

    def test_a_round_boss_is_a_pin_at_its_root(self):
        (point,) = self.at(blocks.found(self.plate), 10, 34)
        self.assertPoint(point, "pin", 4, V(10, 34, 10), UP)
        self.assertAlmostEqual(point.depth, 8, places=6, msg="its length")

    def test_a_loose_pin_either_end_first(self):
        found = blocks.found(self.pin)
        self.assertEqual(sorted(p.kind for p in found), ["pin", "pin"])
        low, high = sorted(found, key=lambda p: p.origin.z)
        self.assertPoint(low, "pin", 6, V(100, 0, 0), UP)
        self.assertPoint(high, "pin", 6, V(100, 0, 20), DOWN)

    def test_a_threaded_rod_is_a_screw(self):
        found = blocks.found(self.rod)
        self.assertEqual({p.kind for p in found}, {"screw"})
        self.assertTrue(all(abs(p.size - 6) < 1e-6 for p in found))

    def test_nothing_else(self):
        kinds = sorted(p.kind for p in blocks.found(self.plate))
        self.assertEqual(kinds, ["hole", "hole", "hole", "pin", "slot", "slot", "threaded hole"])

    def test_each_point_has_a_spot_for_a_joint(self):
        import UtilsAssembly  # FreeCAD's Assembly

        for point in blocks.found(self.plate) + blocks.found(self.pin):
            if point.kind not in blocks.ROUND:
                continue  # a slot is taken by its own faces when snapped (5.9)
            part, (sub,) = point.spot
            element = part.getSubObject(sub)
            self.assertEqual(element.ShapeType, "Edge", f"{point.kind}: {sub}")
            self.assertLess((element.Curve.Center - point.origin).Length, 1e-6, f"{point.kind}: {sub}")
            self.assertIs(UtilsAssembly.getMovingPart([part, [sub]]) or part, part)

    def test_a_part_linked_from_another_file_quietly(self):
        """The spark plug inserted as a Link (engine batch 7, step 35, POLISH #119): finding its points printed
        FreeCAD's "hasher mismatch" over 500 times (its faces' names were made in the other file), popped up for the
        user. The points are found by the shape's faces and their numbers, not their names."""
        from StudioTests import console

        folder = tempfile.mkdtemp()
        self.addCleanup(lambda: __import__("shutil").rmtree(folder, ignore_errors=True))
        self.doc.saveAs(os.path.join(folder, "plate.FCStd"))
        design = FreeCAD.newDocument(f"Linking_{uuid.uuid4().hex[:8]}")
        self.addCleanup(lambda: FreeCAD.closeDocument(design.Name) if design.Name in FreeCAD.listDocuments() else None)
        assembly.new_part(design)
        design.saveAs(os.path.join(folder, "design.FCStd"))
        (link,) = assembly.insert(design, os.path.join(folder, "plate.FCStd"), link=True)
        design.recompute()
        found = []
        said = console.said_during(lambda: found.extend(blocks.found(link)))
        self.assertNotIn("hasher mismatch", said)
        self.assertEqual(len(found), len(blocks.found(self.plate)) + len(blocks.found(self.pin))
                         + len(blocks.found(self.rod)), "the linked design's points: each of its parts'")


class OnOneAxis(unittest.TestCase):
    """Round faces of one size on one axis but apart along it are each their own hole or pin (engine batch 7, POLISH
    #96): the crankcase's two bearing seats, one in each boss, and the crankshaft's journals each side of its webs
    were taken for one face going round twice, and had no points at all. A chamfer on a pin's tip leaves it open
    (#97): the crankshaft's threaded flywheel seat, chamfered at its end, had none either; a countersink or a chamfer
    leaves a hole open (#103), and a hole whose ends aren't circles has its round face for a joint's spot (#101)."""

    def setUp(self):
        self.doc = FreeCAD.newDocument(f"OneAxis_{uuid.uuid4().hex[:8]}")
        self.addCleanup(lambda: FreeCAD.closeDocument(self.doc.Name)
                        if self.doc.Name in FreeCAD.listDocuments() else None)

    def primitive(self, body, kind, z, **values):
        made = body.newObject(f"PartDesign::{kind}", kind)
        for name, value in values.items():
            setattr(made, name, value)
        made.Placement.Base = z
        self.doc.recompute()
        self.assertTrue(made.isValid(), made.getStatusString())
        return made

    def sized(self, points, size):
        return sorted((p for p in points if abs(p.size - size) < 1e-6), key=lambda p: p.origin.z)

    def assertPoint(self, point, kind, size, origin, direction, depth):
        self.assertEqual(point.kind, kind)
        self.assertAlmostEqual(point.size, size, places=6)
        self.assertLess((point.origin - origin).Length, 1e-6, f"at {point.origin}, not {origin}")
        self.assertLess((point.direction - direction).Length, 1e-6, f"facing {point.direction}, not {direction}")
        self.assertAlmostEqual(point.depth, depth, places=6)

    def test_two_holes_on_one_axis_each_found(self):
        block = assembly.new_part(self.doc)
        self.primitive(block, "AdditiveBox", V(-20, -20, 0), Length=40, Width=40, Height=20)
        self.primitive(block, "SubtractiveCylinder", V(0, 0, 14), Radius=5, Height=6)  # from the top, 6 deep
        self.primitive(block, "SubtractiveCylinder", V(0, 0, 0), Radius=5, Height=6)  # from the bottom
        bottom, top = self.sized(blocks.found(block), 10)
        self.assertPoint(top, "hole", 10, V(0, 0, 20), UP, 6)
        self.assertPoint(bottom, "hole", 10, V(0, 0, 0), DOWN, 6)

    def test_a_shaft_each_side_of_a_web(self):
        shaft = assembly.new_part(self.doc)
        self.primitive(shaft, "AdditiveCylinder", V(0, 0, 0), Radius=6, Height=20)
        self.primitive(shaft, "AdditiveCylinder", V(0, 0, 20), Radius=15, Height=5)  # the web
        self.primitive(shaft, "AdditiveCylinder", V(0, 0, 25), Radius=6, Height=20)
        below, above = self.sized(blocks.found(shaft), 12)
        self.assertPoint(below, "pin", 12, V(0, 0, 20), DOWN, 20)  # its root on the web, its tip down
        self.assertPoint(above, "pin", 12, V(0, 0, 25), UP, 20)

    def test_a_chamfered_threaded_tip_is_a_screw(self):
        shaft = assembly.new_part(self.doc)
        self.primitive(shaft, "AdditiveCylinder", V(0, 0, 0), Radius=6, Height=20)
        stub = self.primitive(shaft, "AdditiveCylinder", V(0, 0, 20), Radius=3, Height=10)
        tip = next(f"Edge{n}" for n, e in enumerate(stub.Shape.Edges, 1)
                   if blocks.circle_of(e) is not None and abs(e.Curve.Radius - 3) < 1e-6
                   and abs(e.Curve.Center.z - 30) < 1e-6)
        chamfer = shaft.newObject("PartDesign::Chamfer", "Chamfer")
        chamfer.Base = (stub, [tip])
        chamfer.Size = 0.5
        self.doc.recompute()
        self.assertTrue(chamfer.isValid(), chamfer.getStatusString())
        face = next(f"Face{n}" for n, f in enumerate(chamfer.Shape.Faces, 1)
                    if f.Surface.TypeId == "Part::GeomCylinder" and abs(f.Surface.Radius - 3) < 1e-6)
        thread = shaft_threads.make(shaft, chamfer, face, "millimeters")
        shaft_threads.set_size(thread, "ISOMetricProfile", "M6x1.0")
        self.doc.recompute()
        (screw,) = self.sized(blocks.found(shaft), 6)
        self.assertPoint(screw, "screw", 6, V(0, 0, 20), UP, 9.5)  # its root on the shoulder
        self.assertEqual(screw.thread, "M6x1.0")

    def test_a_countersunk_holes_mouth_and_how_deep_its_sink(self):
        block = assembly.new_part(self.doc)
        self.primitive(block, "AdditiveBox", V(-20, -20, 0), Length=40, Width=40, Height=10)
        self.primitive(block, "SubtractiveCylinder", V(0, 0, 0), Radius=3, Height=10)
        self.primitive(block, "SubtractiveCone", V(0, 0, 9), Radius1=3, Radius2=4.5, Height=1)  # widening out
        bottom, top = self.sized(blocks.found(block), 6)
        # a countersunk head nests in it, from the round's end; a flat one sits on the face, `sink` above (POLISH
        # #103: the cylinder head's chamfered spark plug hole had no point at its top)
        self.assertPoint(top, "hole", 6, V(0, 0, 9), UP, 9)
        self.assertAlmostEqual(top.sink, 1, places=6)
        self.assertPoint(bottom, "hole", 6, V(0, 0, 0), DOWN, 9)
        self.assertAlmostEqual(bottom.sink, 0, places=6)

    def test_a_drill_points_bottom_is_closed(self):
        block = assembly.new_part(self.doc)
        self.primitive(block, "AdditiveBox", V(-20, -20, 0), Length=40, Width=40, Height=10)
        self.primitive(block, "SubtractiveCylinder", V(0, 0, 4), Radius=3, Height=6)
        self.primitive(block, "SubtractiveCone", V(0, 0, 2), Radius1=0, Radius2=3, Height=2)  # narrowing in
        (mouth,) = self.sized(blocks.found(block), 6)
        self.assertPoint(mouth, "hole", 6, V(0, 0, 10), UP, 6)

    def test_a_countersunk_heads_root(self):
        screw = assembly.new_part(self.doc)
        self.primitive(screw, "AdditiveCylinder", V(0, 0, 0), Radius=3, Height=10)
        self.primitive(screw, "AdditiveCone", V(0, 0, 10), Radius1=3, Radius2=6, Height=3)  # its head
        (shank,) = self.sized(blocks.found(screw), 6)
        self.assertPoint(shank, "pin", 6, V(0, 0, 10), DOWN, 10)
        self.assertTrue(shank.countersunk, "its root in a cone widening away from it: a countersunk head")
        flat = assembly.new_part(self.doc)
        self.primitive(flat, "AdditiveCylinder", V(0, 0, 0), Radius=3, Height=10)
        self.primitive(flat, "AdditiveCylinder", V(0, 0, 10), Radius=5, Height=3)
        (shank,) = self.sized(blocks.found(flat), 6)
        self.assertFalse(shank.countersunk, "a flat head")

    def test_a_hole_through_a_round_wall_has_its_face_for_a_spot(self):
        # the piston's wrist pin hole, through its skirt: its ends aren't circles (POLISH #101)
        tube = assembly.new_part(self.doc)
        self.primitive(tube, "AdditiveCylinder", V(0, 0, 0), Radius=20, Height=30)
        self.primitive(tube, "SubtractiveCylinder", V(0, 0, 0), Radius=17, Height=30)
        cross = self.primitive(tube, "SubtractiveCylinder", V(0, -25, 15), Radius=3, Height=50)
        cross.Placement = FreeCAD.Placement(V(0, -25, 15), FreeCAD.Rotation(V(1, 0, 0), -90))
        self.doc.recompute()
        holes = [p for p in blocks.found(tube) if abs(p.size - 6) < 1e-6]
        self.assertEqual(len(holes), 4, "each wall's hole open at both ends")
        for point in holes:
            self.assertIsNotNone(point.spot, repr(point))
            part, (sub,) = point.spot
            face = part.getSubObject(sub)
            self.assertEqual(face.ShapeType, "Face", sub)
            self.assertAlmostEqual(face.Surface.Radius, 3, places=6)
            self.assertLess(blocks._off_axis(face.Surface, point.origin), 1e-6, "on its axis")


class _Plate:
    """A part: a plate 60 x 40 x 10 mm, centered, for threaded holes and their copies. Its box is moved to center
    it, so every feature after it is placed off the part's origin, as a part's whose first sketch is off it."""

    def setUp(self):
        self.doc = FreeCAD.newDocument(f"Copies_{uuid.uuid4().hex[:8]}")
        self.addCleanup(lambda: FreeCAD.closeDocument(self.doc.Name)
                        if self.doc.Name in FreeCAD.listDocuments() else None)
        self.body = assembly.new_part(self.doc)
        box = self.body.newObject("PartDesign::AdditiveBox", "Box")
        box.Length, box.Width, box.Height = 60, 40, 10
        box.Placement.Base = V(-30, -20, 0)
        self.doc.recompute()

    def hole(self, *geometry):
        """An M6 threaded hole 8 mm deep from the plate's top at each of `geometry`."""
        sketch = self.body.newObject("Sketcher::SketchObject", "Sketch")
        sketch.AttachmentSupport = [(self.body.Origin.OriginFeatures[3], "")]
        sketch.MapMode = "FlatFace"
        sketch.AttachmentOffset = FreeCAD.Placement(V(0, 0, 10), FreeCAD.Rotation())
        for shape in geometry:
            sketch.addGeometry(shape)
        hole = self.body.newObject("PartDesign::Hole", "Hole")
        hole.Profile = sketch
        hole.BaseProfileType = 7  # on points, circles and arcs, as the Hole panel sets it
        hole.ThreadType, hole.ThreadSize, hole.Depth = "ISOMetricProfile", "M6x1.0", 8
        hole.Threaded, hole.CosmeticThread = True, True  # as the Hole panel's Threaded makes it
        self.doc.recompute()
        self.assertTrue(hole.isValid(), hole.getStatusString())
        return hole

    def transform(self, kind, hole, **values):
        made = self.body.newObject(f"PartDesign::{kind}", kind)
        if hole is not None:
            made.Originals = [hole]
        for name, value in values.items():
            setattr(made, name, value)
        self.body.Tip = made  # the part's last step, as the commands make it
        self.doc.recompute()
        self.assertTrue(made.isValid(), made.getStatusString())
        return made


class ThreadedCopies(_Plate, unittest.TestCase):
    """A threaded hole's copies, made by Mirror and the patterns, are threaded holes too (the user, 2026-12-13: "when
    I updated the base threaded holes to actually be threaded only one side changed"), and so is a threaded hole
    made from a sketch's points, as the user's are."""

    def threaded(self, x, y):
        """The threaded holes' points found at (x, y) seen from above."""
        return [p.thread for p in blocks.found(self.body)
                if p.kind == "threaded hole" and abs(p.origin.x - x) < 1e-6 and abs(p.origin.y - y) < 1e-6]

    def test_a_hole_made_from_a_sketch_point(self):
        self.hole(Part.Point(V(-15, 5, 0)))
        self.assertEqual(self.threaded(-15, 5), ["M6x1.0"])

    def test_a_mirrors_copy(self):
        hole = self.hole(Part.Point(V(-15, 5, 0)))
        self.transform("Mirrored", hole, MirrorPlane=(hole.Profile[0], ["V_Axis"]))
        self.assertEqual(self.threaded(15, 5), ["M6x1.0"], "the copy")
        self.assertEqual(self.threaded(-15, 5), ["M6x1.0"], "the hole itself")

    def test_a_patterns_copies(self):
        hole = self.hole(Part.Circle(V(-15, 5, 0), UP, 2.5))
        self.transform("LinearPattern", hole, Direction=(hole.Profile[0], ["H_Axis"]), Length=20, Occurrences=3)
        for x in (-15, -5, 5):
            self.assertEqual(self.threaded(x, 5), ["M6x1.0"], f"at x {x}")

    def test_a_multi_transforms_copies(self):
        hole = self.hole(Part.Point(V(-15, 5, 0)))
        pattern = self.body.newObject("PartDesign::LinearPattern", "Pattern")
        pattern.Direction, pattern.Length, pattern.Occurrences = (hole.Profile[0], ["H_Axis"]), 10, 2
        mirror = self.body.newObject("PartDesign::Mirrored", "Mirror")
        mirror.MirrorPlane = (hole.Profile[0], ["V_Axis"])
        self.transform("MultiTransform", hole, Transformations=[pattern, mirror])
        for x in (-15, -5, 5, 15):
            self.assertEqual(self.threaded(x, 5), ["M6x1.0"], f"at x {x}")

    def test_the_whole_part_patterned(self):
        hole = self.hole(Part.Point(V(-15, 5, 0)))
        self.transform("LinearPattern", None, TransformMode="Whole shape", Direction=(hole.Profile[0], ["H_Axis"]),
                       Length=60, Occurrences=2)  # a second plate beside the first
        self.assertEqual(self.threaded(45, 5), ["M6x1.0"], "the second plate's")

    def test_a_plain_holes_copy_is_plain(self):
        hole = self.hole(Part.Point(V(-15, 5, 0)))
        hole.Threaded = False
        self.transform("Mirrored", hole, MirrorPlane=(hole.Profile[0], ["V_Axis"]))
        self.assertEqual(self.threaded(15, 5), [])


class Placed(_Parts, unittest.TestCase):
    def test_placed_on_a_sketch_point_follows_it(self):
        sketch = self.boss_sketch
        mark = sketch.addGeometry(Part.Point(V(25, 30, 0)))
        self.doc.recompute()
        vertex = next(f"Vertex{n}" for n, v in enumerate(sketch.Shape.Vertexes, 1)
                      if (v.Point - V(25, 30, 10)).Length < 1e-6)
        blocks.place(self.plate, "cam face", sketch, vertex, size=5)
        (point,) = blocks.placed(self.plate)
        self.assertPoint(point, "cam face", 5, V(25, 30, 10), UP)
        geometry = sketch.Geometry
        geometry[mark] = Part.Point(V(28, 31, 0))
        sketch.Geometry = geometry
        self.doc.recompute()
        (point,) = blocks.placed(self.plate)
        self.assertLess((point.origin - V(28, 31, 10)).Length, 1e-6, point.origin)

    def test_placed_on_a_face_follows_the_part(self):
        blocks.place(self.plate, "groove", self.pad, "Face6", size=4)  # the pad's top
        (point,) = blocks.placed(self.plate)
        self.assertAlmostEqual(point.origin.z, 10, places=6)
        self.assertLess((point.direction - UP).Length, 1e-6)
        self.pad.Length = 14
        self.doc.recompute()
        (point,) = blocks.placed(self.plate)
        self.assertAlmostEqual(point.origin.z, 14, places=6)

    def test_placed_on_a_round_edge_takes_its_size(self):
        edge = next(f"Edge{n}" for n, e in enumerate(self.boss.Shape.Edges, 1)
                    if e.Curve.TypeId == "Part::GeomCircle" and abs(e.Curve.Center.z - 18) < 1e-6
                    and abs(e.Curve.Radius - 2) < 1e-6)
        blocks.place(self.plate, "tongue", self.boss, edge)
        (point,) = blocks.placed(self.plate)
        self.assertPoint(point, "tongue", 4, V(10, 34, 18), UP)

    def test_kept_in_the_file_and_taken_away(self):
        blocks.place(self.plate, "gear teeth", self.pad, "Face6", size=2)
        name = self.plate.Name
        path = os.path.join(tempfile.mkdtemp(), "blocks.FCStd")
        self.doc.saveAs(path)
        FreeCAD.closeDocument(self.doc.Name)
        self.doc = FreeCAD.openDocument(path)
        plate = self.doc.getObject(name)
        (point,) = blocks.placed(plate)
        self.assertEqual((point.kind, point.size), ("gear teeth", 2))
        self.assertIn(point, blocks.points(plate))
        blocks.remove(plate, 0)
        self.assertEqual(blocks.placed(plate), [])

    def test_mistakes(self):
        with self.assertRaisesRegex(ValueError, "kind"):
            blocks.place(self.plate, "sprocket", self.pad, "Face6")
        with self.assertRaisesRegex(ValueError, "isn't in"):
            blocks.place(self.pin, "hole", self.pad, "Face6")


if __name__ == "__main__":
    unittest.main()
