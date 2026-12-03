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

from studio.services import assembly, explode, joints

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
