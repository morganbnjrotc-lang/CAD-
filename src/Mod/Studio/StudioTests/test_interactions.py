# SPDX-License-Identifier: LGPL-2.1-or-later
"""Interactions (PLAN 5.10, docs/adr/0028): studio.services.interactions.

Parts that act on each other without being joined: gears turning by their tooth ratio (FreeCAD's gear joint, from
each gear's pitch diameter), a follower held against its cam (FreeCAD's distance joint at 0: its flat face on the
cam's round face), and a part never passing through another when dragged (`stop_at_contact`: moved back to where
it last touched).

Checked with FreeCAD's solver driving the joints (studio.services.joints.Drive), as the joint tests are.
"""

import math
import unittest
import uuid

import FreeCAD
import Part

from studio.services import assembly, interactions, joints

V = FreeCAD.Vector
UP = V(0, 0, 1)


def turned(start, now, axis=UP):
    a = start.Rotation.multVec(V(1, 0, 0))
    b = now.Rotation.multVec(V(1, 0, 0))
    return math.degrees(math.atan2(a.cross(b).dot(axis), a.dot(b)))


class _Design:
    def setUp(self):
        self.addCleanup(self.close)
        self.doc = FreeCAD.newDocument(f"Interact_{uuid.uuid4().hex[:8]}")
        self.base = self.box(V(-60, -60, -10), 200, 120, 10)  # grounded

    def close(self):
        if self.doc.Name in FreeCAD.listDocuments():
            FreeCAD.closeDocument(self.doc.Name)

    def box(self, where, length, width, height):
        body = assembly.new_part(self.doc)
        shape = body.newObject("PartDesign::AdditiveBox", "Shape")
        shape.Length, shape.Width, shape.Height = length, width, height
        self.doc.recompute()
        body.Placement.Base = where
        self.doc.recompute()
        return body

    def disc(self, where, radius, height=5, offset=V(0, 0, 0)):
        """A round part on a 4 mm bore at `where` (its turning axis); `offset`: its round face's middle off it."""
        body = assembly.new_part(self.doc)
        sketch = body.newObject("Sketcher::SketchObject", "Sketch")
        sketch.AttachmentSupport = [(body.Origin.OriginFeatures[3], "")]
        sketch.MapMode = "FlatFace"
        sketch.addGeometry(Part.Circle(offset, UP, radius))
        sketch.addGeometry(Part.Circle(V(0, 0, 0), UP, 2))
        pad = body.newObject("PartDesign::Pad", "Pad")
        pad.Profile, pad.Length = sketch, height
        self.doc.recompute()
        body.Placement.Base = where
        self.doc.recompute()
        return body, pad

    def held(self, part, kind, along=None):
        """`part` held to the base where it is: turning about the vertical axis through its bore (Revolute), or
        sliding along `along` (Slider), set exactly as snapping sets a joint's frames."""
        from studio.services import blocks, snap

        if kind == "Revolute":
            bore = next(p for p in blocks.found(part) if p.kind == "hole" and p.direction.z < 0)
            at, spot = bore.origin, bore.spot
            mine = blocks.Point("pin", 4, at, V(0, 0, -1), spot=spot)
            base = blocks.Point("hole", 4, at, UP, spot=(self.base, [f"{self.base.Tip.Name}.Face6"]))
        else:
            box = part.Shape.BoundBox
            at = V(box.Center.x, box.Center.y, box.ZMin)
            mine = blocks.Point("tongue", 1, at, V(0, 0, -1), spot=(part, [f"{part.Tip.Name}.Face5"]), along=along)
            base = blocks.Point("slot", 1, at, UP, spot=(self.base, [f"{self.base.Tip.Name}.Face6"]), along=along)
        joint = snap.join(kind, self.base, base, part, mine)
        self.assertTrue(joints.is_met(joint), f"{part.Label} held where it was")
        return joint


class Gears(_Design, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.small, _ = self.disc(V(0, 0, 0), 10)  # 20 teeth, module 1: a 20 mm pitch circle
        self.big, _ = self.disc(V(30, 0, 0), 20)  # 40 teeth
        self.small_axle = self.held(self.small, "Revolute")
        self.big_axle = self.held(self.big, "Revolute")

    def test_a_gear_pair_turns_by_its_tooth_ratio(self):
        mesh = interactions.mesh_gears(self.small, 20, self.big, 40, module=1)
        self.assertEqual(mesh.JointType, "Gears")
        start_small, start_big = (FreeCAD.Placement(p.Placement) for p in (self.small, self.big))
        drive = joints.Drive(self.small_axle, turn="pi/2*time", seconds=1.0)
        try:
            drive.show(len(drive) - 1)
            small = turned(start_small, self.small.Placement)
            big = turned(start_big, self.big.Placement)
        finally:
            drive.close()
        self.assertAlmostEqual(abs(small), 90, delta=1.0)
        self.assertAlmostEqual(big, -small / 2, delta=1.0, msg="half as fast, the other way")

    def test_gears_too_far_apart_are_said(self):
        self.doc.removeObject(self.big_axle.Name)  # off its axle, moved
        self.big.Placement.Base = V(45, 0, 0)
        self.doc.recompute()
        with self.assertRaisesRegex(ValueError, "apart"):
            interactions.mesh_gears(self.small, 20, self.big, 40, module=1)


class Cam(_Design, unittest.TestCase):
    """An eccentric cam (a 20 mm disc, its middle 8 mm off its axle) turning; a follower block on a slider along X,
    its flat left face against the cam."""

    def setUp(self):
        super().setUp()
        self.cam, _ = self.disc(V(0, 0, 0), 20, offset=V(8, 0, 0))
        self.axle = self.held(self.cam, "Revolute")
        self.follower = self.box(V(40, -5, 0), 20, 10, 5)
        self.slide = self.held(self.follower, "Slider", along=V(1, 0, 0))

    def face_x(self):
        return self.follower.Shape.BoundBox.XMin

    def test_the_follower_stays_against_the_cam(self):
        round_face = next(f"Face{n}" for n, f in enumerate(self.cam.Shape.Faces, 1)
                          if f.Surface.TypeId == "Part::GeomCylinder" and abs(f.Surface.Radius - 20) < 1e-6)
        interactions.follow(self.follower, f"{self.follower.Tip.Name}.Face1", self.cam,
                            f"{self.cam.Tip.Name}.{round_face}")
        self.assertAlmostEqual(self.face_x(), 28, places=3, msg="against the cam's far side")
        start = FreeCAD.Placement(self.cam.Placement)
        drive = joints.Drive(self.axle, turn="pi*time", seconds=1.0)  # half a turn
        try:
            seen = []
            for frame in range(0, len(drive), max(1, len(drive) // 6)):
                drive.show(frame)
                angle = math.radians(turned(start, self.cam.Placement))  # as far as the cam has turned
                seen.append((round(self.face_x(), 3), round(8 * math.cos(angle) + 20, 3)))
        finally:
            drive.close()
        self.assertLess(seen[-1][0], 13, f"the cam turned half way round: {seen}")
        for got, expected in seen:
            self.assertAlmostEqual(got, expected, delta=0.05, msg=seen)


class Contact(_Design, unittest.TestCase):
    """A hammer (a free block) dragged into a pin (a block on a slider): it stops where it touches."""

    def setUp(self):
        super().setUp()
        self.pin = self.box(V(50, -5, 0), 10, 10, 10)
        self.held(self.pin, "Slider", along=V(1, 0, 0))
        self.hammer = self.box(V(0, -5, 0), 10, 10, 10)
        self.doc.recompute()
        self.pin_place = FreeCAD.Placement(self.pin.Placement)

    def test_a_dragged_part_stops_where_it_touches(self):
        before = {p.Name: FreeCAD.Placement(p.Placement) for p in assembly.parts(self.doc)}
        self.hammer.Placement.Base = V(55, -5, 0)  # the drag went right through
        stopped = interactions.stop_at_contact(self.doc, before)
        self.assertEqual([p.Name for p in stopped], [self.hammer.Name])
        self.assertAlmostEqual(self.hammer.Shape.BoundBox.XMax, self.pin.Shape.BoundBox.XMin, delta=0.05)
        self.assertLessEqual(self.hammer.Shape.common(self.pin.Shape).Volume, 1e-3)
        self.assertTrue(self.pin.Placement.isSame(self.pin_place, 1e-9))

    def test_a_loose_part_being_placed_isnt_stopped(self):
        """Only a part on a joint (a mechanism's) stops at contact: a loose one is being put somewhere, and may
        pass over others on its way (to snap where it fits, PLAN 5.9)."""
        before = {p.Name: FreeCAD.Placement(p.Placement) for p in assembly.parts(self.doc)}
        self.hammer.Placement.Base = V(55, -5, 0)
        self.assertEqual(interactions.stop_at_contact(self.doc, before, grabbed=self.hammer), [])
        self.assertAlmostEqual(self.hammer.Placement.Base.x, 55, places=9)

    def test_a_part_on_a_joint_stops(self):
        self.held(self.hammer, "Slider", along=V(1, 0, 0))
        before = {p.Name: FreeCAD.Placement(p.Placement) for p in assembly.parts(self.doc)}
        self.hammer.Placement.Base = V(55, -5, 0)
        self.assertEqual([p.Name for p in interactions.stop_at_contact(self.doc, before, grabbed=self.hammer)],
                         [self.hammer.Name])
        self.assertAlmostEqual(self.hammer.Shape.BoundBox.XMax, self.pin.Shape.BoundBox.XMin, delta=0.05)

    def test_a_move_that_touches_nothing_stays(self):
        before = {p.Name: FreeCAD.Placement(p.Placement) for p in assembly.parts(self.doc)}
        self.hammer.Placement.Base = V(20, -5, 0)
        self.assertEqual(interactions.stop_at_contact(self.doc, before), [])
        self.assertAlmostEqual(self.hammer.Placement.Base.x, 20, places=9)

    def test_joined_parts_may_overlap(self):
        """A pin pressed in its hole overlaps it on purpose: parts joined to each other aren't stopped."""
        joints.make(self.doc, "Rigid", (self.pin, [f"{self.pin.Tip.Name}.Face6"]),
                    (self.hammer, [f"{self.hammer.Tip.Name}.Face5"]))
        self.doc.recompute()
        before = {p.Name: FreeCAD.Placement(p.Placement) for p in assembly.parts(self.doc)}
        self.hammer.Placement.Base = self.hammer.Placement.Base + V(0, 0, -3)
        self.assertEqual(interactions.stop_at_contact(self.doc, before), [])


if __name__ == "__main__":
    unittest.main()
