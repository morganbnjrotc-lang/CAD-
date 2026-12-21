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

    def test_a_hole_already_filled_takes_no_other(self):
        """Engine batch 7 (POLISH #105): Snap Together on the spark plug, from beside the engine, put its terminal into
        the piston's wrist pin hole, which the wrist pin fills."""
        (through,) = [p for p in blocks.found(self.plate) if p.kind == "hole" and p.origin.z > 9
                      and abs(p.origin.x - 10) < 1e-6]
        self.near(self.pin, through.origin)
        self.assertIsNotNone(snap.snap(self.pin))
        second = assembly.new_part(self.doc)
        rod = second.newObject("PartDesign::AdditiveCylinder", "Rod")
        rod.Radius, rod.Height = 3, 20
        second.Placement.Base = V(250, 0, 0)
        self.doc.recompute()
        self.near(second, through.origin + V(0, 0, 25))  # over the filled hole, and the pin in it
        self.assertIsNotNone(snap.snap(second, near=0))
        joint = self.joint_between(second, self.plate)
        self.assertIsNotNone(joint, "into the plate's free hole, not onto the pin")
        box = second.Shape.BoundBox
        self.assertAlmostEqual(box.Center.x, 20, places=4, msg="the blind hole")
        self.assertAlmostEqual(box.Center.y, 10, places=4)

    def loose_block(self):
        """A block with a 1/4 in hole (6.35 mm: loose for the 6 mm pin) at (100, 50), beside the pin."""
        loose = assembly.new_part(self.doc)
        block = loose.newObject("PartDesign::AdditiveBox", "Box")
        block.Length, block.Width, block.Height = 20, 20, 10
        bore = loose.newObject("PartDesign::SubtractiveCylinder", "Bore")
        bore.Radius, bore.Height = 3.175, 10
        bore.Placement.Base = V(10, 10, 0)
        loose.Placement.Base = V(90, 40, 0)
        self.doc.recompute()
        (mouth,) = [p for p in blocks.found(loose) if p.kind == "hole" and p.origin.z > 9]
        return loose, mouth

    def test_from_any_distance_a_fit_of_its_size_first(self):
        """Engine batch 7 (POLISH #111): Snap Together on the spark plug put its 6 mm terminal into the rod's free
        1/4 in wrist pin hole, nearer than the head's thread it is made for. From any distance (Snap Together), a
        point of its own size comes before a looser one."""
        loose, mouth = self.loose_block()
        self.near(self.pin, mouth.origin, V(0, 0, 30))  # 30 mm over the loose hole, 70 from the plate's
        self.assertIsNotNone(snap.snap(self.pin, near=0))
        self.assertIsNone(self.joint_between(self.pin, loose), "not the looser hole, though nearer")
        self.assertIsNotNone(self.joint_between(self.pin, self.plate), "a hole of its size")

    def test_let_go_over_a_looser_hole_it_goes_there(self):
        """A drag: where it was let go wins (a 6 mm pin in a 1/4 in hole turns in it)."""
        loose, mouth = self.loose_block()
        self.near(self.pin, mouth.origin)
        self.assertIsNotNone(snap.snap(self.pin))
        self.assertIsNotNone(self.joint_between(self.pin, loose))

    def test_only_where_it_can_come_from(self):
        """Engine batch 7 (POLISH #106): Snap Together on the spark plug, beside and below the head, put it in from the
        combustion chamber, up through the head; the piston is in the way there. A mouth whose way out is blocked
        by a part shown takes nothing; a part hidden isn't in the way (the cylinder hidden to reach the piston)."""
        slab = assembly.new_part(self.doc)
        box = slab.newObject("PartDesign::AdditiveBox", "Box")
        box.Length, box.Width, box.Height = 60, 40, 10
        slab.Placement.Base = V(0, 0, -30)  # under the plate, 20 mm below its bottom
        self.doc.recompute()
        start = FreeCAD.Placement(V(10, 20, -100), FreeCAD.Rotation())  # below, pointing up at the through hole
        self.pin.Placement = start
        self.doc.recompute()
        self.assertIsNotNone(snap.snap(self.pin, near=0))
        self.doc.recompute()
        box = self.pin.Shape.BoundBox
        self.assertAlmostEqual(box.ZMax, 10, places=4, msg="in from the top: the slab is in the bottom's way")
        self.assertAlmostEqual(box.Center.x, 10, places=4)
        for joint in [j for j in assembly.joint_group(assembly.assembly_of(self.doc)).Group if self.pin in joints._joins(j)]:
            self.doc.removeObject(joint.Name)
        slab.Visibility = False
        self.pin.Placement = start
        self.doc.recompute()
        self.assertIsNotNone(snap.snap(self.pin, near=0))
        self.doc.recompute()
        self.assertAlmostEqual(self.pin.Shape.BoundBox.ZMin, 0, places=4, msg="hidden: in from below, flush")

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


class Seats(_Snap, unittest.TestCase):
    """Engine batch 7: a bearing pressed into its seat is held there, a shaft turning in its bore (POLISH #99); a flat
    end sits on the face of a chamfered hole, as a spark plug's seat on the head, and a countersunk head nests in the
    countersink (#103); a pin through a hole can sit in the middle of it (#102, the piston's wrist pin)."""

    def setUp(self):
        super().setUp()
        self.block = assembly.new_part(self.doc)
        self.primitive(self.block, "AdditiveBox", V(300, 0, 0), Length=60, Width=40, Height=20)
        self.primitive(self.block, "SubtractiveCylinder", V(315, 20, 12), Radius=14, Height=8)  # the seat
        self.primitive(self.block, "SubtractiveCylinder", V(315, 20, 0), Radius=6.35, Height=20)
        self.primitive(self.block, "SubtractiveCylinder", V(345, 20, 0), Radius=3, Height=20)
        self.primitive(self.block, "SubtractiveCone", V(345, 20, 19), Radius1=3, Radius2=4, Height=1)  # its chamfer
        assembly.set_grounded(self.block, True)  # held, as the crankcase is: the parts come to it

    def primitive(self, body, kind, at, **values):
        made = body.newObject(f"PartDesign::{kind}", kind)
        for name, value in values.items():
            setattr(made, name, value)
        made.Placement.Base = at
        self.doc.recompute()
        self.assertTrue(made.isValid(), made.getStatusString())
        return made

    def top_of(self, x, size):
        (point,) = [p for p in blocks.found(self.block) if abs(p.origin.x - x) < 1e-6 and abs(p.size - size) < 1e-6
                    and p.direction.z > 0.5 and p.origin.z > 15]
        return point

    def test_a_flat_end_sits_on_a_chamfered_holes_face(self):
        self.near(self.pin, self.top_of(345, 6).origin)
        joint = snap.snap(self.pin)
        self.assertEqual(joint.JointType, "Revolute")
        self.assertAlmostEqual(self.pin.Shape.BoundBox.ZMax, 20, places=4, msg="on the face, not down in the chamfer")
        self.assertAlmostEqual(self.pin.Shape.BoundBox.Center.x, 345, places=4)

    def test_a_countersunk_head_nests_in_the_countersink(self):
        screw = assembly.new_part(self.doc)
        self.primitive(screw, "AdditiveCylinder", V(0, 0, 0), Radius=3, Height=8)
        self.primitive(screw, "AdditiveCone", V(0, 0, 8), Radius1=3, Radius2=4, Height=1)
        screw.Placement.Base = V(250, 0, 0)
        self.doc.recompute()
        self.near(screw, self.top_of(345, 6).origin)
        self.assertIsNotNone(snap.snap(screw))
        box = screw.Shape.BoundBox
        self.assertAlmostEqual(box.ZMax, 20, places=4, msg="its head's top flush with the face")
        self.assertAlmostEqual(box.ZMin, 11, places=4)

    def test_a_bearing_pressed_into_its_seat_is_held(self):
        from studio.services import library

        bearing = library.make(self.doc, "Ball bearing", "6001")
        self.near(bearing, self.top_of(315, 28).origin)
        self.assertIsNotNone(snap.snap(bearing))
        self.assertEqual(self.joint_between(bearing, self.block).JointType, "Fixed", "pressed in: held")
        box = bearing.Shape.BoundBox
        self.assertAlmostEqual(box.ZMin, 12, places=4)
        self.assertAlmostEqual(box.ZMax, 20, places=4)
        shaft = assembly.new_part(self.doc)
        self.primitive(shaft, "AdditiveCylinder", V(0, 0, 0), Radius=6, Height=30)
        shaft.Placement.Base = V(400, 0, 0)
        self.doc.recompute()
        (bore,) = [p for p in blocks.found(bearing) if p.kind == "hole" and p.direction.z > 0.5]
        self.near(shaft, bore.origin)
        self.assertIsNotNone(snap.snap(shaft))
        self.assertEqual(self.joint_between(shaft, bearing).JointType, "Revolute", "a shaft turns in its bore")


class GearsOnShafts(_Snap, unittest.TestCase):
    """A gear's bore onto a shaft: on a part that stays put (the plate's 4 mm boss) it turns on it, an idler; on a
    shaft that turns (one turning in the plate's hole) it is keyed to it and turns with it. The engine's crank gear,
    clicked onto the crankshaft's end, went on turning freely and the crankshaft didn't turn the cam (batch 9)."""

    def setUp(self):
        super().setUp()
        from studio.services import library

        assembly.set_grounded(self.plate, True)
        self.gear = library.make(self.doc, "Spur gear", "module 1", teeth=16)  # a 4 mm bore
        self.doc.recompute()

    def over(self, x, y, z):
        """The gear (made pointing up, its bore from z = 0) put with its bore's bottom at (x, y, z)."""
        self.gear.Placement = FreeCAD.Placement(V(x, y, z), FreeCAD.Rotation())
        self.doc.recompute()

    def test_on_a_stub_of_a_part_that_stays_it_turns_on_it(self):
        self.over(10, 34, 19)  # over the boss's top (z 18)
        self.assertIsNotNone(snap.snap(self.gear))
        self.assertEqual(self.joint_between(self.gear, self.plate).JointType, "Revolute")

    def test_on_a_shaft_that_turns_it_is_keyed_to_it(self):
        shaft = assembly.new_part(self.doc)
        journal = shaft.newObject("PartDesign::AdditiveCylinder", "Journal")
        journal.Radius, journal.Height = 3, 14
        stub = shaft.newObject("PartDesign::AdditiveCylinder", "Stub")
        stub.Radius, stub.Height = 2, 8
        stub.Placement.Base = V(0, 0, 14)
        shaft.Placement.Base = V(200, 0, 0)
        self.doc.recompute()
        (hole,) = [p for p in blocks.found(self.plate) if p.kind == "hole" and p.origin.z > 9
                   and abs(p.origin.x - 10) < 1e-6 and abs(p.origin.y - 20) < 1e-6]
        # the journal down through the plate's hole from its shoulder, the stub standing above the plate (z 10 to 18)
        (shoulder,) = [p for p in blocks.found(shaft) if p.kind == "pin" and abs(p.size - 6) < 1e-6
                       and abs(p.origin.z - 14) < 1e-6]
        snap.join("Revolute", self.plate, hole, shaft, shoulder)
        self.assertEqual(self.joint_between(shaft, self.plate).JointType, "Revolute", "the shaft turns in its hole")
        self.assertAlmostEqual(shaft.Shape.BoundBox.ZMax, 18, places=4)
        self.over(10, 20, 19)
        self.assertIsNotNone(snap.snap(self.gear))
        self.assertEqual(self.joint_between(self.gear, shaft).JointType, "Fixed", "keyed: it turns with the shaft")


class Centered(_Snap, unittest.TestCase):
    """A pin through a hole put in its middle (POLISH #102): the piston's wrist pin, through both sides of its skirt."""

    def test_in_the_middle_of_a_through_hole(self):
        (hole,) = [p for p in blocks.found(self.plate) if p.kind == "hole" and p.origin.z > 9
                   and abs(p.origin.x - 10) < 1e-6]
        self.near(self.pin, hole.origin)
        joint = snap.snap(self.pin)
        self.assertTrue(snap.can_center(joint))
        snap.adjust(joint, snap.centered(joint))
        box = self.pin.Shape.BoundBox
        self.assertAlmostEqual(box.ZMax, 15, places=4, msg="20 long, its middle in the 10 mm plate's")
        self.assertAlmostEqual(box.ZMin, -5, places=4)
        self.assertAlmostEqual(snap.offset_of(joint), 5, places=6)

    def test_through_both_sides_of_a_skirt(self):
        tube = assembly.new_part(self.doc)
        outer = tube.newObject("PartDesign::AdditiveCylinder", "Outer")
        outer.Radius, outer.Height = 20, 30
        inner = tube.newObject("PartDesign::SubtractiveCylinder", "Inner")
        inner.Radius, inner.Height = 17, 30
        cross = tube.newObject("PartDesign::SubtractiveCylinder", "Cross")
        cross.Radius, cross.Height = 3, 50
        cross.Placement = FreeCAD.Placement(V(0, -25, 15), FreeCAD.Rotation(V(1, 0, 0), -90))
        tube.Placement.Base = V(0, 200, 0)
        assembly.set_grounded(tube, True)  # held, as the piston is in its bore: the pin comes to it
        pin = assembly.new_part(self.doc)
        rod = pin.newObject("PartDesign::AdditiveCylinder", "Rod")
        rod.Radius, rod.Height = 3, 36
        pin.Placement = FreeCAD.Placement(V(0, 160, 15), FreeCAD.Rotation(V(1, 0, 0), -90))
        self.doc.recompute()
        joint = snap.snap(pin, near=0)
        self.assertIsNotNone(joint, "into the skirt's hole: its ends aren't circles (#101)")
        self.assertEqual(self.joint_between(pin, tube).JointType, "Revolute")
        self.assertTrue(snap.can_center(joint))
        snap.adjust(joint, snap.centered(joint))
        box = pin.Shape.BoundBox
        self.assertAlmostEqual(box.YMin, 182, places=3, msg="its middle on the skirt's axis")
        self.assertAlmostEqual(box.YMax, 218, places=3)
        self.assertAlmostEqual(box.Center.z, 15, places=4)

    def test_a_blind_hole_has_no_middle_to_go_to(self):
        blind = next(p for p in blocks.found(self.plate) if p.kind == "hole" and abs(p.origin.x - 20) < 1e-6)
        self.near(self.pin, blind.origin, offset=V(1, 0, 6))
        self.assertFalse(snap.can_center(snap.snap(self.pin)))


if __name__ == "__main__":
    unittest.main()
