# SPDX-License-Identifier: LGPL-2.1-or-later
"""Joints like Fusion's (PLAN 5.4, docs/adr/0022): studio.services.joints.

A joint holds a part to another at a spot on each, and lets it move only as its kind says: Rigid not at all,
Revolute turning about the joint's axis, Slider sliding along it, Cylindrical both, Ball turning any way about
the spot, Screw turning and sliding together by the thread's pitch. Checked with the solver: the moving part is
nudged (turned, slid along, moved across, tilted, in the joint's frame), the assembly solved, and what it kept
compared with what the kind allows.
"""

import math
import unittest
import uuid

import FreeCAD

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
        """The pin's top face center onto the block's top face center (the joint's axis: up through both)."""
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

    def tearDown_joint(self):
        """Between kinds: the joints so far taken out, the pin where it started."""
        for joint in assembly.joint_group(self.made).Group:
            if joint.TypeId == "App::FeaturePython" and hasattr(joint, "JointType"):
                self.doc.removeObject(joint.Name)
        self.pin.Placement = FreeCAD.Placement(V(40, 0, 0), FreeCAD.Rotation())
        self.made.solve()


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
