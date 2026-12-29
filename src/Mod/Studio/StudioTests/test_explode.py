# SPDX-License-Identifier: LGPL-2.1-or-later
"""Exploded views (PLAN 5.6, docs/adr/0024): studio.services.explode.

One click spreads a design's parts along their joints: each part away from the part it is joined to (nearer the
grounded one), along the joint's axis, carrying the parts joined beyond it; a part with no joint out from the
design's middle. A spread (the slider) sets how far, 0 puts them back together; each part's distance can be
changed. Kept in the file as FreeCAD's exploded view (its steps), so FreeCAD's own exploded views and drawings
read it (checked in the app: StudioTests.gui.test_explode).

The design: a base (grounded), a pin held on its top (rigid), a wheel turning on the pin's top (revolute), a
block on a slider on the base's right side, and a loose box with no joint.
"""

import os
import tempfile
import unittest
import uuid

import FreeCAD

from studio.services import assembly, explode, joints, library

V = FreeCAD.Vector


class _Design:
    def setUp(self):
        self.addCleanup(self.close)
        self.doc = FreeCAD.newDocument(f"Explode_{uuid.uuid4().hex[:8]}")
        self.base = self.part("Box", V(0, 0, 0), Length=100, Width=60, Height=20)
        self.pin = self.part("Cylinder", V(0, 100, 0), Radius=4, Height=30)
        self.wheel = self.part("Cylinder", V(0, 150, 0), Radius=15, Height=5)
        self.block = self.part("Box", V(150, 0, 0), Length=10, Width=10, Height=10)
        self.free = self.part("Box", V(-50, 25, 0), Length=10, Width=10, Height=10)
        joints.make(self.doc, "Rigid", (self.base, [self.at(self.base, 6)]), (self.pin, [self.at(self.pin, 2)]))
        joints.make(self.doc, "Revolute", (self.pin, [self.at(self.pin, 3)]), (self.wheel, [self.at(self.wheel, 2)]))
        joints.make(self.doc, "Slider", (self.base, [self.at(self.base, 2)]), (self.block, [self.at(self.block, 1)]))
        self.doc.recompute()
        self.made = assembly.assembly_of(self.doc)
        self.together = {p.Name: FreeCAD.Placement(p.Placement) for p in self.parts()}

    @staticmethod
    def at(part, face):
        """A face of the part's shape, as a joint takes it ("Shape001.Face6": feature names are the document's)."""
        return f"{part.Tip.Name}.Face{face}"

    def part(self, kind, where, **size):
        body = assembly.new_part(self.doc)
        shape = body.newObject(f"PartDesign::Additive{kind}", "Shape")
        for name, value in size.items():
            setattr(shape, name, value)
        self.doc.recompute()
        body.Placement.Base = where
        return body

    def parts(self):
        return self.base, self.pin, self.wheel, self.block, self.free

    def close(self):
        if self.doc.Name in FreeCAD.listDocuments():
            FreeCAD.closeDocument(self.doc.Name)

    def offset(self, placements, part):
        return placements[part.Name].Base - self.together[part.Name].Base

    def assertAlong(self, moved, axis, message):
        self.assertGreater(moved.dot(axis), 1.0, f"{message}: moved {moved}")
        self.assertLess((moved - axis * moved.dot(axis)).Length, 1e-6, f"{message}: off its axis, {moved}")


class Spread(_Design, unittest.TestCase):
    def test_the_design_starts_together(self):
        self.assertAlmostEqual(self.pin.Shape.BoundBox.ZMin, 20, places=6)
        self.assertAlmostEqual(self.wheel.Shape.BoundBox.ZMin, 50, places=6)
        self.assertAlmostEqual(self.block.Shape.BoundBox.XMin, 100, places=6)

    def test_parts_move_along_their_joints_away_from_what_holds_them(self):
        at = explode.placements(explode.make(self.doc))
        self.assertEqual(self.offset(at, self.base).Length, 0, "the grounded base stays")
        self.assertAlong(self.offset(at, self.pin), V(0, 0, 1), "the pin goes up off the base")
        self.assertAlong(self.offset(at, self.block), V(1, 0, 0), "the block slides out to the right")

    def test_a_part_carries_the_parts_joined_beyond_it(self):
        at = explode.placements(explode.make(self.doc))
        pin, wheel = self.offset(at, self.pin), self.offset(at, self.wheel)
        self.assertAlong(wheel, V(0, 0, 1), "the wheel goes up off the pin")
        self.assertGreater(wheel.z, pin.z + 1.0, "the wheel goes with the pin, and further")

    def test_parts_clear_what_they_were_joined_to(self):
        view = explode.make(self.doc)
        explode.show(view)
        try:
            self.assertGreater(self.pin.Shape.BoundBox.ZMin, self.base.Shape.BoundBox.ZMax)
            self.assertGreater(self.wheel.Shape.BoundBox.ZMin, self.pin.Shape.BoundBox.ZMax)
            self.assertGreater(self.block.Shape.BoundBox.XMin, self.base.Shape.BoundBox.XMax)
        finally:
            explode.show(view, 0)

    def test_a_part_with_no_joint_moves_out_from_the_middle(self):
        at = explode.placements(explode.make(self.doc))
        box = FreeCAD.BoundBox()
        for part in self.parts():
            box.add(part.Shape.BoundBox)
        out = self.free.Shape.BoundBox.Center - box.Center  # from the design's middle
        moved = self.offset(at, self.free)
        self.assertGreater(moved.Length, 1.0)
        self.assertGreater(moved.normalize().dot(out.normalize()), 0.99, f"moved {moved}, out {out}")

    def test_at_zero_the_parts_are_together(self):
        view = explode.make(self.doc)
        explode.set_spread(view, 0)
        for part in self.parts():
            self.assertTrue(explode.placements(view)[part.Name].isSame(self.together[part.Name], 1e-9), part.Label)

    def test_the_spread_scales_every_distance(self):
        view = explode.make(self.doc)
        full = explode.placements(view, 1.0)
        double = explode.placements(view, 2.0)
        for part in self.parts():
            self.assertLess((self.offset(double, part) - self.offset(full, part) * 2).Length, 1e-6, part.Label)
        self.assertEqual(explode.spread(view), 1.0, "a spread asked for once isn't kept")

    def test_a_parts_distance_can_be_changed(self):
        view = explode.make(self.doc)
        own = explode.distance(view, self.wheel)
        explode.set_distance(view, self.pin, 25)
        self.assertAlmostEqual(explode.distance(view, self.pin), 25, places=6)
        at = explode.placements(view)
        self.assertAlmostEqual(self.offset(at, self.pin).z, 25, places=6)
        self.assertAlmostEqual(self.offset(at, self.wheel).z, 25 + own, places=6)

    def test_working_it_out_leaves_the_design_as_it_was(self):
        view = explode.make(self.doc)
        explode.placements(view, 2.0)
        for part in self.parts():
            self.assertTrue(part.Placement.isSame(self.together[part.Name], 1e-9), part.Label)
        for joint in assembly.joint_group(self.made).Group:
            if hasattr(joint, "JointType"):
                self.assertTrue(joints.is_met(joint), joint.Label)

    def test_shown_and_back(self):
        view = explode.make(self.doc)
        explode.show(view, 1.0)
        self.assertGreater(self.pin.Placement.Base.z, self.together[self.pin.Name].Base.z + 1)
        explode.show(view, 0)
        for part in self.parts():
            self.assertTrue(part.Placement.isSame(self.together[part.Name], 1e-9), part.Label)

    def test_exploding_again_makes_it_afresh(self):
        view = explode.make(self.doc)
        explode.set_distance(view, self.pin, 99)
        again = explode.make(self.doc)
        self.assertEqual(again.Name, view.Name, "one exploded view")
        self.assertEqual(sorted(p.Name for p, _, _ in explode.steps(again)),
                         sorted(p.Name for p in (self.pin, self.wheel, self.block, self.free)))
        self.assertNotAlmostEqual(explode.distance(again, self.pin), 99)


class NothingInside(unittest.TestCase):
    """No part ends inside another (the user, 2026-12-28, of the engine exploded: "some of the parts are inside each
    other"). Its cylinder, reached only through the screws holding it, left them the way they don't come out: down
    through the crankcase; and each part cleared only the part holding it, not the others."""

    def setUp(self):
        self.addCleanup(self.close)
        self.doc = FreeCAD.newDocument(f"Explode_{uuid.uuid4().hex[:8]}")

    def close(self):
        if self.doc.Name in FreeCAD.listDocuments():
            FreeCAD.closeDocument(self.doc.Name)

    LOW, HIGH = 6, 26  # where along y the plate's own screws are, and the lid's

    def plate(self, z, holes=(), front=0, height=10):
        """60 wide, from `front` to 40 deep, `height` high at `z`, with a hole 6 mm across at each end at each y of
        `holes`."""
        body = assembly.new_part(self.doc)
        box = body.newObject("PartDesign::AdditiveBox", "Plate")
        box.Length, box.Width, box.Height = 60, 40 - front, height
        box.Placement.Base = V(0, front, 0)
        for y in holes:
            for x in (10, 50):
                cut = body.newObject("PartDesign::SubtractiveCylinder", "Through")
                cut.Radius, cut.Height = 3, height
                cut.Placement.Base = V(x, y, 0)
        self.doc.recompute()
        body.Placement.Base = V(0, 0, z)
        return body

    def screw(self, x, y, top, parts):
        """An M6 x 16 going down at (x, y), its head on the top (`top`) of the last of `parts`, held rigidly to each."""
        screw = library.make(self.doc, "Socket head screw", "M6", length=16)
        screw.Placement = FreeCAD.Placement(V(x, y, top), FreeCAD.Rotation(V(1, 0, 0), 180))
        self.doc.recompute()
        under = next(n for n, f in enumerate(screw.Shape.Faces, 1) if f.Surface.TypeId == "Part::GeomPlane"
                     and abs(f.CenterOfMass.z - top) < 1e-6)
        for part in reversed(parts):
            rim = min((n for n, e in enumerate(part.Shape.Edges, 1) if e.Curve.TypeId == "Part::GeomCircle"),
                      key=lambda n: (part.Shape.Edges[n - 1].Curve.Center - V(x, y, top)).Length)
            before = joints.placements(self.doc)
            joint = joints.make(self.doc, "Rigid", (part, [f"Edge{rim}"]), (screw, [f"Face{under}"]))
            for name, place in joints.placements(self.doc).items():
                self.assertTrue(place.isSame(before[name], 1e-6), f"precondition: {joint.Label} leaves {name} in place")
        return screw

    def stack(self):
        """A base, a plate screwed down on it and a lid screwed down on the plate, no joint but the screws'."""
        base = self.plate(0, [self.LOW])
        plate = self.plate(10, [self.LOW, self.HIGH])
        lid = self.plate(20, [self.HIGH], front=14)
        low = [self.screw(x, self.LOW, 20, (base, plate)) for x in (10, 50)]
        high = [self.screw(x, self.HIGH, 30, (plate, lid)) for x in (10, 50)]
        self.doc.recompute()
        return base, plate, lid, low, high

    def exploded(self):
        view = explode.make(self.doc)
        explode.show(view)
        self.addCleanup(lambda: self.doc.Name in FreeCAD.listDocuments() and explode.show(view, 0))
        return {p.Name: FreeCAD.BoundBox(p.Shape.BoundBox) for p in assembly.parts(self.doc)}

    def assertApart(self, boxes):
        names = sorted(boxes)
        inside = []
        for i, one in enumerate(names):
            for other in names[i + 1:]:
                if boxes[one].intersect(boxes[other]):
                    common = boxes[one].intersected(boxes[other])
                    if min(common.XLength, common.YLength, common.ZLength) > 1e-6:
                        inside.append(f"{self.doc.getObject(one).Label} and {self.doc.getObject(other).Label}")
        self.assertEqual(inside, [])

    def test_what_screws_hold_comes_off_the_way_the_screws_do(self):
        base, plate, lid, low, high = self.stack()
        at = self.exploded()
        self.assertApart(at)
        self.assertGreater(at[plate.Name].ZMin, at[base.Name].ZMax, "the plate up off the base")
        self.assertGreater(at[lid.Name].ZMin, at[plate.Name].ZMax, "the lid above the plate")
        for screw in low:
            self.assertGreater(at[screw.Name].ZMin, at[plate.Name].ZMax, "the plate's screws out over it")
        for screw in high:
            self.assertGreater(at[screw.Name].ZMin, at[lid.Name].ZMax, "the lid's screws out over it")

    def test_screws_side_by_side_come_out_as_far(self):
        _, _, _, low, high = self.stack()
        view = explode.make(self.doc)
        for pair in (low, high):
            self.assertAlmostEqual(explode.distance(view, pair[0]), explode.distance(view, pair[1]), places=6)

    def test_a_screw_in_the_grounded_part_alone_comes_out_too(self):
        base = self.plate(0, [self.LOW])
        screw = self.screw(10, self.LOW, 10, (base,))
        at = self.exploded()
        self.assertGreater(at[screw.Name].ZMin, at[base.Name].ZMax)

    def test_parts_leaving_the_same_way_do_not_end_in_each_other(self):
        """Two meshing wheels on the base's side, as the oil pump's gears."""
        base = self.plate(0, height=60)
        for z in (15, 34):  # 1 mm into each other, as gears' teeth are
            wheel = assembly.new_part(self.doc)
            disc = wheel.newObject("PartDesign::AdditiveCylinder", "Wheel")
            disc.Radius, disc.Height = 10, 5
            self.doc.recompute()
            wheel.Placement = FreeCAD.Placement(V(60, 20, z), FreeCAD.Rotation(V(0, 1, 0), 90))
            flat = next(n for n, f in enumerate(wheel.Shape.Faces, 1) if f.Surface.TypeId == "Part::GeomPlane"
                        and abs(f.CenterOfMass.x - 60) < 1e-6)
            side = next(n for n, f in enumerate(base.Shape.Faces, 1) if abs(f.CenterOfMass.x - 60) < 1e-6)
            before = joints.placements(self.doc)
            joints.make(self.doc, "Rigid", (base, [f"Face{side}"]), (wheel, [f"Face{flat}"]))
            self.assertTrue(joints.placements(self.doc)[wheel.Name].isSame(before[wheel.Name], 1e-6), "precondition")
        self.assertApart(self.exploded())

    def test_a_part_with_no_joint_ends_clear_of_the_others(self):
        base, plate, lid, _, _ = self.stack()
        loose = assembly.new_part(self.doc)
        box = loose.newObject("PartDesign::AdditiveBox", "Loose")
        box.Length, box.Width, box.Height = 20, 20, 20
        self.doc.recompute()
        loose.Placement.Base = V(20, 16, 30)  # on the lid: the way out from the middle is up, as the others go
        self.doc.recompute()
        self.assertApart(self.exploded())


class Kept(_Design, unittest.TestCase):
    def test_saved_and_opened_again(self):
        view = explode.make(self.doc)
        explode.set_spread(view, 1.5)
        explode.set_distance(view, self.block, 12)
        expected = explode.placements(view)
        block = self.block.Name
        path = os.path.join(tempfile.mkdtemp(), "exploded.FCStd")
        self.doc.saveAs(path)
        FreeCAD.closeDocument(self.doc.Name)
        self.doc = FreeCAD.openDocument(path)
        view = explode.view_of(self.doc)
        self.assertIsNotNone(view)
        self.assertAlmostEqual(explode.spread(view), 1.5, places=6)
        self.assertAlmostEqual(explode.distance(view, self.doc.getObject(block)), 12, places=6)
        again = explode.placements(view)
        for name, placement in expected.items():
            self.assertTrue(again[name].isSame(placement, 1e-6), name)


class Mistakes(unittest.TestCase):
    def test_a_design_of_one_part_has_nothing_to_spread(self):
        doc = FreeCAD.newDocument(f"Explode_{uuid.uuid4().hex[:8]}")
        self.addCleanup(FreeCAD.closeDocument, doc.Name)
        body = assembly.new_part(doc)
        body.newObject("PartDesign::AdditiveBox", "Shape")
        doc.recompute()
        with self.assertRaisesRegex(ValueError, "two parts"):
            explode.make(doc)
        self.assertIsNone(explode.view_of(doc))


if __name__ == "__main__":
    unittest.main()
