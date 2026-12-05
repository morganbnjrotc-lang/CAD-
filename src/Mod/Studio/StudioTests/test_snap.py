# SPDX-License-Identifier: LGPL-2.1-or-later
"""Snap together (PLAN 5.9, docs/adr/0027): studio.services.snap.

A part brought near another snaps where their building block points fit, making the joint itself: a pin into a
hole of its size (revolute: it turns in its hole), a screw into a threaded hole of its size (rigid: fastened, its
head flush on the face), a tongue into a slot of its width (slider: along the slot). Points that don't fit, or are
too far apart, don't snap.

The plate of test_blocks (a through hole and a blind hole of 6 mm, an M6 threaded hole, a 6 mm slot), with:
a loose pin (6 mm), an M6 screw (a head 10 mm across and 4 mm high on an 8 mm threaded shank), a 4 mm pin, and a
tongue (a 6 mm wide obround bar).
"""

import math
import unittest

import FreeCAD
import Part

from StudioTests.test_blocks import _Parts, slot
from studio.services import assembly, blocks, joints, shaft_threads, snap

V = FreeCAD.Vector
UP, DOWN = V(0, 0, 1), V(0, 0, -1)


class _Snap(_Parts):
    def setUp(self):
        super().setUp()
        self.screw = assembly.new_part(self.doc)
        head = self.screw.newObject("PartDesign::AdditiveCylinder", "Head")
        head.Radius, head.Height = 5, 4
        self.doc.recompute()
        shank = self.feature(self.screw, "Pad", self.sketch(self.screw, 4, Part.Circle(V(0, 0, 0), UP, 3)), Length=8)
        shaft_threads.make(self.screw, shank, self.face_of(shank, 3), "millimeters")
        self.doc.recompute()
        self.small = assembly.new_part(self.doc)
        rod = self.small.newObject("PartDesign::AdditiveCylinder", "Rod")
        rod.Radius, rod.Height = 2, 10
        self.tongue = assembly.new_part(self.doc)
        self.feature(self.tongue, "Pad", self.sketch(self.tongue, 0, *slot(0, 10, 0, 3)), Length=5)
        self.doc.recompute()
        self.screw.Placement = FreeCAD.Placement(V(40, 60, 30), FreeCAD.Rotation(V(1, 0, 0), 180))
        self.small.Placement.Base = V(160, 0, 0)
        self.tongue.Placement.Base = V(190, 0, 0)
        self.doc.recompute()

    def face_of(self, feature, radius):
        return next(f"Face{n}" for n, f in enumerate(feature.Shape.Faces, 1)
                    if f.Surface.TypeId == "Part::GeomCylinder" and abs(f.Surface.Radius - radius) < 1e-6)

    def near(self, part, point, offset=V(2, 1, 3)):
        """`part` brought over `point` (a hole's mouth), pointing down, its tip `offset` off it."""
        own = blocks.found(part)[0]
        turn = FreeCAD.Rotation(own.direction, DOWN)
        part.Placement = FreeCAD.Placement(V(), turn).multiply(part.Placement)
        own = next(p for p in blocks.found(part) if (p.direction - DOWN).Length < 1e-6)
        tip = own.origin + own.direction * own.depth
        part.Placement.Base = part.Placement.Base + (point + offset - tip)
        self.doc.recompute()

    def joint_between(self, a, b):
        made = assembly.assembly_of(self.doc)
        for joint in assembly.joint_group(made).Group:
            if hasattr(joint, "JointType") and joints._joins(joint) == {a, b}:
                return joint
        return None


class Fits(_Snap, unittest.TestCase):
    def test_a_pin_fits_a_hole_of_its_size(self):
        pin, hole = blocks.found(self.pin)[0], blocks.found(self.plate)[0]
        self.assertEqual(snap.joint_for(pin, hole), "Revolute")
        self.assertEqual(snap.joint_for(blocks.found(self.small)[0], hole), None, "4 mm in 6 mm: too loose")

    def test_a_screw_fits_a_threaded_hole_of_its_size(self):
        screw = next(p for p in blocks.found(self.screw) if p.kind == "screw")
        threaded = next(p for p in blocks.found(self.plate) if p.kind == "threaded hole")
        plain = next(p for p in blocks.found(self.plate) if p.kind == "hole")
        self.assertEqual(snap.joint_for(screw, threaded), "Rigid")
        self.assertEqual(snap.joint_for(screw, plain), "Revolute", "through a plain hole of its size it turns")

    def test_a_tongue_fits_a_slot_of_its_width(self):
        tongue = next(p for p in blocks.found(self.tongue) if p.kind == "tongue")
        slotted = next(p for p in blocks.found(self.plate) if p.kind == "slot")
        self.assertEqual(snap.joint_for(tongue, slotted), "Slider")


class Snapping(_Snap, unittest.TestCase):
    def test_a_pin_dropped_near_a_hole_snaps_in_and_turns(self):
        (hole,) = [p for p in blocks.found(self.plate) if p.kind == "hole" and p.origin.z > 9
                   and abs(p.origin.x - 10) < 1e-6]
        self.near(self.pin, hole.origin)
        made = snap.snap(self.pin)
        self.assertIsNotNone(made, "it snapped")
        joint = self.joint_between(self.pin, self.plate)
        self.assertEqual(joint.JointType, "Revolute")
        self.assertTrue(joints.is_met(joint))
        pin = min(blocks.found(self.pin), key=lambda p: (p.origin - hole.origin).Length)
        self.assertLess((pin.origin - hole.origin).Length, 1e-4, "its end at the hole's mouth")
        self.assertLess((pin.direction - DOWN).Length, 1e-4, "pointing into the hole")
        box = self.pin.Shape.BoundBox
        self.assertAlmostEqual(box.Center.x, 10, places=4)
        self.assertAlmostEqual(box.Center.y, 20, places=4)

    def test_a_screw_is_fastened_its_head_flush(self):
        threaded = next(p for p in blocks.found(self.plate) if p.kind == "threaded hole")
        self.screw.Placement = FreeCAD.Placement(threaded.origin + V(3, -2, 12), FreeCAD.Rotation(V(1, 0, 0), 175))
        self.doc.recompute()
        self.assertIsNotNone(snap.snap(self.screw))
        joint = self.joint_between(self.screw, self.plate)
        self.assertEqual(joint.JointType, "Fixed")
        box = self.screw.Shape.BoundBox
        self.assertAlmostEqual(box.ZMax, 14, places=4, msg="the head on top, 4 mm high")
        self.assertAlmostEqual(box.ZMin, 2, places=4, msg="the shank 8 mm into the hole")
        self.assertAlmostEqual(box.Center.x, 30, places=4)

    def test_a_tongue_slides_in_its_slot(self):
        slotted = max((p for p in blocks.found(self.plate) if p.kind == "slot"), key=lambda p: p.origin.z)
        self.tongue.Placement = FreeCAD.Placement(slotted.origin + V(1, 1, 10), FreeCAD.Rotation(V(1, 0, 0), 180))
        self.doc.recompute()
        self.assertIsNotNone(snap.snap(self.tongue))
        joint = self.joint_between(self.tongue, self.plate)
        self.assertEqual(joint.JointType, "Slider")
        self.assertTrue(joints.is_met(joint))
        box = self.tongue.Shape.BoundBox
        self.assertAlmostEqual(box.ZMin, 5, places=4, msg="5 mm into the slot from its mouth")
        self.assertAlmostEqual(box.Center.y, 20, places=4)
        self.assertAlmostEqual(box.XLength, 16, places=4, msg="lying along the slot")

    def test_a_pin_let_go_through_the_plate_goes_in_flush_from_its_side(self):
        """A pin standing through the plate beside its hole (dragged across, PLAN 5.10 lets a loose part pass),
        mostly above it. The user, 2026-12-04: "the pin dropped through the plate. It should remain flush with the
        plate unless stated otherwise." It goes in from the side it is on, its end flush with that face. (Before,
        its lower end being nearest the hole's bottom opening, it went in from below and stood up through the
        plate: what the user saw. That expectation was Claude's, from building the try-out; the user's try
        replaced it.)"""
        self.pin.Placement = FreeCAD.Placement(V(12, 21, 0), FreeCAD.Rotation())
        self.doc.recompute()
        joint = snap.snap(self.pin)
        self.assertIsNotNone(joint)
        self.assertEqual(joint.JointType, "Revolute")
        box = self.pin.Shape.BoundBox
        self.assertAlmostEqual(box.Center.x, 10, places=4)
        self.assertAlmostEqual(box.ZMax, 10, places=4, msg="flush with the top")
        self.assertAlmostEqual(box.ZMin, -10, places=4, msg="the rest out of the bottom")

    def test_a_pin_below_the_plate_goes_in_from_below(self):
        self.pin.Placement = FreeCAD.Placement(V(12, 21, -25), FreeCAD.Rotation())
        self.doc.recompute()
        self.assertIsNotNone(snap.snap(self.pin))
        box = self.pin.Shape.BoundBox
        self.assertAlmostEqual(box.ZMin, 0, places=4, msg="flush with the bottom")
        self.assertAlmostEqual(box.ZMax, 20, places=4)

    def test_too_far_away_nothing_snaps(self):
        (hole,) = [p for p in blocks.found(self.plate) if p.kind == "hole" and p.origin.z > 9
                   and abs(p.origin.x - 10) < 1e-6]
        self.near(self.pin, hole.origin, offset=V(0, 0, 200))
        self.assertIsNone(snap.snap(self.pin))
        self.assertIsNone(self.joint_between(self.pin, self.plate))

    def test_a_part_already_joined_isnt_snapped_again(self):
        (hole,) = [p for p in blocks.found(self.plate) if p.kind == "hole" and p.origin.z > 9
                   and abs(p.origin.x - 10) < 1e-6]
        self.near(self.pin, hole.origin)
        snap.snap(self.pin)
        self.assertIsNone(snap.snap(self.pin), "joined to it already")

    def test_the_nearest_fitting_point(self):
        blind = next(p for p in blocks.found(self.plate) if p.kind == "hole" and abs(p.origin.x - 20) < 1e-6)
        self.near(self.pin, blind.origin, offset=V(1, 0, 6))
        snap.snap(self.pin)
        box = self.pin.Shape.BoundBox
        self.assertAlmostEqual(box.Center.x, 20, places=4, msg="into the blind hole, the nearest")
        self.assertAlmostEqual(box.ZMax, 10, places=4)


class AfterASnap(_Snap, unittest.TestCase):
    """What the box after a snap changes (the user, 2026-12-04: "a dialog box should appear asking if I want an
    offset or if the orientation should be flipped", for the pin, the screw and the tongue): how far it stands out
    of the face (0: flush), and which side it goes in from."""

    def pin_from_the_top(self):
        (hole,) = [p for p in blocks.found(self.plate) if p.kind == "hole" and p.origin.z > 9
                   and abs(p.origin.x - 10) < 1e-6]
        self.near(self.pin, hole.origin)
        joint = snap.snap(self.pin)
        self.assertAlmostEqual(self.pin.Shape.BoundBox.ZMax, 10, places=4, msg="flush")
        return joint

    def test_offset_out_of_the_face(self):
        joint = self.pin_from_the_top()
        snap.adjust(joint, 4)
        self.assertAlmostEqual(self.pin.Shape.BoundBox.ZMax, 14, places=4, msg="4 mm out of the top")
        self.assertAlmostEqual(snap.offset_of(joint), 4, places=6)
        snap.adjust(joint, -3)
        self.assertAlmostEqual(self.pin.Shape.BoundBox.ZMax, 7, places=4, msg="3 mm down in the hole")
        snap.adjust(joint, 0)
        self.assertAlmostEqual(self.pin.Shape.BoundBox.ZMax, 10, places=4, msg="flush again")
        self.assertAlmostEqual(self.pin.Shape.BoundBox.Center.x, 10, places=4, msg="still in its hole")

    def test_flip_goes_in_from_the_other_side(self):
        joint = self.pin_from_the_top()
        self.assertTrue(snap.can_flip(joint), "a hole through the plate")
        joint = snap.flip(joint)
        self.assertEqual(joint.JointType, "Revolute")
        box = self.pin.Shape.BoundBox
        self.assertAlmostEqual(box.ZMin, 0, places=4, msg="flush with the bottom")
        self.assertAlmostEqual(box.ZMax, 20, places=4)
        self.assertAlmostEqual(box.Center.x, 10, places=4)
        self.assertEqual(len([j for j in assembly.joint_group(assembly.assembly_of(self.doc)).Group
                              if joints._joins(j) == {self.pin, self.plate}]), 1, "one joint, not two")
        joint = snap.flip(joint)
        self.assertAlmostEqual(self.pin.Shape.BoundBox.ZMax, 10, places=4, msg="back on top")

    def test_flip_keeps_the_offset(self):
        joint = self.pin_from_the_top()
        snap.adjust(joint, 2)
        joint = snap.flip(joint)
        self.assertAlmostEqual(self.pin.Shape.BoundBox.ZMin, -2, places=4, msg="2 mm out of the bottom")

    def test_a_blind_hole_has_one_way_in(self):
        blind = next(p for p in blocks.found(self.plate) if p.kind == "hole" and abs(p.origin.x - 20) < 1e-6)
        self.near(self.pin, blind.origin, offset=V(1, 0, 6))
        joint = snap.snap(self.pin)
        self.assertFalse(snap.can_flip(joint))

    def test_a_screw_raised(self):
        threaded = next(p for p in blocks.found(self.plate) if p.kind == "threaded hole")
        self.screw.Placement = FreeCAD.Placement(threaded.origin + V(3, -2, 12), FreeCAD.Rotation(V(1, 0, 0), 175))
        self.doc.recompute()
        joint = snap.snap(self.screw)
        snap.adjust(joint, 1.5)
        self.assertAlmostEqual(self.screw.Shape.BoundBox.ZMin, 3.5, places=4)
        self.assertAlmostEqual(self.screw.Shape.BoundBox.ZMax, 15.5, places=4)

    def test_a_tongue_out_of_its_slot(self):
        slotted = max((p for p in blocks.found(self.plate) if p.kind == "slot"), key=lambda p: p.origin.z)
        self.tongue.Placement = FreeCAD.Placement(slotted.origin + V(1, 1, 10), FreeCAD.Rotation(V(1, 0, 0), 180))
        self.doc.recompute()
        joint = snap.snap(self.tongue)
        snap.adjust(joint, 2)
        box = self.tongue.Shape.BoundBox
        self.assertAlmostEqual(box.ZMin, 7, places=4, msg="2 mm less deep in the slot")
        self.assertAlmostEqual(box.Center.y, 20, places=4)


if __name__ == "__main__":
    unittest.main()
