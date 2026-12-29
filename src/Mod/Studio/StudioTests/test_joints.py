# SPDX-License-Identifier: LGPL-2.1-or-later
"""Joints like Fusion's (PLAN 5.4, docs/adr/0022): studio.services.joints.

A joint holds a part to another at a spot on each, and lets it move only as its kind says: Rigid not at all,
Revolute turning about the joint's axis, Slider sliding along it, Cylindrical both, Ball turning any way about
the spot, Screw turning and sliding together by the thread's pitch. Checked with the solver: the moving part is
nudged (turned, slid along, moved across, tilted, in the joint's frame), the assembly solved, and what it kept
compared with what the kind allows.
"""

import math
import os
import shutil
import tempfile
import unittest
import uuid

import FreeCAD

from StudioTests import console
from studio.services import assembly, joints

V = FreeCAD.Vector
Z = V(0, 0, 1)
PITCH = 2.0  # mm per turn


def turn(degrees):
    return FreeCAD.Placement(V(), FreeCAD.Rotation(Z, degrees))


def slide(mm):
    return FreeCAD.Placement(V(0, 0, mm), FreeCAD.Rotation())


ACROSS = FreeCAD.Placement(V(5, 0, 0), FreeCAD.Rotation())
TILT = FreeCAD.Placement(V(), FreeCAD.Rotation(V(1, 0, 0), 20))


def screwed_down(test, below, at, size):
    """A plate of `size` (x, y, z) at `at` on `below`, held by four screws at its corners, each held Rigid to both, as
    the engine's cylinder and head are by their library screws: the plate held four times over, every hold met. Each
    screw's head on the plate's top. Returns the plate, and where it and each screw are."""
    doc = below.Document
    plate = assembly.new_part(doc)
    box = plate.newObject("PartDesign::AdditiveBox", "Box")
    box.Length, box.Width, box.Height = size
    doc.recompute()
    at = V(*at)
    where = {plate: FreeCAD.Placement(at, FreeCAD.Rotation())}
    holds = []
    inset = 4
    for x, y in ((inset, inset), (size[0] - inset, inset), (size[0] - inset, size[1] - inset), (inset, size[1] - inset)):
        screw = assembly.new_part(doc)
        shank = screw.newObject("PartDesign::AdditiveCylinder", "Cylinder")
        shank.Radius, shank.Height = 1, 8
        doc.recompute()
        where[screw] = FreeCAD.Placement(at + V(x, y, size[2]), FreeCAD.Rotation())
        for part in (below, plate):
            face = "Box.Face6" if part is plate else f"{part.Tip.Name}.Face6"
            holds.append((joints.make(doc, "Rigid", (part, [face]), (screw, ["Cylinder.Face2"])), screw))
    for part, placement in where.items():  # each part where it belongs, every hold as they are: all met
        part.Placement = placement
    for held, screw in holds:
        held.Detach1 = held.Detach2 = True  # kept as set, not worked out again from the faces
        # the spot on each side: the screw's origin, in that side's part (FreeCAD may have swapped the sides)
        held.Placement1 = held.Reference1[0].Placement.inverse().multiply(screw.Placement)
        held.Placement2 = held.Reference2[0].Placement.inverse().multiply(screw.Placement)
    test.assertTrue(all(joints.is_met(held) for held, _ in holds), "every hold met")
    return plate, where


class _Joined:
    def setUp(self):
        self.addCleanup(self.close)
        self.doc = FreeCAD.newDocument(f"Joints_{uuid.uuid4().hex[:8]}")
        self.block = assembly.new_part(self.doc)  # the first part: grounded
        box = self.block.newObject("PartDesign::AdditiveBox", "Box")
        box.Length = box.Width = box.Height = 20
        self.doc.recompute()
        self.pin = assembly.new_part(self.doc)
        cylinder = self.pin.newObject("PartDesign::AdditiveCylinder", "Cylinder")
        cylinder.Radius, cylinder.Height = 4, 30
        self.doc.recompute()
        self.pin.Placement.Base = V(40, 0, 0)  # apart from the block, until joined
        self.made = assembly.assembly_of(self.doc)

    def close(self):
        if self.doc.Name in FreeCAD.listDocuments():
            FreeCAD.closeDocument(self.doc.Name)

    def join(self, kind, **options):
        """The pin's bottom face center onto the block's top face center (the joint's axis: up through both)."""
        joint = joints.make(self.doc, kind, (self.block, ["Box.Face6"]), (self.pin, ["Cylinder.Face2"]), **options)
        self.start = FreeCAD.Placement(self.pin.Placement)
        self.frame = self.start.multiply(joint.Placement2)  # the joint's frame, in the design
        return joint

    def nudged(self, nudge):
        """The pin nudged in the joint's frame, the assembly solved: where the pin is, relative to where it was,
        in the joint's frame."""
        moved = self.frame.multiply(nudge).multiply(self.frame.inverse()).multiply(self.start)
        self.pin.Placement = moved
        self.made.solve()
        relative = self.frame.inverse().multiply(self.pin.Placement).multiply(self.start.inverse()).multiply(
            self.frame)
        self.pin.Placement = self.start
        self.made.solve()
        return relative

    def tearDown_joint(self):
        """Between kinds: the joints so far taken out, the pin where it started."""
        for joint in assembly.joint_group(self.made).Group:
            if joint.TypeId == "App::FeaturePython" and hasattr(joint, "JointType"):
                self.doc.removeObject(joint.Name)
        self.pin.Placement = FreeCAD.Placement(V(40, 0, 0), FreeCAD.Rotation())
        self.made.solve()

    def assertSame(self, placement, expected, msg=None):
        self.assertTrue(placement.isSame(expected, 1e-4), f"{msg}: {placement} is not {expected}")

    def assertOnTheAxis(self, placement, msg="moved across: back on the axis"):
        self.assertAlmostEqual(placement.Base.x, 0, places=4, msg=msg)
        self.assertAlmostEqual(placement.Base.y, 0, places=4, msg=msg)

    def assertNotTilted(self, placement, msg="tilted: upright again"):
        self.assertTrue(placement.Rotation.multVec(Z).isEqual(Z, 1e-4), f"{msg}: {placement}")


class Kinds(unittest.TestCase):
    def test_fusions_kinds_in_fusions_order(self):
        self.assertEqual(list(joints.KINDS), ["Rigid", "Revolute", "Slider", "Cylindrical", "Ball", "Screw"])


class Motion(_Joined, unittest.TestCase):
    def test_a_joint_brings_the_parts_together(self):
        self.join("Rigid")
        self.doc.recompute()  # the parts' shapes follow their new places
        top = self.block.Shape.BoundBox
        pin = self.pin.Shape.BoundBox
        self.assertAlmostEqual(pin.Center.x, top.Center.x, places=4)
        self.assertAlmostEqual(pin.Center.y, top.Center.y, places=4)

    def test_rigid_holds_it(self):
        joint = self.join("Rigid")
        self.assertEqual((joint.JointType, joint.Label), ("Fixed", "Rigid"))
        for nudge in (turn(30), slide(5), ACROSS, TILT):
            self.assertSame(self.nudged(nudge), FreeCAD.Placement(), "held")

    def test_revolute_turns_about_its_axis_only(self):
        self.join("Revolute")
        self.assertSame(self.nudged(turn(30)), turn(30), "turned")
        self.assertSame(self.nudged(slide(5)), FreeCAD.Placement(), "slid: back")
        self.assertOnTheAxis(self.nudged(ACROSS))
        self.assertNotTilted(self.nudged(TILT))

    def test_slider_slides_along_its_axis_only(self):
        self.join("Slider")
        self.assertSame(self.nudged(slide(5)), slide(5), "slid")
        self.assertSame(self.nudged(turn(30)), FreeCAD.Placement(), "turned: back")
        self.assertOnTheAxis(self.nudged(ACROSS))
        self.assertNotTilted(self.nudged(TILT))

    def test_cylindrical_turns_and_slides(self):
        self.join("Cylindrical")
        self.assertSame(self.nudged(turn(30)), turn(30), "turned")
        self.assertSame(self.nudged(slide(5)), slide(5), "slid")
        self.assertSame(self.nudged(slide(5).multiply(turn(30))), slide(5).multiply(turn(30)), "both")
        self.assertOnTheAxis(self.nudged(ACROSS))
        self.assertNotTilted(self.nudged(TILT))

    def test_ball_turns_any_way_about_its_spot(self):
        self.join("Ball")
        self.assertSame(self.nudged(turn(30)), turn(30), "turned")
        self.assertSame(self.nudged(TILT), TILT, "tilted")
        self.assertSame(self.nudged(slide(5)), FreeCAD.Placement(), "slid: back")
        self.assertAlmostEqual(self.nudged(ACROSS).Base.Length, 0, places=4, msg="its spot stays put")

    def driven(self, joint, **motion):
        """Where the pin ends, relative to where it was in the joint's frame, once the joint is driven (FreeCAD's
        simulation, joints.Drive) by `motion` over a second; the pin back at its start after."""
        drive = joints.Drive(joint, **motion)
        try:
            drive.show(len(drive) - 1)
            end = FreeCAD.Placement(self.pin.Placement)
        finally:
            drive.close()
        self.assertTrue(self.pin.Placement.isSame(self.start, 1e-6), "back where it was")
        return self.frame.inverse().multiply(end).multiply(self.start.inverse()).multiply(self.frame)

    def test_screw_turns_and_slides_together_by_its_pitch(self):
        joint = self.join("Screw", pitch=PITCH)
        self.assertEqual(joint.Distance, PITCH)
        # its pitch ties the slide to the turn, so it shows only as the screw moves: driven a quarter turn
        moved = self.driven(joint, turn="time*pi/2")
        self.assertAlmostEqual(math.degrees(moved.Rotation.Angle), 90, places=3, msg="turned")
        self.assertAlmostEqual(abs(moved.Base.z), PITCH / 4, places=4, msg="slid a quarter of the pitch")
        self.assertOnTheAxis(moved, msg="on its axis")
        self.assertOnTheAxis(self.nudged(ACROSS))
        self.assertNotTilted(self.nudged(TILT))

    def test_revolute_driven_turns_without_sliding(self):
        joint = self.join("Revolute")
        moved = self.driven(joint, turn="time*pi/2")
        self.assertSame(moved, turn(90), "a quarter turn")

    def test_driving_leaves_nothing_in_the_design(self):
        joint = self.join("Slider")
        names = sorted(o.Name for o in self.doc.Objects)
        self.assertSame(self.driven(joint, slide="time*5"), slide(5), "slid")
        self.assertEqual(sorted(o.Name for o in self.doc.Objects), names)


class Preview(_Joined, unittest.TestCase):
    """The joint's motion shown once made, as Fusion does: the part moves as the joint lets it and comes back."""

    def test_each_kind_that_moves_one_way_shows_it(self):
        reach = 12.0
        self.assertIsNone(joints.preview_motion("Rigid", reach), "nothing to show")
        self.assertIsNone(joints.preview_motion("Ball", reach), "no one way: shown by dragging (5.5)")
        self.assertEqual(set(joints.preview_motion("Revolute", reach)), {"turn"})
        self.assertEqual(set(joints.preview_motion("Slider", reach)), {"slide"})
        self.assertEqual(set(joints.preview_motion("Cylindrical", reach)), {"turn", "slide"})
        self.assertEqual(set(joints.preview_motion("Screw", reach)), {"turn"})
        self.assertIn("12", joints.preview_motion("Slider", reach)["slide"], "as far as the reach")

    def test_a_preview_moves_the_part_and_brings_it_back(self):
        for kind in ("Revolute", "Slider", "Cylindrical", "Screw"):
            with self.subTest(kind=kind):
                self.tearDown_joint()
                joint = self.join(kind)
                drive = joints.Drive(joint, seconds=joints.PREVIEW_SECONDS, **joints.preview_motion(kind, 10.0))
                try:
                    drive.show(len(drive) // 4)
                    self.assertFalse(self.pin.Placement.isSame(self.start, 1e-3), "it moves")
                    drive.show(len(drive) - 1)
                    self.assertTrue(self.pin.Placement.isSame(self.start, 1e-3), "and comes back")
                finally:
                    drive.close()

    def test_parts_held_several_times_over_dont_stop_it(self):
        """The engine (batch 7, POLISH #117): the cylinder held to the crankcase by four library screws, each screw
        held to both parts; every Joint panel's preview failed ("Generation of simulation failed" in red, nothing
        moved). Here a plate on the block, held by four screws, each held to both; the pin stands on the plate and
        turns there. (Their heads on the plate's top, where the pin stands, made OndselSolver's velocity step singular;
        elsewhere it got by: it depends on where the redundant holds are.)"""
        plate, where = screwed_down(self, self.block, (0, 0, 20), (20, 20, 3))
        self.assertEqual(self.made.solve(), 0, "held several times over, every hold met")
        for part, placement in where.items():
            self.assertTrue(part.Placement.isSame(placement, 1e-6), f"{part.Label} stays where it is")
        joint = joints.make(self.doc, "Revolute", (plate, ["Box.Face6"]), (self.pin, ["Cylinder.Face3"]))
        self.start = FreeCAD.Placement(self.pin.Placement)
        drive = joints.Drive(joint, seconds=joints.PREVIEW_SECONDS, **joints.preview_motion("Revolute", 10.0))
        try:
            self.assertGreater(len(drive), 1, "the preview's frames")
            drive.show(len(drive) // 4)
            self.assertFalse(self.pin.Placement.isSame(self.start, 1e-3), "it turns")
        finally:
            drive.close()


class HeldTogether(_Joined, unittest.TestCase):
    """Parts held rigidly together, every hold met, are one body to the solve: the user's engine (batch 10's try) took
    1.5 s at each change to a part, 0.65 s of it the solve, its library screws each held to two parts (POLISH #169).
    A hold not met (a part joined just now, or a spot an edit moved) is still worked out."""

    def setUp(self):
        super().setUp()
        below = self.block  # three plates stacked on the block, each held by four screws held to both
        self.where = {}
        for z in (20, 23, 26):
            below, where = screwed_down(self, below, (0, 0, z), (20, 20, 3))
            self.where.update(where)
        self.top = below

    def test_a_design_held_several_times_over_solves_quickly(self):
        import time

        self.assertEqual(self.made.solve(), 0)
        started = time.perf_counter()
        for _ in range(3):
            self.assertEqual(self.made.solve(), 0)
        took = (time.perf_counter() - started) / 3
        for part, placement in self.where.items():
            self.assertTrue(part.Placement.isSame(placement, 1e-6), f"{part.Label} stays where it is")
        self.assertLess(took, 0.05, f"a solve took {took:.2f} s")

    def test_a_hold_whose_spot_moved_brings_the_part_to_it(self):
        cap = assembly.new_part(self.doc)
        cap.newObject("PartDesign::AdditiveBox", "Box")
        self.doc.recompute()
        cap.Placement = FreeCAD.Placement(V(5, 5, 29), FreeCAD.Rotation())
        held = joints.make(self.doc, "Rigid", (self.top, ["Box.Face6"]), (cap, ["Box.Face5"]))
        held.Detach1 = held.Detach2 = True
        held.Placement1 = held.Reference1[0].Placement.inverse().multiply(cap.Placement)
        held.Placement2 = held.Reference2[0].Placement.inverse().multiply(cap.Placement)
        self.assertEqual(self.made.solve(), 0)
        self.assertTrue(cap.Placement.isSame(FreeCAD.Placement(V(5, 5, 29), FreeCAD.Rotation()), 1e-6), "met: it stays")
        moved = FreeCAD.Placement(V(4, 0, 0), FreeCAD.Rotation())  # an edit moved the spot on the plate 4 mm along x
        if held.Reference1[0] == self.top:
            held.Placement1 = moved.multiply(held.Placement1)
        else:
            held.Placement2 = moved.multiply(held.Placement2)
        self.assertEqual(self.made.solve(), 0)
        self.assertTrue(cap.Placement.Base.isEqual(V(9, 5, 29), 1e-6), f"it follows the spot: {cap.Placement}")
        for part, placement in self.where.items():
            self.assertTrue(part.Placement.isSame(placement, 1e-6), f"{part.Label} stays where it is")

    def test_a_rigid_joint_made_between_parts_apart_still_brings_them_together(self):
        joint = self.join("Rigid")
        self.assertEqual(self.made.solve(), 0)
        self.assertTrue(joints.is_met(joint), "the pin brought onto the block")
        for part, placement in self.where.items():
            self.assertTrue(part.Placement.isSame(placement, 1e-6), f"{part.Label} stays where it is")


class FaceToFace(_Joined, unittest.TestCase):
    """The two spots end up against each other, as Fusion puts them: the parts side by side, not one inside the
    other. FreeCAD lines the spots' frames up the way they already point, and a face's frame points whichever way
    the face was made, so a pin joined by its top face went into the block (the user's try, 2026-12-01).
    FreeCAD's Reverse still turns it the other way."""

    TOP, BOTTOM = "Cylinder.Face3", "Cylinder.Face2"  # the pin's flat ends: outside up, outside down
    TOP_CIRCLE, TOP_CORNER = "Cylinder.Edge3", "Cylinder.Vertex2"

    def joined(self, kind, spot):
        joint = joints.make(self.doc, kind, (self.block, ["Box.Face6"]), (self.pin, [spot]))
        self.doc.recompute()
        return joint

    def overlap(self):
        return self.block.Shape.common(self.pin.Shape).Volume

    def assertStandsOnTheBlock(self, msg):
        self.assertAlmostEqual(self.pin.Shape.BoundBox.ZMin, 20, places=4, msg=f"{msg}: on the block's top")
        self.assertAlmostEqual(self.overlap(), 0, places=3, msg=f"{msg}: not in it")

    def test_a_face_facing_the_same_way_is_turned_round(self):
        for kind in joints.KINDS:
            with self.subTest(kind=kind):
                self.tearDown_joint()
                self.joined(kind, self.TOP)
                self.assertStandsOnTheBlock(f"{kind}, by its top face")

    def test_faces_facing_each_other_already_stay_so(self):
        self.joined("Rigid", self.BOTTOM)
        self.assertStandsOnTheBlock("by its bottom face")
        self.assertTrue(self.pin.Placement.Rotation.isSame(FreeCAD.Rotation(), 1e-6), "upright, as it was")

    def test_a_circle_faces_out_as_its_flat_face(self):
        self.joined("Revolute", self.TOP_CIRCLE)
        self.assertStandsOnTheBlock("by its top circle's center")

    def test_a_corner_has_no_outside_and_is_left_as_freecad_lines_it_up(self):
        self.joined("Rigid", self.TOP_CORNER)
        self.assertTrue(self.pin.Placement.Rotation.isSame(FreeCAD.Rotation(), 1e-6), "upright, not turned")

    def test_reverse_still_turns_it_the_other_way(self):
        joint = self.joined("Rigid", self.TOP)
        joint.Proxy.flipOnePart(joint)  # FreeCAD's Reverse
        self.made.solve()
        self.doc.recompute()
        self.assertGreater(self.overlap(), 1, "into the block, as asked")
        self.made.solve()
        self.doc.recompute()
        self.assertGreater(self.overlap(), 1, "and it stays so")


class AsBuilt(_Joined, unittest.TestCase):
    """Parts already lined up on the joint's axis stay where they were built (engine batch 7, POLISH #100): the
    crankshaft, made in place through its bearings, moved 1/16 in when joined by the journal's end, 5/16 in by its
    face, to put FreeCAD's spots together. Fusion's As-built Joint; parts not lined up still come together. A Rigid
    one keeps parts built in place that touch (engine batch 8: a key built in its keyway, the flywheel round the
    crankshaft's end: their faces that meet are hidden inside); parts apart or one inside the other come together."""

    BUILT = FreeCAD.Placement(V(10, 10, 25), FreeCAD.Rotation(Z, 37))  # 5 mm over the block's top, on its middle

    def built(self, placement=None):
        self.pin.Placement = FreeCAD.Placement(placement or self.BUILT)
        self.doc.recompute()

    def test_a_part_already_on_the_axis_stays_where_it_is(self):
        for kind in ("Revolute", "Cylindrical", "Slider"):
            with self.subTest(kind):
                self.built()
                joint = self.join(kind)
                self.assertSame(self.pin.Placement, self.BUILT, f"{kind}: where it was built")
                self.assertTrue(joints.is_met(joint), kind)
                self.tearDown_joint()

    def test_it_still_moves_as_its_kind_says(self):
        self.built()
        self.join("Revolute")
        self.assertSame(self.nudged(turn(30)), turn(30), "turned")
        self.assertSame(self.nudged(slide(5)), FreeCAD.Placement(), "slid: back")
        self.assertOnTheAxis(self.nudged(ACROSS))

    def test_the_next_joint_leaves_it_where_it_was_built(self):
        """FreeCAD keeps where the parts were before it brought the spots together, and puts them back there when a
        joint is started: the crankshaft, joined as built, went back to that, turned a quarter and 5/16 in along, as
        the connecting rod's joint began."""
        self.built()
        self.join("Revolute")
        wheel = assembly.new_part(self.doc)
        ring = wheel.newObject("PartDesign::AdditiveCylinder", "Ring")
        ring.Radius, ring.Height = 8, 4
        wheel.Placement = FreeCAD.Placement(V(10, 10, 40), FreeCAD.Rotation())  # on the pin's axis, above its top
        self.doc.recompute()
        joints.make(self.doc, "Cylindrical", (self.pin, ["Cylinder.Face3"]), (wheel, ["Ring.Face2"]))
        self.assertSame(self.pin.Placement, self.BUILT, "the pin where it was built")
        self.assertSame(wheel.Placement, FreeCAD.Placement(V(10, 10, 40), FreeCAD.Rotation()), "and the wheel")

    def test_rigid_still_brings_it_together(self):
        self.built()
        self.join("Rigid")
        self.doc.recompute()
        self.assertAlmostEqual(self.pin.Shape.BoundBox.ZMin, 20, places=4, msg="down on the block")

    def test_rigid_keeps_parts_that_touch_where_they_are(self):
        on_top = FreeCAD.Placement(V(13, 7, 20), FreeCAD.Rotation(Z, 37))  # on the block, off its middle, turned
        beside = FreeCAD.Placement(V(24, 10, 0), FreeCAD.Rotation(Z, 37))  # against its side: not where picked
        for name, placement in (("on top", on_top), ("beside", beside)):
            with self.subTest(name):
                self.built(placement)
                joint = self.join("Rigid")
                self.assertSame(self.pin.Placement, placement, f"{name}: where it was built")
                self.assertTrue(joints.is_met(joint), name)
                self.assertSame(self.nudged(ACROSS), FreeCAD.Placement(), f"{name}: held there")
                self.tearDown_joint()

    def test_rigid_again_between_parts_held_together_brings_its_spots_together(self):
        """Parts that touch because a Rigid joint between them put them so weren't built in place: a second Rigid,
        its spots elsewhere, brings them together as picked, so the two disagree (FreeCAD's "Over-constrained",
        POLISH #116), rather than being kept as they are and met for nothing."""
        first = self.join("Rigid")  # the pin onto the block's top
        self.doc.recompute()
        second = joints.make(self.doc, "Rigid", (self.block, ["Box.Face1"]), (self.pin, ["Cylinder.Face2"]))
        self.doc.recompute()
        self.assertFalse(joints.is_met(first) and joints.is_met(second), "the two can't both be met")

    def test_rigid_keeps_a_part_touching_one_held_to_another(self):
        """A part held to one part keeps where it was built when joined Rigid to another it touches: the flywheel,
        its key held to the crankshaft, joined to the crankshaft too (engine batch 8)."""
        self.join("Rigid")  # the pin onto the block's top
        self.doc.recompute()
        cap = assembly.new_part(self.doc)
        top = cap.newObject("PartDesign::AdditiveCylinder", "Top")
        top.Radius, top.Height = 6, 2
        built = FreeCAD.Placement(V(12, 9, 50), FreeCAD.Rotation(Z, 20))  # on the pin's top, off its middle, turned
        cap.Placement = built
        self.doc.recompute()
        joint = joints.make(self.doc, "Rigid", (self.pin, ["Cylinder.Face3"]), (cap, ["Top.Face2"]))
        self.assertSame(cap.Placement, built, "where it was built")
        self.assertTrue(joints.is_met(joint))

    def test_rigid_keeps_a_lofted_part_by_its_curved_side(self):
        """A loft's side is curved every way: FreeCAD frames a spot on it square to the design, not to the part, so
        the frame worked out while FreeCAD had the part moved to the spot is not the one it works out once the part
        is put back (engine batch 8: the intake runner, lofted against the head's side, flipped and thrown off by
        its Rigid joint)."""
        import Part

        runner = assembly.new_part(self.doc)
        ends = []
        for name, z, curve in (("Near", 0, Part.Ellipse(V(), 6, 4)), ("Far", 20, Part.Circle(V(), Z, 5))):
            sketch = runner.newObject("Sketcher::SketchObject", name)
            sketch.Placement = FreeCAD.Placement(V(0, 0, z), FreeCAD.Rotation())
            sketch.addGeometry(curve)
            ends.append(sketch)
        loft = runner.newObject("PartDesign::AdditiveLoft", "Loft")
        loft.Profile, loft.Sections = ends[0], [ends[1]]
        built = FreeCAD.Placement(V(0, 10, 10), FreeCAD.Rotation(V(0, 1, 0), -90))  # against the block's side
        runner.Placement = built
        self.doc.recompute()
        side = next(f"Loft.Face{n}" for n, face in enumerate(loft.Shape.Faces, 1)
                    if face.Surface.TypeId == "Part::GeomBSplineSurface")
        for name, first, second in (("the runner first", (runner, [side]), (self.block, ["Box.Face1"])),
                                    ("the block first", (self.block, ["Box.Face1"]), (runner, [side]))):
            with self.subTest(name):
                runner.Placement = built
                self.made.solve()
                joint = joints.make(self.doc, "Rigid", first, second)
                self.assertSame(runner.Placement, built, f"{name}: where it was built")
                self.doc.recompute()
                self.assertSame(runner.Placement, built, f"{name}: still, once the design is worked out again")
                self.assertTrue(joints.is_met(joint), name)
                self.doc.removeObject(joint.Name)

    def test_rigid_brings_a_part_inside_the_other_out_to_it(self):
        self.built(FreeCAD.Placement(V(13, 7, 15), FreeCAD.Rotation()))  # 5 mm down into the block
        self.join("Rigid")
        self.doc.recompute()
        box = self.pin.Shape.BoundBox
        self.assertAlmostEqual(box.ZMin, 20, places=4, msg="on the block")
        self.assertAlmostEqual(box.Center.x, 10, places=4, msg="on its middle")

    def test_a_part_off_the_axis_comes_to_it(self):
        self.built(FreeCAD.Placement(V(13, 10, 25), FreeCAD.Rotation()))
        self.join("Revolute")
        self.doc.recompute()
        box = self.pin.Shape.BoundBox
        self.assertAlmostEqual(box.Center.x, 10, places=4)
        self.assertAlmostEqual(box.ZMin, 20, places=4)


class NextJoint(_Joined, unittest.TestCase):
    """FreeCAD's joint, as it is made, puts the parts back where they were before the last joint's solve (its joint
    panel's preview undone): a part turned on its joint since went back, and the gear Mesh Gears had just turned to
    put its teeth in the other's gaps (engine batch 9)."""

    def test_a_part_turned_since_stays_turned(self):
        self.join("Revolute")
        turn = FreeCAD.Placement(V(), FreeCAD.Rotation(V(0, 0, 1), 40))
        turned = self.frame.multiply(turn).multiply(self.frame.inverse()).multiply(self.start)
        self.pin.Placement = turned
        self.made.solve()
        other = assembly.new_part(self.doc)
        other.newObject("PartDesign::AdditiveBox", "Box")
        self.doc.recompute()
        other.Placement.Base = V(0, 40, 0)
        self.doc.recompute()
        joints.make(self.doc, "Rigid", (self.block, ["Box.Face4"]), (other, ["Box.Face3"]))
        self.assertTrue(self.pin.Placement.isSame(turned, 1e-6), f"still turned: {self.pin.Placement}")


class PutBack(_Joined, unittest.TestCase):
    """Assemble > Put Back (engine batch 8): parts moved on their joints (dragged, driven) go back where they were
    when joined, each turning or sliding joint at its start. The user's crankshaft was dragged round 22 degrees, and a
    flywheel and key built in place on it wouldn't have met its keyway. Parts held by nothing stay where they are."""

    MOVES = {"Revolute": turn(30), "Cylindrical": turn(30).multiply(slide(5)), "Slider": slide(5), "Ball": TILT,
             "Screw": turn(90)}

    def setUp(self):
        super().setUp()
        self.pin.Placement = FreeCAD.Placement(AsBuilt.BUILT)  # on the block's axis, 5 mm over it
        self.doc.recompute()

    def moved(self, nudge):
        """The pin moved on its joint by `nudge` (in the joint's frame), as a drag leaves it: solved there."""
        self.pin.Placement = self.frame.multiply(nudge).multiply(self.frame.inverse()).multiply(self.start)
        self.made.solve()
        self.assertFalse(self.pin.Placement.isSame(self.start, 1e-3), "moved")

    def test_each_kind_that_moves_goes_back(self):
        for kind, nudge in self.MOVES.items():
            with self.subTest(kind):
                joint = self.join(kind)
                start = FreeCAD.Placement(self.pin.Placement)
                self.moved(nudge)
                self.assertTrue(joints.put_back(self.doc), kind)
                self.assertSame(self.pin.Placement, start, f"{kind}: back where it was joined")
                self.assertEqual((joint.JointType, joint.Label), (joints.KINDS[kind], kind), "its kind and name kept")
                self.assertTrue(joints.is_met(joint), kind)
                self.tearDown_joint()
                self.pin.Placement = FreeCAD.Placement(AsBuilt.BUILT)

    def test_turned_any_way_round(self):
        """The solver can't turn a part back a quarter turn through its joint held, and takes a half turn as met."""
        joint = self.join("Revolute")
        start = FreeCAD.Placement(self.pin.Placement)
        for degrees in (90, 180, 270, -135):
            with self.subTest(degrees):
                self.moved(turn(degrees))
                joints.put_back(self.doc)
                self.assertSame(self.pin.Placement, start, f"{degrees}: back")
                self.assertTrue(joints.is_met(joint))

    def test_it_moves_as_before_after(self):
        self.join("Revolute")
        self.moved(turn(30))
        joints.put_back(self.doc)
        self.assertSame(self.nudged(turn(45)), turn(45), "turns again")
        self.assertOnTheAxis(self.nudged(ACROSS))

    def test_a_part_on_a_moved_part_goes_back_with_it(self):
        self.join("Revolute")
        wheel = assembly.new_part(self.doc)
        ring = wheel.newObject("PartDesign::AdditiveCylinder", "Ring")
        ring.Radius, ring.Height = 8, 4
        on_pin = FreeCAD.Placement(V(10, 10, 40), FreeCAD.Rotation())  # on the pin's axis, above its top
        wheel.Placement = on_pin
        self.doc.recompute()
        joints.make(self.doc, "Cylindrical", (self.pin, ["Cylinder.Face3"]), (wheel, ["Ring.Face2"]))
        wheel.Placement = FreeCAD.Placement(V(10, 10, 52), FreeCAD.Rotation(Z, 160))  # slid up its axis and turned
        self.moved(turn(200))
        joints.put_back(self.doc)
        self.assertSame(self.pin.Placement, AsBuilt.BUILT, "the pin back")
        self.assertSame(wheel.Placement, on_pin, "the wheel back on it")

    def test_a_part_held_by_nothing_stays(self):
        self.join("Revolute")
        loose = assembly.new_part(self.doc)
        loose.newObject("PartDesign::AdditiveBox", "Box")
        dragged = FreeCAD.Placement(V(-50, 30, 0), FreeCAD.Rotation(Z, 20))
        loose.Placement = dragged
        self.doc.recompute()
        self.moved(turn(30))
        joints.put_back(self.doc)
        self.assertSame(loose.Placement, dragged, "where it was dragged")

    def test_nothing_moved_puts_nothing_back(self):
        self.join("Revolute")
        self.assertFalse(joints.put_back(self.doc))
        self.assertSame(self.pin.Placement, AsBuilt.BUILT)


class _Practice:
    """The user's practice design (2026-12-01): a base block (grounded, the first part), a pin and a wheel."""

    IN = 25.4

    def design(self):
        """The practice design: the base (grounded, the first part), the pin and the wheel, apart."""
        doc = FreeCAD.newDocument(f"Grounded_{uuid.uuid4().hex[:8]}")
        self.addCleanup(FreeCAD.closeDocument, doc.Name)

        def part(kind, where, **sizes):
            body = assembly.new_part(doc)
            feature = body.newObject(kind, "Shape")
            for name, value in sizes.items():
                setattr(feature, name, value)
            doc.recompute()
            body.Placement.Base = where
            return body

        base = part("PartDesign::AdditiveBox", V(), Length=4 * self.IN, Width=3 * self.IN, Height=self.IN)
        pin = part("PartDesign::AdditiveCylinder", V(6 * self.IN, 0.5 * self.IN, 0), Radius=0.25 * self.IN,
                   Height=2 * self.IN)
        wheel = part("PartDesign::AdditiveCylinder", V(9 * self.IN, 1.5 * self.IN, 0), Radius=self.IN,
                     Height=0.25 * self.IN)
        base.Label, pin.Label, wheel.Label = "Base", "Pin", "Wheel"
        doc.recompute()
        return doc, base, pin, wheel


class Grounded(_Practice, unittest.TestCase):
    """The grounded part never moves, whatever the joints: the user's try (2026-12-01), a first joint pin to base,
    then a second wheel to pin, and the base moved (Studio's assembly unmarked, and FreeCAD's solver turned it
    over with screws in the chain)."""

    def test_a_second_joint_leaves_the_grounded_part_where_it_is(self):
        # the wheel onto the pin's bottom (FreeCAD's joint, the assembly unmarked, moved the pin and so the base),
        # then onto its top with screws in the chain (FreeCAD's solver turned the base: docs/CORE_PATCHES.md)
        for first, second, pin_spot in (("Revolute", "Screw", "Face2"), ("Screw", "Ball", "Face2"),
                                        ("Screw", "Screw", "Face3"), ("Screw", "Ball", "Face3"),
                                        ("Ball", "Screw", "Face3")):
            with self.subTest(first=first, second=second, pin_spot=pin_spot):
                doc, base, pin, wheel = self.design()
                start = FreeCAD.Placement(base.Placement)
                joints.make(doc, first, (base, ["Shape.Face6"]), (pin, ["Shape.Face3"]))
                self.assertTrue(base.Placement.isSame(start, 1e-6), f"first joint: {base.Placement}")
                joints.make(doc, second, (wheel, ["Shape.Face3"]), (pin, [f"Shape.{pin_spot}"]))
                self.assertTrue(base.Placement.isSame(start, 1e-6), f"second joint: {base.Placement}")

    def test_the_grounded_part_picked_second_stays_and_the_other_comes_to_it(self):
        for kind in joints.KINDS:
            with self.subTest(kind=kind):
                doc, base, pin, wheel = self.design()
                start = FreeCAD.Placement(base.Placement)
                joints.make(doc, kind, (wheel, ["Shape.Face3"]), (base, ["Shape.Face6"]))
                self.assertTrue(base.Placement.isSame(start, 1e-6), f"the base: {base.Placement}")
                doc.recompute()
                self.assertAlmostEqual(wheel.Shape.BoundBox.ZMin, self.IN, places=4, msg="the wheel on the base")

    def test_ungrounding_lets_a_joint_made_meanwhile_take_effect(self):
        """The user's try: the pin grounded too, a joint to the base couldn't move either; freed, the pin goes."""
        doc, base, pin, wheel = self.design()
        assembly.set_grounded(pin, True)
        joints.make(doc, "Rigid", (pin, ["Shape.Face2"]), (base, ["Shape.Face6"]))
        self.assertAlmostEqual(pin.Placement.Base.x, 6 * self.IN, places=4, msg="held: it stays")
        assembly.set_grounded(pin, False)
        doc.recompute()
        self.assertAlmostEqual(pin.Shape.BoundBox.ZMin, self.IN, places=4, msg="freed: onto the base")
        self.assertTrue(base.Placement.isSame(FreeCAD.Placement(), 1e-6), "the base stays")

    def test_a_design_made_before_its_assembly_was_marked(self):
        """Designs made by New Part before the fix: their assembly isn't marked as FreeCAD's; a joint marks it."""
        doc, base, pin, wheel = self.design()
        assembly.assembly_of(doc).Type = ""
        start = FreeCAD.Placement(base.Placement)
        joints.make(doc, "Rigid", (wheel, ["Shape.Face3"]), (base, ["Shape.Face6"]))
        self.assertTrue(base.Placement.isSame(start, 1e-6), f"the base: {base.Placement}")
        self.assertEqual(assembly.assembly_of(doc).Type, "Assembly")


class Problems(_Practice, unittest.TestCase):
    """Why a joint can't be met, in plain words (joints.problem), so the Joint tool doesn't keep it silently: the
    user's try (2026-12-01) left five joints behind, each try kept, and the design couldn't be solved."""

    def test_a_joint_that_is_met_has_no_problem(self):
        doc, base, pin, wheel = self.design()
        joint = joints.make(doc, "Rigid", (pin, ["Shape.Face2"]), (base, ["Shape.Face6"]))
        self.assertIsNone(joints.problem(joint))

    def test_both_parts_grounded(self):
        doc, base, pin, wheel = self.design()
        assembly.set_grounded(pin, True)
        joint = joints.make(doc, "Rigid", (pin, ["Shape.Face2"]), (base, ["Shape.Face6"]))
        reason = joints.problem(joint)
        self.assertIn("both grounded", reason)
        self.assertIn("Pin", reason)
        self.assertIn("Base", reason)

    def test_parts_already_joined(self):
        doc, base, pin, wheel = self.design()
        first = joints.make(doc, "Rigid", (pin, ["Shape.Face2"]), (base, ["Shape.Face6"]))
        first.Label = "Pin on base"
        again = joints.make(doc, "Slider", (base, ["Shape.Face6"]), (pin, ["Shape.Face2"]))
        reason = joints.problem(again)
        self.assertIn("already joined", reason)
        self.assertIn("Pin on base", reason)

    def test_a_joint_fighting_the_others(self):
        """The wheel on the pin on the base, then the wheel to the base's top as well: it can't be in both."""
        doc, base, pin, wheel = self.design()
        joints.make(doc, "Rigid", (pin, ["Shape.Face2"]), (base, ["Shape.Face6"]))
        joints.make(doc, "Rigid", (wheel, ["Shape.Face2"]), (pin, ["Shape.Face3"]))
        fighting = joints.make(doc, "Rigid", (wheel, ["Shape.Face3"]), (base, ["Shape.Face6"]))
        self.assertIn("can't be met", joints.problem(fighting))


class Mistakes(unittest.TestCase):
    def test_a_design_with_one_part(self):
        doc = FreeCAD.newDocument(f"Joints_{uuid.uuid4().hex[:8]}")
        self.addCleanup(FreeCAD.closeDocument, doc.Name)
        body = assembly.new_part(doc)
        body.newObject("PartDesign::AdditiveBox", "Box")
        doc.recompute()
        with self.assertRaisesRegex(ValueError, "two parts"):
            joints.make(doc, "Rigid", (body, ["Box.Face6"]), (body, ["Box.Face5"]))

    def test_a_kind_fusion_doesnt_have(self):
        with self.assertRaisesRegex(ValueError, "Pin-slot"):
            joints.make(None, "Pin-slot", None, None)

class ByThePart(unittest.TestCase):
    """A joint names a part's element by the part ("Face1"), not by its last feature ("Box.Face1"), so the name
    follows the part as it changes (the user's try-out, 2026-12-05): a part put in again as a link too (Clone,
    engine batch 9: the exhaust tappet)."""

    def setUp(self):
        self.doc = FreeCAD.newDocument(f"Joints_{uuid.uuid4().hex[:8]}")
        self.addCleanup(FreeCAD.closeDocument, self.doc.Name)
        self.body = assembly.new_part(self.doc)
        self.body.newObject("PartDesign::AdditiveBox", "Box")
        assembly.new_part(self.doc).newObject("PartDesign::AdditiveBox", "Other")  # two: a design of parts
        self.doc.recompute()

    def test_a_parts_element(self):
        self.assertEqual(joints._reference((self.body, ["Box.Face1"])), [self.body, ["Face1", "Face1"]])

    def test_a_linked_parts_element(self):
        copy = assembly.another(self.body)
        self.assertEqual(joints._reference((copy, ["Box.Face1"])), [copy, ["Face1", "Face1"]])

    def test_a_part_linked_from_its_own_file(self):
        """A part linked from its own file (the engine's spark plug, batch 7): a new joint names its element by the
        part too. Named by its feature, FreeCAD counted the feature's own turn twice and put the part in the wrong
        place (POLISH #195). A joint saved named by the feature stays so: its offset makes up for that turn, and named
        by the part, FreeCAD's solver no longer met it (found checking engine batch 9)."""
        other = FreeCAD.newDocument(f"Plug_{uuid.uuid4().hex[:8]}")
        self.addCleanup(FreeCAD.closeDocument, other.Name)
        plug = other.addObject("PartDesign::Body", "Body")
        plug.newObject("PartDesign::AdditiveBox", "Thread")
        other.recompute()

        folder = tempfile.mkdtemp()
        other.saveAs(os.path.join(folder, "Plug.FCStd"))  # FreeCAD links only saved files
        self.doc.saveAs(os.path.join(folder, "Engine.FCStd"))
        self.addCleanup(shutil.rmtree, folder, True)
        link = self.doc.addObject("App::Link", "Link")
        link.LinkedObject = plug
        assembly.assembly_of(self.doc).addObject(link)
        self.doc.recompute()
        self.assertEqual(joints._reference((link, ["Thread.Edge2"])), [link, ["Edge2", "Edge2"]])
        joint = joints.make(self.doc, "Rigid", (self.body, ["Box.Face6"]), (link, ["Thread.Face5"]))
        joint.Reference2 = (link, ["Thread.Face5", "Thread.Face5"])  # as batch 7 made the spark plug's
        self.assertEqual(joints.migrate(self.doc), [])
        self.assertEqual(list(joint.Reference2[1]), ["Thread.Face5", "Thread.Face5"])


class Mended(unittest.TestCase):
    """A joint whose spot on a part is lost when the part changes (engine batch 10: the tappet's Helix deleted, its
    slider's reference became "?Edge2"): FreeCAD leaves the joint out of the solve, and the tappet swung round on
    its cam, held by nothing else. Mended: the joint named again by a face that fits where it was, its frame kept,
    and the part held again. A pin with a lug off its side (the lug splits the pin's round face), on a slider
    through a grounded block; the lug deleted."""

    def setUp(self):
        import Part

        self.doc = FreeCAD.newDocument(f"Mended_{uuid.uuid4().hex[:8]}")
        self.addCleanup(lambda: FreeCAD.closeDocument(self.doc.Name))
        self.base = assembly.new_part(self.doc)
        box = self.base.newObject("PartDesign::AdditiveBox", "Shape")
        box.Length, box.Width, box.Height = 60, 60, 10
        self.doc.recompute()
        self.pin = assembly.new_part(self.doc)
        self.stem = self.pad("Stem", [Part.Circle(V(0, 0, 0), Z, 5)], 20)
        corners = [V(3, -1, 0), V(8, -1, 0), V(8, 1, 0), V(3, 1, 0)]
        self.lug = self.pad("Lug", [Part.LineSegment(corners[i], corners[(i + 1) % 4]) for i in range(4)], 10)
        self.pin.Placement.Base = V(30, 30, 10)
        self.doc.recompute()
        side = next(n for n, f in enumerate(self.pin.Shape.Faces, 1)
                    if f.Surface.TypeId == "Part::GeomCylinder" and abs(f.Surface.Radius - 5) < 1e-6)
        self.joint = joints.make(self.doc, "Slider", (self.base, ["Shape.Face6"]), (self.pin, [f"Lug.Face{side}"]))
        self.frame = FreeCAD.Placement(self.joint.Placement2)

    def pad(self, name, shapes, length):
        sketch = self.pin.newObject("Sketcher::SketchObject", name + "Sketch")
        sketch.AttachmentSupport = [(self.pin.Origin.OriginFeatures[3], "")]
        sketch.MapMode = "FlatFace"
        for shape in shapes:
            sketch.addGeometry(shape)
        pad = self.pin.newObject("PartDesign::Pad", name)
        pad.Profile, pad.Length = sketch, length
        self.doc.recompute()
        return pad

    def delete_lug(self):
        self.pin.Tip = self.stem
        self.doc.removeObject(self.lug.Name)
        self.doc.recompute()

    def tilted_and_solved(self):
        """Whether the solver stands the pin up again once it is knocked over."""
        was = FreeCAD.Placement(self.pin.Placement)
        self.pin.Placement = FreeCAD.Placement(was.Base, FreeCAD.Rotation(V(1, 0, 0), 15))
        assembly.assembly_of(self.doc).solve()
        upright = abs(self.pin.Placement.Rotation.multVec(Z).dot(Z) - 1) < 1e-6
        self.pin.Placement = was
        return upright

    def test_a_joint_whose_spot_was_lost_is_named_again_where_it_was(self):
        self.assertTrue(self.tilted_and_solved(), "held, as made")
        self.delete_lug()
        lost = [s for s in self.joint.Reference2[1] if s.startswith("?")]
        self.assertTrue(lost, f"FreeCAD lost the spot: {self.joint.Reference2[1]}")
        self.assertFalse(self.tilted_and_solved(), "left out of the solve")
        self.assertEqual(joints.mend(self.doc), [self.joint])
        self.doc.recompute()
        self.assertFalse([s for s in self.joint.Reference2[1] if s.startswith("?")], self.joint.Reference2[1])
        self.assertTrue(self.joint.Placement2.isSame(self.frame, 1e-9), f"{self.joint.Placement2} was {self.frame}")
        self.assertTrue(self.tilted_and_solved(), "held again")

    def test_mended_as_the_part_is_recomputed(self):
        """Watched, the joint is put right as the design recomputes: no "Broken link" on the way (engine batch 11, step
        53, the user: "it worked but some errors popped up")."""
        joints.watch(self.doc)
        self.pin.Tip = self.stem
        self.doc.removeObject(self.lug.Name)
        said = console.said_during(self.doc.recompute).splitlines()
        self.assertEqual([line for line in said if "Broken" in line or "Error" in line], [])
        self.assertTrue(self.joint.isValid(), self.joint.getStatusString())
        self.assertFalse(self.joint.MustExecute if hasattr(self.joint, "MustExecute") else "Touched" in self.joint.State)
        self.assertTrue(self.joint.Placement2.isSame(self.frame, 1e-9))
        self.assertTrue(self.tilted_and_solved(), "held again")

    def test_joints_whose_spots_are_found_are_left_alone(self):
        self.assertEqual(joints.mend(self.doc), [])


class OnAHolesEnd(unittest.TestCase):
    """A joint on a round face, at the middle of one of its circles (a click near a hole's rim): FreeCAD names the
    circle by the face ("Edge3" of Face39), but follows the part's Edge3 as the part changes. The engine's bore made
    1 5/8 in (batch 11, step 53) gave the cylinder more edges, and the tappets' sliders asked their holes' faces for
    an Edge10: "Shape index 10 out of bound 3"."""

    def setUp(self):
        self.addCleanup(lambda: FreeCAD.closeDocument(self.doc.Name))
        self.doc = FreeCAD.newDocument(f"HolesEnd_{uuid.uuid4().hex[:8]}")
        self.base = assembly.new_part(self.doc)
        self.first = self.box("First", V(0, 0, 0), 60)
        self.second = self.box("Second", V(50, 0, 0), 40)  # as high: one box; higher: a step, more edges
        cut = self.base.newObject("PartDesign::SubtractiveCylinder", "Hole")
        cut.Radius, cut.Height = 5, 10
        cut.Placement.Base = V(20, 30, 0)
        self.doc.recompute()
        self.pin = assembly.new_part(self.doc)
        stem = self.pin.newObject("PartDesign::AdditiveCylinder", "Stem")
        stem.Radius, stem.Height = 5, 30
        self.doc.recompute()
        self.pin.Placement.Base = V(20, 30, 0)
        self.doc.recompute()

    def box(self, name, at, length):
        box = self.base.newObject("PartDesign::AdditiveBox", name)
        box.Length, box.Width, box.Height = length, 60, 10
        box.Placement.Base = at
        self.doc.recompute()
        return box

    @staticmethod
    def round_face(part):
        return next(n for n, f in enumerate(part.Shape.Faces, 1) if f.Surface.TypeId == "Part::GeomCylinder")

    def joined_at(self, z):
        """A slider between the hole and the pin, at the middle of the hole's circle at `z`."""
        hole = self.round_face(self.base)
        circle = next(n for n, e in enumerate(self.base.Shape.Faces[hole - 1].Edges, 1)
                      if e.Curve.TypeId == "Part::GeomCircle" and abs(e.Curve.Center.z - z) < 1e-6)
        joint = joints.make(self.doc, "Slider", (self.base, [f"Face{hole}", f"Edge{circle}"]),
                            (self.pin, [f"Face{self.round_face(self.pin)}"]))
        self.doc.recompute()
        self.assertAlmostEqual(joint.Placement1.Base.z, z, places=6, msg="precondition: at that end")
        return joint

    def test_a_circle_picked_since_stays_picked(self):
        joint = self.joined_at(0)
        joints.watch(self.doc)
        self.second.Height = 15
        self.doc.recompute()
        joints.forget(self.doc)
        face, circle = joint.Reference1[1]
        ends = self.base.Shape.getElement(face).Edges
        other = next(n for n, e in enumerate(ends, 1) if e.Curve.TypeId == "Part::GeomCircle" and f"Edge{n}" != circle)
        joint.Reference1 = (self.base, [face, f"Edge{other}"])
        joint.recompute()
        self.assertEqual(joint.Reference1[1], [face, f"Edge{other}"])

    def test_it_stays_at_its_end_as_the_part_changes(self):
        for z in (0, 10):
            with self.subTest(z=z):
                joint = self.joined_at(z)
                edges = len(self.base.Shape.Edges)
                for height in (15, 10, 22, 10):
                    self.second.Height = height
                    joints.watch(self.doc)
                    said = console.said_during(self.doc.recompute).splitlines()
                    self.assertTrue(joint.isValid(), f"{height} high: {joint.getStatusString()}")
                    self.assertAlmostEqual(joint.Placement1.Base.z, z, places=6, msg=f"{height} high")
                    self.assertEqual([line for line in said if "Error" in line or "bound" in line], [])
                self.assertEqual(len(self.base.Shape.Edges), edges)
                self.doc.removeObject(joint.Name)


class LinkedFromItsFile(unittest.TestCase):
    """A part linked from its own file, its shape made turned in it (the engine's spark plug): its spots are named by
    the feature ("Thread.Edge2"), and `outside` counted the feature's turn twice, so the exploded plug left sideways."""

    def linked(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        plug = FreeCAD.newDocument(f"Plug_{uuid.uuid4().hex[:8]}")
        self.addCleanup(FreeCAD.closeDocument, plug.Name)
        body = plug.addObject("PartDesign::Body", "Body")
        thread = body.newObject("PartDesign::AdditiveCylinder", "Thread")
        thread.Placement.Rotation = FreeCAD.Rotation(V(1, 0, 0), 90)
        plug.recompute()
        plug.saveAs(os.path.join(folder, "Plug.FCStd"))
        doc = FreeCAD.newDocument(f"Joints_{uuid.uuid4().hex[:8]}")
        self.addCleanup(FreeCAD.closeDocument, doc.Name)
        assembly.new_part(doc).newObject("PartDesign::AdditiveBox", "Box")
        doc.recompute()
        doc.saveAs(os.path.join(folder, "Design.FCStd"))
        (part,) = assembly.insert(doc, plug.FileName, link=True)
        doc.recompute()
        part.Placement = FreeCAD.Placement(V(40, 0, 0), FreeCAD.Rotation(Z, 30))
        return part

    def test_its_spot_faces_out_as_its_face_does(self):
        part = self.linked()
        for element in ("Thread.Face2", "Thread.Face3"):
            with self.subTest(element=element):
                faces = part.getSubObject(element).normalAt(0, 0)
                out = joints.outside((part, [element, element]))
                self.assertTrue(out.isEqual(faces, 1e-9), f"{out}, the face's is {faces}")

    def test_joined_by_its_end_it_stands_there(self):
        """Its cylinder lies along y in its file; its end joined to a block's top: it stands on the block (it lay 12 mm
        above, POLISH #195)."""
        part = self.linked()
        block = part.Document.getObject("Body")
        joint = joints.make(part.Document, "Rigid", (block, ["Box.Face6"]), (part, ["Thread.Face3"]))
        part.Document.recompute()
        self.assertTrue(joints.is_met(joint))
        box = part.getSubObject("Thread.").BoundBox
        self.assertAlmostEqual(box.ZMin, block.Shape.BoundBox.ZMax, places=6)
        self.assertAlmostEqual(box.ZLength, 10, places=6, msg="upright")
        self.assertTrue(V(box.Center.x, box.Center.y, 0).isEqual(V(5, 5, 0), 1e-6), f"in the middle: {box}")
