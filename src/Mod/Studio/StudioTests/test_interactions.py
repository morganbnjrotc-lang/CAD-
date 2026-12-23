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
            box = Part.getShape(part).BoundBox
            at = V(box.Center.x, box.Center.y, box.ZMin)
            tip = (part.getLinkedObject() if part.TypeId == "App::Link" else part).Tip.Name  # a link: Clone's
            mine = blocks.Point("tongue", 1, at, V(0, 0, -1), spot=(part, [f"{tip}.Face5"]), along=along)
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
        self.assert_turn_the_other_way_half_as_fast()

    def test_a_gear_turned_over_still_turns_the_other_way(self):
        """A gear's bore circle may face either way: the engine's crank gear went onto its stub one way, the cam
        gear the other, and meshed they turned the same way, as a belt turns its pulleys (engine batch 9)."""
        self.doc.removeObject(self.big_axle.Name)
        self.big.Placement = FreeCAD.Placement(V(30, 0, 5), FreeCAD.Rotation(V(1, 0, 0), 180))
        self.doc.recompute()
        self.big_axle = self.held(self.big, "Revolute")
        interactions.mesh_gears(self.small, 20, self.big, 40, module=1)
        self.assert_turn_the_other_way_half_as_fast()

    def assert_turn_the_other_way_half_as_fast(self):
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

    def test_meshed_their_teeth_fall_between_each_others(self):
        """Library gears meshed with their teeth through each other's (engine batch 9: 35 mm³ of the crank gear's
        teeth inside the cam gear's): the gear free on its axle is turned until its teeth fall in the gaps."""
        from studio.services import library

        for obj in (self.small_axle, self.big_axle, self.small, self.big):
            self.doc.removeObject(obj.Name)
        small = library.make(self.doc, "Spur gear", "module 1", teeth=16)
        big = library.make(self.doc, "Spur gear", "module 1", teeth=32)
        big.Placement = FreeCAD.Placement(V(24, 0, 0), FreeCAD.Rotation(UP, 1.3))
        self.doc.recompute()
        self.held(small, "Revolute")
        self.held(big, "Revolute")

        def overlap():
            return Part.getShape(small).common(Part.getShape(big)).Volume

        self.assertGreater(overlap(), 1.0, "their teeth through each other to start with")
        interactions.mesh(small, big)
        self.assertLess(overlap(), 0.01, "mm³")

    def test_inch_gears_mesh(self):
        """The engine's oil pump: two 24 DP gears (an inch size, POLISH #156) failed to mesh, their module read
        from the size's name (engine batch 10, step 48)."""
        from studio.services import library

        for obj in (self.small_axle, self.big_axle, self.small, self.big):
            self.doc.removeObject(obj.Name)
        one = library.make(self.doc, "Spur gear", "24 DP", teeth=12)
        two = library.make(self.doc, "Spur gear", "24 DP", teeth=12)
        two.Placement = FreeCAD.Placement(V(12.7, 0, 0), FreeCAD.Rotation(UP, 2.0))  # 1/2 in: the pitch circles touch
        self.doc.recompute()
        self.held(one, "Revolute")
        self.held(two, "Revolute")
        mesh = interactions.mesh(one, two)
        self.assertEqual(mesh.JointType, "Gears")
        self.assertLess(Part.getShape(one).common(Part.getShape(two)).Volume, 0.01, "mm³: tooth in gap")

    def test_put_back_keeps_them_meshed(self):
        """Put Back brings each turning joint to where it was made: the gear Mesh Gears turned into the other's gaps
        went back to before it was turned, through the other's teeth, and the crankshaft with it 0.008 in off top
        dead center (engine batch 9). The turn is the joint's own: put back, it is where Mesh Gears left it."""
        from studio.services import library

        for obj in (self.small_axle, self.big_axle, self.small, self.big):
            self.doc.removeObject(obj.Name)
        small = library.make(self.doc, "Spur gear", "module 1", teeth=16)
        big = library.make(self.doc, "Spur gear", "module 1", teeth=32)
        big.Placement = FreeCAD.Placement(V(24, 0, 0), FreeCAD.Rotation(UP, 1.3))
        self.doc.recompute()
        small_axle = self.held(small, "Revolute")
        self.held(big, "Revolute")
        interactions.mesh(small, big)
        meshed = {p.Name: FreeCAD.Placement(p.Placement) for p in (small, big)}
        drive = joints.Drive(small_axle, turn="pi/3*time", seconds=1.0)  # turned on, as a drag does
        try:
            drive.show(len(drive) - 1)
        finally:
            drive.close()
        joints.put_back(self.doc)
        for part in (small, big):
            self.assertAlmostEqual(turned(meshed[part.Name], part.Placement), 0, delta=0.01, msg=part.Label)
        self.assertLess(Part.getShape(small).common(Part.getShape(big)).Volume, 0.01, "mm³")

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

    def test_any_face_of_the_follower_picked_its_face_toward_the_cam_is_held(self):
        """The engine's tappet (batch 9): its foot's underside is against the cam, hidden by it, and can't be
        clicked. A click anywhere on the follower: its flat face toward the cam's axis is the one held to it."""
        round_face = next(f"Face{n}" for n, f in enumerate(self.cam.Shape.Faces, 1)
                          if f.Surface.TypeId == "Part::GeomCylinder" and abs(f.Surface.Radius - 20) < 1e-6)
        for picked in ("Face2", "Face6"):  # its far end, its top
            with self.subTest(picked):
                joint = interactions.follow(self.follower, f"{self.follower.Tip.Name}.{picked}", self.cam,
                                            f"{self.cam.Tip.Name}.{round_face}")
                self.assertAlmostEqual(self.face_x(), 28, places=3, msg="its near face against the cam")
                self.doc.removeObject(joint.Name)

    def test_the_cam_picked_first_is_still_the_cam(self):
        round_face = next(f"Face{n}" for n, f in enumerate(self.cam.Shape.Faces, 1)
                          if f.Surface.TypeId == "Part::GeomCylinder" and abs(f.Surface.Radius - 20) < 1e-6)
        cam = (self.cam, f"{self.cam.Tip.Name}.{round_face}")
        follower = (self.follower, f"{self.follower.Tip.Name}.Face6")
        self.assertEqual(interactions.follower_and_cam(cam, follower), (follower, cam))
        self.assertEqual(interactions.follower_and_cam(follower, cam), (follower, cam))

    def test_the_cam_stays_where_it_is(self):
        """Follow Cam brings the follower to the cam; the cam doesn't turn to meet it. The engine's exhaust tappet,
        brought down 5/16 in onto its cam, turned the cam gear half a degree and the crankshaft with it (engine batch
        9). Here the cam is a quarter turn round, where turning it would move its face toward the follower."""
        for joint in (self.axle, self.slide):
            self.doc.removeObject(joint.Name)
        self.cam.Placement.Rotation = FreeCAD.Rotation(UP, 90)
        self.follower.Placement.Base = V(60, -5, 0)
        self.doc.recompute()
        self.axle = self.held(self.cam, "Revolute")
        self.slide = self.held(self.follower, "Slider", along=V(1, 0, 0))
        was = FreeCAD.Placement(self.cam.Placement)
        round_face = next(f"Face{n}" for n, f in enumerate(self.cam.Shape.Faces, 1)
                          if f.Surface.TypeId == "Part::GeomCylinder" and abs(f.Surface.Radius - 20) < 1e-6)
        interactions.follow(self.follower, f"{self.follower.Tip.Name}.Face1", self.cam,
                            f"{self.cam.Tip.Name}.{round_face}")
        self.assertAlmostEqual(turned(was, self.cam.Placement), 0, delta=1e-6, msg="the cam didn't turn")
        middle = self.cam.Shape.getElement(round_face).Surface.Center
        self.assertAlmostEqual(self.face_x(), middle.x + 20, places=3, msg="the follower came to it")
        self.assertFalse(assembly.is_grounded(self.cam), "held only while the follower came")

    def test_put_back_leaves_the_follower_to_its_cam(self):
        """Put Back brings what was dragged back to where it was joined; a follower goes where its cam puts it. It
        was put where its slider was made, and the engine's exhaust tappet, made a slider 3/4 in above its cam, came
        down on the far side of it, through it, the crankshaft 7 degrees off top dead center (engine batch 9). Here
        the follower's slider was made with it across the cam's axis, then it was slid out and put on the cam."""
        self.doc.removeObject(self.slide.Name)
        self.follower.Placement.Base = V(-10, -5, 0)  # its slider made here: the cam's axis inside it
        self.doc.recompute()
        self.slide = self.held(self.follower, "Slider", along=V(1, 0, 0))
        self.follower.Placement.Base = V(40, -5, 0)  # slid out along it
        self.doc.recompute()
        round_face = next(f"Face{n}" for n, f in enumerate(self.cam.Shape.Faces, 1)
                          if f.Surface.TypeId == "Part::GeomCylinder" and abs(f.Surface.Radius - 20) < 1e-6)
        interactions.follow(self.follower, f"{self.follower.Tip.Name}.Face1", self.cam,
                            f"{self.cam.Tip.Name}.{round_face}")
        followed = FreeCAD.Placement(self.cam.Placement)
        self.assertAlmostEqual(self.face_x(), 28, places=3)
        drive = joints.Drive(self.axle, turn="pi/2*time", seconds=1.0)  # turned on, as a drag does
        try:
            drive.show(len(drive) - 1)
        finally:
            drive.close()
        joints.put_back(self.doc)
        self.assertAlmostEqual(turned(followed, self.cam.Placement), 0, delta=0.01, msg="the cam put back")
        self.assertAlmostEqual(self.face_x(), 28, places=3, msg="the follower on it, where it puts it")

    def test_a_cam_turned_so_its_middle_is_off_to_the_side(self):
        """The engine's exhaust cam (batch 9), a quarter turn round from the intake's: its round face's middle is
        off to the side of the follower's line, so the follower's face points past it, not straight at it. That face
        is still the one held to it. (30 degrees here: its middle 4 mm to the side, still on the 10 mm face.)"""
        self.cam.Placement.Rotation = FreeCAD.Rotation(UP, 30)
        self.doc.recompute()
        round_face = next(f"Face{n}" for n, f in enumerate(self.cam.Shape.Faces, 1)
                          if f.Surface.TypeId == "Part::GeomCylinder" and abs(f.Surface.Radius - 20) < 1e-6)
        interactions.follow(self.follower, f"{self.follower.Tip.Name}.Face6", self.cam,
                            f"{self.cam.Tip.Name}.{round_face}")
        middle = self.cam.Shape.getElement(round_face).Surface.Center
        self.assertAlmostEqual(self.face_x(), middle.x + 20, places=3, msg="its near face on the cam")
        self.assertLess(self.follower.Shape.distToShape(self.cam.Shape)[0], 1e-3)

    def test_another_of_the_follower_follows_its_cam_too(self):
        """The engine's exhaust tappet (batch 9): Clone's other of the intake tappet, a link, on its own slider and
        its own cam."""
        copy = assembly.another(self.follower)
        copy.Placement.Base = V(40, -45, 0)
        self.doc.recompute()
        self.held(copy, "Slider", along=V(1, 0, 0))
        cam, _ = self.disc(V(0, -40, 0), 20, offset=V(8, 0, 0))
        self.held(cam, "Revolute")
        round_face = next(f"Face{n}" for n, f in enumerate(cam.Shape.Faces, 1)
                          if f.Surface.TypeId == "Part::GeomCylinder" and abs(f.Surface.Radius - 20) < 1e-6)
        joint = interactions.follow(copy, f"{self.follower.Tip.Name}.Face2", cam, f"{cam.Tip.Name}.{round_face}")
        self.assertEqual(joint.Reference1[0], copy)
        self.assertAlmostEqual(Part.getShape(copy).BoundBox.XMin, 28, places=3, msg="the copy against its cam")
        self.assertAlmostEqual(self.face_x(), 40, places=3, msg="the first follower where it was")

    def test_a_follower_with_no_face_toward_the_cam_is_said(self):
        round_face = next(f"Face{n}" for n, f in enumerate(self.cam.Shape.Faces, 1)
                          if f.Surface.TypeId == "Part::GeomCylinder" and abs(f.Surface.Radius - 20) < 1e-6)
        with self.assertRaisesRegex(ValueError, "face"):
            interactions.follow(self.cam, f"{self.cam.Tip.Name}.{round_face}", self.follower,
                                f"{self.follower.Tip.Name}.Face1")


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

    def test_a_spring_is_squashed_not_run_into(self):
        """The engine's tappet spring, between the tappet's foot and the guide's arm (engine batch 10): the tappet
        rising squashes it (Play draws it shorter); its solid, as built, ran into the arm and stopped the drag."""
        from studio.services import library

        self.held(self.hammer, "Slider", along=V(1, 0, 0))
        (spring,) = library.insert(self.doc, "Compression spring", "6 mm", length=50,
                                   at=[(V(10, 0, 5), V(-1, 0, 0), self.hammer)])
        self.assertAlmostEqual(spring.Shape.optimalBoundingBox().XMax, 50, places=3, msg="up to the pin")
        before = {p.Name: FreeCAD.Placement(p.Placement) for p in assembly.parts(self.doc)}
        for part in (self.hammer, spring):  # moved together, as the solver moves them
            part.Placement.Base += V(20, 0, 0)
        self.doc.recompute()
        self.assertEqual(interactions.stop_at_contact(self.doc, before), [])
        self.assertAlmostEqual(self.hammer.Shape.BoundBox.XMin, 20, places=6)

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

    def test_a_small_turn_is_looked_at_in_a_few_places_however_its_angle_comes(self):
        """The user's engine (batch 9): the crankshaft turned 6 degrees a step, but its turn came out as 354 (a
        rotation's angle may come the long way round), and the step was looked at in 64 places, each part against
        each part round it: the flywheel dragged round shuddered."""
        frame = self.box(V(20, -20, 0), 40, 40, 10)  # round the hammer, touching nothing
        pocket = frame.newObject("PartDesign::SubtractiveBox", "Pocket")
        pocket.Length = pocket.Width = 20
        pocket.Height = 10
        pocket.Placement.Base = V(10, 10, 0)
        self.doc.recompute()
        hammer = self.box(V(35, -5, 0), 10, 10, 10)  # in the pocket, 5 mm clear all round
        self.held(hammer, "Slider", along=V(1, 0, 0))  # part of a mechanism: it may be stopped
        before = {p.Name: FreeCAD.Placement(p.Placement) for p in assembly.parts(self.doc)}
        q = FreeCAD.Rotation(V(0, 0, 1), 6).Q
        turned = FreeCAD.Rotation(-q[0], -q[1], -q[2], -q[3])  # the same turn, the long way round
        self.assertGreater(math.degrees(turned.Angle), 180)
        middle = V(40, 0, 5)
        hammer.Placement = FreeCAD.Placement(middle, turned).multiply(FreeCAD.Placement(-middle, FreeCAD.Rotation()))
        hammer.Placement = hammer.Placement.multiply(before[hammer.Name])
        looked = []

        def counted(*args):
            looked.append(args[0].Name)
            return interactions.overlaps(*args)

        self.assertEqual(interactions.stop_at_contact(self.doc, before, touches=counted), [])
        self.assertLessEqual(len(looked), 4, "where it started, and a few places on the way")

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
